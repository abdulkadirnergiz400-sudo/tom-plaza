"""Deterministic plans bound to existing Academy and Scout task scopes."""
from dataclasses import dataclass
from typing import Tuple

from mas.artifacts import ArtifactStore
from . import board, github_source, scout_ui, submission
from .graph import TaskGraph
from .models import Task
from .review_source import pack, sha


@dataclass(frozen=True)
class Capability:
    key: str
    title: str
    implemented: bool
    effect: str


CAPABILITIES = (
    Capability("academy", "Academy", True, "Yerel TXT/MD belgeleri okur"),
    Capability("scout", "Scout", True, "Yalnız onaydan sonra public GitHub GET"),
    Capability("forge", "Forge", True, "Statik tarama; bağımsız yürütücü değil"),
    Capability("commerce", "E-ticaret", False, "Planlandı; yürütme yok"),
    Capability("media", "İçerik", False, "Planlandı; yürütme yok"),
)


@dataclass(frozen=True)
class Step:
    department: str
    action: str
    permission: str


@dataclass(frozen=True)
class Preview:
    template: str
    source: str
    steps: Tuple[Step, ...]
    saved: bool = False


def preview(template: str, source: str) -> Preview:
    """Validate the source and display existing pipeline steps, without side effects."""
    if template == "Yerel belge inceleme":
        submission.project_key(source)
        steps = (
            Step("Academy", "Belge kaydı", "Yerel belge okuma"),
            Step("Forge", "Statik tarama", "Yerel inceleme"),
            Step("Academy", "Dizinleme, rapor ve doğrulama", "Yerel çıktı"),
            Step("Teslim", "Raporu kaydet", "Terminalde ayrı kullanıcı onayı"),
        )
    elif template == "Public GitHub inceleme":
        github_source.repository(source)
        steps = (
            Step("Scout", "Depo metadata", "Terminalde ağ onayı 1"),
            Step("Scout", "Sabit commit dosyaları", "Terminalde ağ onayı 2"),
            Step("Forge", "Statik tarama", "Kaynak kodu çalıştırılmaz"),
            Step("Scout", "Dizinleme, rapor ve doğrulama", "Yerel çıktı"),
            Step("Teslim", "Raporu kaydet", "Terminalde ayrı kullanıcı onayı 3"),
        )
    else:
        raise ValueError("Bilinmeyen görev şablonu")
    return Preview(template, source, steps)


LOCAL = "Yerel belge inceleme"
PUBLIC = "Public GitHub inceleme"


@dataclass(frozen=True)
class Plan:
    name: str
    template: str
    child: str
    ident: str

    def label(self):
        return f"{self.name} · {'Academy' if self.template == LOCAL else 'Scout'} · {self.ident[:12]}"


def _bind(name, template, scope, child):
    owner = submission.project_key(name)
    if template not in (LOCAL, PUBLIC) or not submission.HEX.fullmatch(child):
        raise ValueError
    return Plan(name, template, child, sha(pack(["directorate-v1", owner, template, scope, child])))


def _prepare(name, template, source, goal):
    preview(template, source)
    if not goal.strip():
        raise ValueError
    if template == LOCAL:
        digest = submission.evidence(submission.workspace(), source).digest
        scope, params = submission.intent(source, goal, digest)
        task = Task(submission.KIND, params=params)
    else:
        scope, params = scout_ui.plan(source, goal)
        task = Task(scout_ui.RESOLVE, params=params, requires_approval=True, max_retries=0)
    child = sha(pack([*scope, task.kind, params, [], [], task.requires_approval, task.max_retries]))
    return _bind(name, template, scope, child), scope, task


def propose(fields):
    plan, _, _ = _prepare(*fields)
    steps = preview(plan.template, fields[2]).steps
    return plan, "\n".join([plan.label(), *(
        f"{i}. {step.department} · {step.action} — {step.permission}"
        for i, step in enumerate(steps, 1))])


def save(fields, expected):
    plan, scope, task = _prepare(*fields)
    if plan != expected:
        raise ValueError
    root = submission.workspace()
    path = root / "data/tom_core.db"
    if path.exists():
        submission.center.snapshot(path)
    graph = TaskGraph(ArtifactStore(root), *scope)
    # A non-executable aggregate. Never put a synthetic node in the child's DAG.
    with graph.store._write() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS department_plans(
            id TEXT PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL, template TEXT NOT NULL,
            project TEXT NOT NULL, version TEXT NOT NULL, child TEXT NOT NULL UNIQUE,
            UNIQUE(owner,name), FOREIGN KEY(project,version,child) REFERENCES tasks(project,version,id))""")
        owner = sha(submission.principal().encode())
        if db.execute("SELECT 1 FROM tasks WHERE project=? AND version=?", scope).fetchone():
            if _load(db, plan.ident)[0] != plan:
                raise ValueError
            return plan
        record = graph._add(db, task, ())
        if record.id != plan.child:
            raise ValueError
        db.execute("INSERT INTO department_plans VALUES(?,?,?,?,?,?,?)",
                   (plan.ident, owner, plan.name, plan.template, *scope, record.id))
        if _load(db, plan.ident)[0] != plan:
            raise ValueError
    return plan


def _load(db, ident):
    if not submission.HEX.fullmatch(ident):
        raise ValueError
    row, = db.execute("""SELECT name,template,project,version,child FROM department_plans
        WHERE id=? AND owner=? AND length(name)<=48 AND length(template)<=48
        AND length(child)=64 AND length(project)<128 AND length(version)<128 LIMIT 2""",
                      (ident, sha(submission.principal().encode())))
    name, template, project, version, child = row
    reader = submission.stored if template == LOCAL else scout_ui.stored
    scope, params = reader(db, child)
    plan = _bind(name, template, scope, child)
    if scope != (project, version) or plan.ident != ident:
        raise ValueError
    return plan, params


def catalog(template=None, offset=0):
    root = submission.workspace()
    if not (root / "data/tom_core.db").exists():
        return [], False
    with submission.reader(root) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='department_plans'").fetchone():
            return [], False
        rows = db.execute("""SELECT id FROM department_plans WHERE owner=? AND (? IS NULL OR template=?)
            ORDER BY rowid DESC LIMIT 51 OFFSET ?""",
                          (sha(submission.principal().encode()), template, template, offset)).fetchall()
        plans = [_load(db, row[0])[0] for row in rows[:50]]
    return plans, len(rows) > 50


def status(plan):
    root = submission.workspace()
    with submission.reader(root) as db:
        current, _ = _load(db, plan.ident)
        if current != plan:
            raise ValueError
        inspect = board.inspect if plan.template == LOCAL else scout_ui.entry
        entry = inspect(db, root, plan.child)
        if entry.pending and db.execute("""
            SELECT 1 FROM execution_claims WHERE task_id=?
            UNION ALL SELECT 1 FROM execution_events WHERE task_id=?
            UNION ALL SELECT 1 FROM artifacts WHERE producer=? LIMIT 1
        """, (plan.child,)*3).fetchone():
            raise PermissionError
    return entry


def launch(plan, terminal):
    entry = status(plan)
    if not entry.pending:
        raise PermissionError
    board.resume(terminal, entry)
