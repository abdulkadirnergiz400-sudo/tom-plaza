"""Reopen only an unused local Scout delivery decision, never a network stage."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import sqlite3
import sys

from mas.artifacts import ArtifactStore, ArtifactStatus
from mas.artifacts.store import _check_path
from . import scout_ui, submission as sub
from .approval import ApprovalGate, principal
from .control_center import regular
from .executor import Handler, Result, TaskExecutor
from .graph import TaskGraph
from .models import TaskStatus
from .pipeline import _publish_directory, _verify_files
from .recovery import ExecutorBusy
from .review_source import sha


@dataclass(frozen=True, repr=False)
class Plan:
    scope: tuple
    task: str
    target: Path
    commit: str
    report: bytes
    validation: bytes
    manifest: bytes


def lock_path(root):
    path = root / "data/executor.lock.db"
    regular(path, 65536)
    for suffix in ("-journal", "-wal", "-shm"):
        if _check_path(path.with_name(path.name + suffix)).exists():
            raise ExecutorBusy("Executor lock active")
    return path


def idle(root):
    # Probe only the existing executor mutex. No writes or schema changes.
    try:
        path = lock_path(root)
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=0)) as db:
            db.execute("BEGIN IMMEDIATE")
            db.rollback()
        return True
    except (sqlite3.Error, OSError, ValueError, ExecutorBusy):
        return False


def prepare(db, root, scope, ids, chain, data, params):
    task = ids[-1]
    if db.execute("""SELECT 1 FROM operator_decisions WHERE task_id=?
        UNION ALL SELECT 1 FROM artifacts WHERE producer=?
        UNION ALL SELECT 1 FROM execution_claims c JOIN tasks t ON t.id=c.task_id
            WHERE t.project=? AND t.version=? LIMIT 1""", (task, task, *scope)).fetchone():
        raise PermissionError
    events = db.execute("""SELECT attempt,event FROM execution_events WHERE task_id=?
                           ORDER BY seq LIMIT 1025""", (task,)).fetchall()
    if (not events or len(events) > 1024 or events[0] != (1, "approval_required")
            or any(event != (1, "permission_denied") for event in events[1:])):
        raise PermissionError
    folder, source, manifest = scout_ui._bundle(root, scope, ids, chain, data, params)
    if _check_path(folder).exists():
        raise FileExistsError
    return Plan(scope, task, folder, source["commit"], data[4], data[5], manifest)


def review(root, ident):
    from .board import LABELS
    with sub.reader(root) as db:
        scope, params = scout_ui.stored(db, ident)
        return scout_ui._stages(db, root, ident, scope, params, LABELS, recovery=True)


def run(ident):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError
    root = sub.workspace()
    lock_path(root)
    operator = principal()
    plan = review(root, ident)
    store = ArtifactStore(root, existing_only=True, max_artifact_bytes=4_000_000, max_read_bytes=6_000_000)
    graph = TaskGraph(store, *plan.scope)
    gate = ApprovalGate({(*plan.scope, "deliver"): {operator}})

    def recheck():
        if principal() != operator or review(root, ident) != plan:
            raise PermissionError

    def notice():
        print("Yalnız yerel teslim · ağ erişimi ve yayın yok")
        print("İstek:", ident)
        print("Operatör SHA-256:", sha(operator.encode()))
        print("Commit:", plan.commit)
        print("Rapor SHA-256:", sha(plan.report))
        print("Manifest SHA-256:", sha(plan.manifest))
        print("Hedef:", plan.target.relative_to(root).as_posix(), "rapor.md + manifest.json")

    def deliver(inputs, _):
        if inputs != (plan.report, plan.validation) or principal() != operator:
            raise PermissionError
        _publish_directory(plan.target, plan.report, plan.manifest)
        _verify_files(plan.target, plan.report, plan.manifest)
        return Result(plan.manifest)

    executor = TaskExecutor(graph, {"deliver": Handler(deliver, "delivery_manifest")}, gate)
    state = executor.resume_delivery(plan.task, recheck, notice)
    if state.status == TaskStatus.SUCCEEDED:
        _verify_files(plan.target, plan.report, plan.manifest)
        receipt = store.get(state.output_id)
        if (receipt.producer_task_id != plan.task or receipt.kind != "delivery_manifest"
                or receipt.inputs != state.inputs or receipt.content_hash != sha(plan.manifest)
                or receipt.status != ArtifactStatus.DRAFT):
            raise ValueError
        store.decide(receipt.id, ArtifactStatus.VERIFIED)
    return state.status


if __name__ == "__main__":
    try:
        if len(sys.argv) != 3 or sys.argv[1] != "--delivery":
            raise ValueError
        status = run(sys.argv[2])
    except (Exception, KeyboardInterrupt):
        raise SystemExit("Teslim durdu. Pano kayıtlarını kontrol edin. Otomatik tekrar yok.") from None
    print(status.value)
    raise SystemExit(0 if status == TaskStatus.SUCCEEDED else 1)
