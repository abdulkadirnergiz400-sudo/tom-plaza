"""Single-user Academy submissions. Only the existing review CLI executes tasks."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess  # nosec B404 - fixed local Windows entry point
import sys
import time
import threading

from mas.artifacts import ArtifactStore
from mas.artifacts.store import _check_path
from . import doctor, control_center as center
from .academy_review import Evidence, _workspace
from .approval import principal
from .graph import TaskGraph
from .models import Task
from .review_source import pack, sha

KIND = "academy.review"
VERSION = "academy-gui-v1"
HEX = re.compile("[0-9a-f]{64}")


def workspace():
    if Path.cwd() != doctor.ROOT or not _check_path(doctor.ROOT / "requirements.txt").is_file():
        raise ValueError
    root = _workspace(doctor.ROOT / ".tom-review")
    for suffix in ("", "-shm", "-wal", "-journal"):
        try:
            center.regular(root / "data" / ("tom_core.db" + suffix), 64 * 1024**2)
        except FileNotFoundError:
            continue
    return root


def project_key(project):
    if (not re.fullmatch("[a-zA-Z0-9çğıöşüÇĞİÖŞÜ][a-zA-Z0-9çğıöşüÇĞİÖŞÜ _-]{0,47}", project)
            or project.endswith(" ") or project.lower() in ("demo", "first-use")
            or re.fullmatch("con|prn|aux|nul|com[0-9]|lpt[0-9]", project, re.I)):
        raise ValueError
    return "gui-" + sha(pack([principal(), project]))


def intent(project, goal, digest):
    if (not isinstance(goal, str) or not goal.strip() or len(goal) > 1500
            or len(goal.encode("utf-8")) > 4096 or not HEX.fullmatch(digest)
            or any(not ch.isprintable() and ch != "\n" for ch in goal)):
        raise ValueError
    params = {"project": project, "goal": goal, "set": digest}
    return (project_key(project), VERSION + "-" + sha(pack(params))), params


def evidence(root, project):
    return Evidence(project_key(project)[:48], root / "inbox" / project)


def save(project, goal):
    root = workspace()
    item = evidence(root, project)
    scope, params = intent(project, goal, item.digest)
    graph = TaskGraph(ArtifactStore(root), *scope)
    record = graph.add_task(Task(KIND, params=params))
    if record.kind != KIND or record.params != params:
        raise ValueError
    return record.id


@contextmanager
def reader(root):
    path = root / "data" / "tom_core.db"
    before = center.snapshot(path)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA temp_store=MEMORY")
        deadline = time.monotonic() + 3
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        yield db
    if center.snapshot(path) != before:
        raise ValueError


def stored(db, ident):
    if not HEX.fullmatch(ident):
        raise ValueError
    row, = db.execute("""
        SELECT project,version,params,params_hash FROM tasks
        WHERE id=? AND kind='academy.review' AND inputs='[]' AND requires_approval=0
          AND max_retries=2 AND length(params)<=16384 LIMIT 2
    """, (ident,))
    project, version, raw, checksum = row
    data = json.loads(raw)
    scope, params = intent(data["project"], data["goal"], data["set"])
    if (scope != (project, version) or pack(params) != raw.encode()
            or sha(pack(params)) != checksum
            or sha(pack([*scope, KIND, params, [], [], False, 2])) != ident):
        raise ValueError
    return scope, params


def bind(graph, item, ident, params):
    scope, expected = intent(params["project"], params["goal"], item.digest)
    record = graph.get(ident)
    if (graph.scope != scope or params != expected or record.kind != KIND
            or record.inputs or record.dependencies or record.params != expected):
        raise ValueError
    item.request = params


def run(ident):
    from .academy_review import assess
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError
    root = workspace()
    with reader(root) as db:
        scope, params = stored(db, ident)
    print("Academy |", params["project"], "|", ident)
    print("Belge SHA-256:", params["set"])
    return assess(root, params["project"], submission=(ident, scope, params))


def _spawn(ident, *, scout=False, delivery=False, academy=False, network=False, product=None):
    if product is not None and (product not in ("xlsx", "pdf") or scout or delivery or network or academy):
        raise ValueError
    if network and (not scout or delivery):
        raise ValueError
    if academy and (not delivery or scout):
        raise ValueError
    if sys.platform != "win32" or not HEX.fullmatch(ident):
        raise PermissionError
    exe = doctor.ROOT / ".venv" / "Scripts" / "python.exe"
    if Path(sys.executable) != _check_path(exe) or not exe.is_file():
        raise PermissionError
    module = "delivery_recovery" if delivery else "scout_ui" if scout else "academy_review"
    if product:
        module = "product_engine"
    _check_path(doctor.ROOT / "mas/tasks" / (module + ".py"))
    option = "--academy-delivery" if academy else "--delivery" if delivery else "--submission"
    if network:
        option = "--network"
    return subprocess.Popen(  # nosec B603 - checked venv, static module, hex identifier only
        [str(exe), "-E", "-s", "-B", "-X", "utf8", "-m", "mas.tasks." + module,
         product or option, ident], cwd=doctor.ROOT, shell=False, close_fds=True,
        creationflags=subprocess.CREATE_NEW_CONSOLE)


class Terminal:
    """Owned by a single form with serialized background actions."""
    def __init__(self):
        self.process = None
        self.lock = threading.Lock()

    def start(self, project, goal, ident):
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("Terminal busy")
        try:
            self._start(project, goal, ident)
        finally:
            self.lock.release()

    def scout(self, ident, expected=None):
        from .scout_ui import pending
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("Terminal busy")
        try:
            if self.process is not None and self.process.poll() is None:
                raise RuntimeError("Terminal busy")
            record = pending(workspace(), ident)
            if expected is not None and expected != record:
                raise ValueError
            self.process = _spawn(ident, scout=True)
        finally:
            self.lock.release()

    def product(self, plan, fmt):
        from .directorate import status
        from .delivery_recovery import idle
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("Terminal busy")
        try:
            if self.process is not None and self.process.poll() is None:
                raise RuntimeError("Terminal busy")
            if fmt not in status(plan).exports or not idle(workspace()):
                raise PermissionError
            self.process = _spawn(plan.ident, product=fmt)
        finally:
            self.lock.release()

    def network(self, ident, task):
        from .scout_ui import network_review
        from .delivery_recovery import idle
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("Terminal busy")
        try:
            if self.process is not None and self.process.poll() is None:
                raise RuntimeError("Terminal busy")
            root = workspace()
            if network_review(root, task).ident != ident or not idle(root):
                raise PermissionError
            self.process = _spawn(task, scout=True, network=True)
        finally:
            self.lock.release()

    def delivery(self, ident, *, academy=False):
        from .delivery_recovery import academy_review, idle, review
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("Terminal busy")
        try:
            if self.process is not None and self.process.poll() is None:
                raise RuntimeError("Terminal busy")
            root = workspace()
            inspect = academy_review if academy else review
            inspect(root, ident)
            if not idle(root):
                raise PermissionError
            self.process = _spawn(ident, delivery=True, academy=academy)
        finally:
            self.lock.release()

    def _start(self, project, goal, ident):
        if self.process is not None and self.process.poll() is None:
            raise RuntimeError("Terminal busy")
        root = workspace()
        with reader(root) as db:
            scope, params = stored(db, ident)
            if db.execute("SELECT 1 FROM tasks WHERE project=? AND version=? AND kind='deliver' "
                          "AND status IN ('succeeded','cancelled','running','interrupted')",
                          scope).fetchone():
                raise ValueError
        if params != intent(project, goal, evidence(root, project).digest)[1]:
            raise ValueError
        self.process = _spawn(ident)


def delivery(db, root, scope, params, task):
    # Only report relative filenames. Never render private document or report text.
    decision = db.execute("""SELECT decision FROM operator_decisions
        WHERE project=? AND version=? AND task_id=? ORDER BY attempt DESC LIMIT 1""",
                          (*scope, task)).fetchone()
    if decision != ("approved",):
        raise ValueError
    _, digest, inputs, raw = center.artifact(db, root, task, "delivery_manifest", scope)
    folder = root / "deliveries" / sha(pack([scope, params["set"], params["set"]]))
    report = folder / "rapor.md"
    doc = json.loads(raw)
    if (center.read(folder / "manifest.json", digest) != raw or pack(doc) != raw
            or doc["source"] != {"source": "academy/" + params["set"][:16], "sha256": params["set"]}
            or doc["report_path"] != report.relative_to(root).as_posix()
            or doc["producer"] != task or doc["inputs"] != inputs or doc["publication"] is not False
            or doc["kind"] != "delivery_manifest" or doc["status"] != "delivered"
            or len(doc["artifacts"]) != 5):
        raise ValueError
    ids = []
    for kind, row in zip(("search_results", "security_report", "indexed_text",
                          "summary_draft", "validation_report"), doc["artifacts"]):
        producer = row["producer"]
        item, checksum, parents, data = center.artifact(db, root, producer, kind, scope)
        if (row["sha256"] != checksum or row["inputs"] != parents or row["id"] != item
                or row["kind"] != kind or row["status"] != "verified"
                or parents != (ids[-1:] if kind == "validation_report" else ids)):
            raise ValueError
        if kind == "search_results" and (checksum != params["set"] or stored(db, producer) != (scope, params)):
            raise ValueError
        if kind == "search_results" and pack(doc["sources"]) != data:
            raise ValueError
        if kind == "security_report" and pack(doc["forge"]) != data:
            raise ValueError
        if kind == "indexed_text" and (pack(doc["academy"]) != data
                                       or doc["academy"]["sources"] != doc["sources"]):
            raise ValueError
        if kind == "validation_report" and data != pack({
                "report": doc["report_sha256"], "valid": True, "publication": False}):
            raise ValueError
        if kind == "summary_draft" and (doc["report_sha256"] != checksum
                                       or center.read(report, checksum) != data):
            raise ValueError
        ids.append(item)
    if inputs != ids[-2:]:
        raise ValueError
    return (f"Doğrulandı · Önizleme yok\n{folder.relative_to(root).as_posix()}/\nrapor.md · manifest.json"
            f"\nRapor SHA-256: {doc['report_sha256']}\nManifest SHA-256: {digest}")


def history(project, selected=None):
    root = workspace()
    key = project_key(project)
    if not (root / "data/tom_core.db").exists():
        return "Kayıt yok."
    lines = []
    with reader(root) as db:
        rows = db.execute("""SELECT id FROM tasks WHERE project=? AND kind='academy.review'
            AND (? IS NULL OR id=?) ORDER BY rowid DESC LIMIT 10""", (key, selected, selected)).fetchall()
        for (ident,) in rows:
            scope, params = stored(db, ident)
            if scope[0] != key:
                raise ValueError
            lines.append("İstek  " + ident[:16])
            stages = db.execute("""SELECT kind,status,id FROM tasks WHERE project=? AND version=?
                                   ORDER BY rowid LIMIT 7""", scope).fetchall()
            for kind, status, task in stages:
                if kind == "deliver" and status == "succeeded":
                    lines.append(delivery(db, root, scope, params, task))
                else:
                    label = "Belge kaydı" if kind == KIND else center.STAGES[kind]
                    lines.append(label + "  ·  " + center.STATUS[status])
            lines.append("")
    return "\n".join(lines) or "Kayıt yok."
