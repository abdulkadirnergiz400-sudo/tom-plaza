"""Reopen only an unused local Academy or Scout delivery decision, never a network stage."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import json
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
from .review_source import pack, sha


@dataclass(frozen=True, repr=False)
class Plan:
    scope: tuple
    task: str
    target: Path
    commit: str
    report: bytes
    validation: bytes
    manifest: bytes
    source_digest: str = ""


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


def _unused(db, scope, task):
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


def prepare(db, root, scope, ids, chain, data, params):
    task = ids[-1]
    _unused(db, scope, task)
    folder, source, manifest = scout_ui._bundle(root, scope, ids, chain, data, params)
    if _check_path(folder).exists():
        raise FileExistsError
    return Plan(scope, task, folder, source["commit"], data[4], data[5], manifest)


def academy_plan(db, root, parent, entry):
    """Reconstruct the original local delivery from verified artifacts only."""
    from . import board, directorate

    current, params = directorate._load(db, parent.ident)
    if (current != parent or current.template != directorate.LOCAL or entry.ident != current.child
            or entry.scout or entry.state != "Onay bekliyor" or len(entry.stages) != 6):
        raise PermissionError
    scope, _ = sub.stored(db, current.child)
    rows = db.execute("""SELECT id,kind,status,output_id,retries FROM tasks
        WHERE project=? AND version=? ORDER BY rowid LIMIT 7""", scope).fetchall()
    if (tuple(row[1] for row in rows) != board.KINDS or rows[0][0] != current.child
            or rows[-1][2:] != ("awaiting_approval", None, 0)
            or any(row[2] != "succeeded" or row[4] for row in rows[:-1])):
        raise PermissionError
    task = rows[-1][0]
    _unused(db, scope, task)
    if db.execute("""SELECT 1 FROM execution_claims
        UNION ALL SELECT 1 FROM operator_decisions WHERE project=? AND version=?
        UNION ALL SELECT 1 FROM operator_decisions WHERE task_id IN
            (SELECT id FROM tasks WHERE project=? AND version=?) LIMIT 1""", (*scope, *scope)).fetchone():
        raise PermissionError

    digest = params["set"]
    folder = _check_path(root / "deliveries" / sha(pack([scope, digest, digest])))
    if folder.exists() or (folder.parent.exists() and any(folder.parent.glob(".pending-*"))):
        raise FileExistsError
    chain, data = [], []
    for (producer, kind, _, output, _), artifact_kind in zip(rows[:-1], board.OUTPUTS):
        events = db.execute("""SELECT attempt,event FROM execution_events WHERE task_id=?
                               ORDER BY seq LIMIT 4""", (producer,)).fetchall()
        expected = [(1, "local_permitted")]
        if kind == "validate":
            expected.append((1, "verified"))
        if events != expected + [(1, "succeeded")]:
            raise PermissionError
        item, checksum, links, content = sub.center.artifact(db, root, producer, artifact_kind, scope)
        if item != output:
            raise ValueError
        chain.append(dict(id=item, kind=artifact_kind, sha256=checksum,
                          producer=producer, inputs=links, status="verified"))
        data.append(content)

    catalog, security, docs, report, proof = data
    # Read current source hashes, without invoking any pipeline stage or renderer.
    evidence = sub.evidence(root, params["project"])
    index, scan = json.loads(docs), json.loads(security)
    if (evidence.digest != digest or catalog != pack(evidence.catalog)
            or pack(index) != docs or pack(index["sources"]) != catalog or index["public"] != {}
            or pack(scan) != security or scan["files"] != len(evidence.catalog)
            or not report or len(report) > 64000
            or proof != pack({"report": sha(report), "valid": True, "publication": False})):
        raise ValueError
    source = {"source": "academy/" + digest[:16], "sha256": digest}
    manifest = pack({"source": source, "sources": index["sources"], "academy": index,
                     "forge": scan, "artifacts": chain, "kind": "delivery_manifest",
                     "producer": task, "inputs": [row[3] for row in rows[3:5]],
                     "status": "delivered", "publication": False,
                     "report_path": (folder / "rapor.md").relative_to(root).as_posix(),
                     "report_sha256": sha(report)})
    return Plan(scope, task, folder, "", report, proof, manifest, digest)


def academy_review(root, ident):
    from . import board, directorate
    with sub.reader(root) as db:
        parent, _ = directorate._load(db, ident)
        entry = board.inspect(db, root, parent.child)
        return academy_plan(db, root, parent, entry)


def review(root, ident):
    from .board import LABELS
    with sub.reader(root) as db:
        scope, params = scout_ui.stored(db, ident)
        return scout_ui._stages(db, root, ident, scope, params, LABELS, recovery=True)


def run(ident, *, academy=False):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError
    root = sub.workspace()
    lock_path(root)
    operator = principal()
    inspect = academy_review if academy else review
    plan = inspect(root, ident)
    store = ArtifactStore(root, existing_only=True, max_artifact_bytes=4_000_000, max_read_bytes=6_000_000)
    graph = TaskGraph(store, *plan.scope)
    gate = ApprovalGate({(*plan.scope, "deliver"): {operator}})

    def recheck():
        if principal() != operator or inspect(root, ident) != plan:
            raise PermissionError

    def notice():
        print("Yalnız yerel teslim · ağ erişimi ve yayın yok")
        print("İstek:", ident)
        print("Operatör SHA-256:", sha(operator.encode()))
        if academy:
            print("Academy belge kümesi SHA-256:", plan.source_digest)
        else:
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
        if len(sys.argv) != 3 or sys.argv[1] not in ("--delivery", "--academy-delivery"):
            raise ValueError
        status = run(sys.argv[2], academy=sys.argv[1] == "--academy-delivery")
    except (Exception, KeyboardInterrupt):
        status = None
    print({
        TaskStatus.SUCCEEDED: "Teslim tamamlandı. Rapor ve manifest doğrulandı.",
        TaskStatus.CANCELLED: "Teslim reddedildi. Karar kaydedildi.",
        TaskStatus.AWAITING_APPROVAL: "Geçerli karar alınmadı. Teslim onay bekliyor.",
    }.get(status, "Teslim durdu. Kayıtları kontrol edin. Otomatik tekrar yok."), flush=True)
    if sys.stdin.isatty() and sys.argv[1:2] == ["--academy-delivery"]:
        try:
            input("Genel Müdürlük ekranını yenileyin. Kapatmak için Enter: ")
        except (EOFError, OSError, KeyboardInterrupt):
            pass
    raise SystemExit(0 if status == TaskStatus.SUCCEEDED else 1)
