"""Deterministic plans bound to existing Academy and Scout task scopes."""
from dataclasses import dataclass, replace
from typing import Tuple

from mas.artifacts import ArtifactStore
from . import board, products, github_source, scout_ui, submission
from .graph import TaskGraph
from .models import Task
from .public_academy import TEMPLATE as CROSS, coordinated
from .review_source import pack, sha


@dataclass(frozen=True)
class Capability:
    key: str
    title: str
    implemented: bool
    effect: str


CAPABILITIES = (
    Capability("products", products.TEAM, True, "Çevrimdışı fikirler ve MVP taslağı"),
    Capability("academy", "Academy", True, "Yerel veya Forge sonrası public belgeleri inceler"),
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
    elif template == products.TEAM:
        products.field(source)
        steps = (Step(products.TEAM, "Fikirler ve ürün taslağı", "Çevrimdışı"),
                 Step(products.TEAM, "Taslak doğrulama", "Yayın veya satış yok"))
    elif template in (PUBLIC, CROSS):
        github_source.repository(source)
        steps = (
            Step("Scout", "Depo metadata", "Terminalde ağ onayı 1"),
            Step("Scout", "Sabit commit dosyaları", "Terminalde ağ onayı 2"),
            Step("Forge", "Statik tarama", "Riskli kalıpta aktarım durur" if template == CROSS
                 else "Kaynak kodu çalıştırılmaz"),
            (Step("Academy", "Public belge dizini, rapor ve doğrulama", "Yerel inbox okunmaz")
             if template == CROSS else Step("Scout", "Dizinleme, rapor ve doğrulama", "Yerel çıktı")),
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
        team = self.template if self.template in (CROSS, products.TEAM) else "Academy" if self.template == LOCAL else "Scout"
        return f"{self.name} · {team} · {self.ident[:12]}"


def _bind(name, template, scope, child):
    owner = submission.project_key(name)
    if template not in (LOCAL, PUBLIC, CROSS, products.TEAM) or coordinated(scope) != (template == CROSS) or not submission.HEX.fullmatch(child):
        raise ValueError
    return Plan(name, template, child, sha(pack(["directorate-v1", owner, template, scope, child])))


def _prepare(name, template, source, goal, choice=None, theme=None):
    preview(template, source)
    if not goal.strip():
        raise ValueError
    if template == products.TEAM:
        scope, task = products.definition(name, source, goal, choice, theme)
    elif template == LOCAL:
        digest = submission.evidence(submission.workspace(), source).digest
        scope, params = submission.intent(source, goal, digest)
        task = Task(submission.KIND, params=params)
    else:
        scope, params = scout_ui.plan(source, goal, cross=template == CROSS)
        task = Task(scout_ui.RESOLVE, params=params, requires_approval=True, max_retries=0)
    child = sha(pack([*scope, task.kind, task.params, [], [], task.requires_approval, task.max_retries]))
    return _bind(name, template, scope, child), scope, task


def propose(fields):
    plan, _, _ = _prepare(*fields)
    if plan.template == products.TEAM and len(fields) == 6:
        from .product_registry import preview as describe, select
        return plan, plan.label() + "\n" + describe(select(*fields[4:]), fields[5], fields[3])
    steps = preview(plan.template, fields[2]).steps
    if plan.template == products.TEAM:
        return plan, plan.label() + " · " + fields[4] + "\n" + products.ideas(
            fields[2], fields[3], fields[4] == products.MONTH)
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
        db.execute("INSERT INTO department_plans(id,owner,name,template,project,version,child) VALUES(?,?,?,?,?,?,?)",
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
    if template == products.TEAM:
        reader = products.stored
    scope, params = reader(db, child)
    if template == products.TEAM and params["name"] != name:
        raise ValueError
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
        entry = _entry(db, root, plan)
    return entry


def launch(plan, terminal):
    entry = status(plan)
    if not entry.pending:
        raise PermissionError
    if plan.template == products.TEAM:
        return products.run(plan)
    board.resume(terminal, entry)

PRIORITIES = ("Düşük", "Normal", "Yüksek")
TEAMS = ("Tümü", "Academy", "Scout", "Forge", "Çoklu", products.TEAM)
GROUPS = ("Tümü", "Bekliyor", "Onay bekliyor", "Çalışıyor", "Tamamlandı", "Hata",
          "Kesildi", "Reddedildi", "İptal edildi", "Engelli")
LIMIT = 10


def _clean(db, child, retries, failed=False):
    """Only a pure first-stage failure with a complete attempt history is replayable."""
    if db.execute("""SELECT 1 FROM execution_claims WHERE task_id=?
        UNION ALL SELECT 1 FROM artifacts WHERE producer=?
        UNION ALL SELECT 1 FROM operator_decisions WHERE task_id=?
        UNION ALL SELECT 1 FROM task_edges WHERE task_id=? OR depends_on=? LIMIT 1""",
                  (child,)*5).fetchone():
        return False
    rows = [tuple(row) for row in db.execute(
        "SELECT attempt,event FROM execution_events WHERE task_id=? ORDER BY seq LIMIT 10", (child,))]
    for n in range(1, retries + int(failed) + 1):
        if (len(rows) < 2 or rows[0] != (n, "local_permitted")
                or rows[1] not in ((n, "storage_error"), (n, "handler_error"))):
            return False
        rows = rows[2:]
        if n <= retries:
            if not rows or rows.pop(0) != (n, "plan_retry"):
                return False
    return not rows


def _entry(db, root, plan):
    if plan.template == products.TEAM:
        from . import product_engine as engine
        entry = products.entry(db, root, plan.child)
        if entry.state != "Tamamlandı":
            return entry
        if entry.unsupported:
            return entry
        try:
            history, generate, formats = engine.history(db, root, plan.ident)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            return replace(entry, receipt="Üretim veya hedef doğrulanamadı. Dışa aktarım kapalı.\n" + entry.receipt)
        return replace(entry, receipt=history + "\n\n" + entry.receipt, can_generate=generate, exports=formats)
    inspect = board.inspect if plan.template == LOCAL else scout_ui.entry
    entry = inspect(db, root, plan.child)
    # Scout maps malformed evidence to a generic error. Never list an
    # unverified network prompt as a legitimate failed plan.
    if entry.state == "Hata" and plan.template != LOCAL and db.execute("""
            SELECT 1 FROM tasks WHERE (project,version)=(SELECT project,version FROM tasks WHERE id=?)
            AND kind IN ('scout.resolve','scout.fetch') AND status='awaiting_approval' LIMIT 1""",
            (plan.child,)).fetchone():
        raise PermissionError
    if entry.state == "Onay bekliyor":
        # A waiting label alone is not evidence of an ApprovalGate prompt.
        task, kind, attempt, gated = db.execute("""SELECT id,kind,retries+1,requires_approval FROM tasks
            WHERE (project,version)=(SELECT project,version FROM tasks WHERE id=?)
            ORDER BY rowid DESC LIMIT 1""", (plan.child,)).fetchone()
        events = db.execute("""SELECT attempt,event FROM execution_events
            WHERE task_id=? ORDER BY seq LIMIT 1026""", (task,)).fetchall()
        if (not gated or kind not in ("deliver", scout_ui.RESOLVE, scout_ui.FETCH)
                or not events or len(events) > 1025 or events[0] != (attempt, "approval_required")
                or any(event != (attempt, "permission_denied") for event in events[1:])
                or db.execute("SELECT 1 FROM execution_claims WHERE task_id=?", (task,)).fetchone()):
            raise PermissionError
        if plan.template == LOCAL and kind == "deliver":
            from .delivery_recovery import academy_plan, idle
            try:
                if idle(root):
                    academy_plan(db, root, plan, entry)
                    entry = replace(entry, delivery_ready=True)
            except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError, OverflowError):
                pass  # Keep the pending row visible, with no recovery action.
    if entry.pending:
        retries, = db.execute("SELECT retries FROM tasks WHERE id=?", (plan.child,)).fetchone()
        if not _clean(db, plan.child, retries):
            raise PermissionError
    return entry


@dataclass(frozen=True)
class Line:
    plan: Plan
    priority: str
    entry: board.Entry
    retry: bool

    @property
    def academy_delivery_ready(self):
        return (self.plan.template == LOCAL and self.plan.child == self.entry.ident
                and not self.entry.scout and self.entry.delivery_ready)

    def columns(self):
        team = {LOCAL: "Academy", PUBLIC: "Scout", CROSS: "Çoklu", products.TEAM: products.TEAM}[self.plan.template]
        return (self.plan.name, team, self.priority, self.entry.state, self.entry.stages[-1][1])

    def detail(self):
        message = self.plan.label() + "\n" + self.entry.detail()
        if self.entry.unsupported and self.entry.state == "Tamamlandı":
            from .product_spec import UNSUPPORTED
            message = UNSUPPORTED + "\n" + message
        if self.plan.template == CROSS and self.entry.state in ("Bekliyor", "Onay bekliyor", "Çalışıyor"):
            remaining = ("Scout metadata", "Scout dosyaları", "Forge taraması", "Academy dizini",
                         "Rapor", "Doğrulama", "Teslim")[len(self.entry.stages):]
            if remaining:
                message += "\nHenüz başlamadı · " + " → ".join(remaining)
        if self.entry.delivery_ready:
            message += ("\nGerçek Görevler → Scout → Teslim onayına dön" if self.entry.scout else
                        "\nYalnız yerel teslim bekliyor. Teslim onayına dön ile yeni karar verin.")
        elif self.entry.state == "Onay bekliyor":
            message += "\nKarar yalnızca ilgili terminalde verilir."
        elif self.retry:
            message += "\nYerel kayıt yeniden denenebilir. Önce belge ve disk erişimini kontrol edin."
        elif self.entry.state in ("Hata", "Kesildi"):
            message += "\nOtomatik tekrar yok. Kayıt ve çıktı bütünlüğünü kontrol edin."
        return message


def resume_network(line, terminal):
    if (line.plan.template not in (CROSS, PUBLIC) or not line.entry.network_task
            or status(line.plan) != line.entry):
        raise PermissionError
    board.resume(terminal, line.entry)


def resume_academy(line, terminal):
    if not line.academy_delivery_ready or status(line.plan) != line.entry:
        raise PermissionError
    terminal.delivery(line.plan.ident, academy=True)


def dashboard(team="Tümü", state="Tümü", offset=0):
    if team not in TEAMS or state not in GROUPS or type(offset) is not int or offset < 0:
        raise ValueError
    root = submission.workspace()
    if not (root / "data/tom_core.db").exists():
        return [], False, 0
    items, hidden = [], 0
    with submission.reader(root) as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(department_plans)")}
        if not columns:
            return [], False, 0
        # Old databases remain read-only until the first priority edit.
        sql = """SELECT id,priority FROM department_plans WHERE owner=?
                 AND (? IS NULL OR template IN (?,?)) ORDER BY priority DESC,rowid DESC LIMIT ? OFFSET ?"""
        if "priority" not in columns:
            sql = sql.replace("id,priority", "id,1").replace("priority DESC,", "")
        template = {"Academy": LOCAL, "Scout": PUBLIC, "Çoklu": CROSS, products.TEAM: products.TEAM}.get(team)
        rows = db.execute(sql, (sha(submission.principal().encode()), template, template,
                                template if team == products.TEAM else CROSS,
                                LIMIT+1, offset)).fetchall()
        for ident, rank in rows[:LIMIT]:
            try:
                plan, _ = _load(db, ident)
                if rank not in range(3) or type(rank) is not int:
                    raise ValueError
                entry = _entry(db, root, plan)
                if team == "Forge" and not any(t == team for t, _, _ in entry.stages):
                    continue
                if state not in ("Tümü", entry.state):
                    continue
                retry = False
                if plan.template == LOCAL and entry.state == "Hata" and len(entry.stages) == 1:
                    status_value, count = db.execute("SELECT status,retries FROM tasks WHERE id=?",
                                                     (plan.child,)).fetchone()
                    retry = status_value == "failed" and count < 2 and _clean(db, plan.child, count, True)
                items.append(Line(plan, PRIORITIES[rank], entry, retry))
            except (ValueError, KeyError, TypeError, OSError, IndexError, RecursionError, OverflowError):
                hidden += 1
    return items, len(rows) > LIMIT, hidden


def manage(line, action, priority=None):
    from .models import TaskStatus as S
    from .recovery import exclusive

    plan = line.plan
    root = submission.workspace()
    with submission.reader(root) as db:
        current, params = _load(db, plan.ident)
        if plan != current or line.entry != _entry(db, root, plan):
            raise PermissionError
        scope = db.execute("SELECT project,version FROM tasks WHERE id=?", (plan.child,)).fetchone()
    if action == "retry":
        if plan.template != LOCAL or submission.evidence(root, params["project"]).digest != params["set"]:
            raise PermissionError
    store = ArtifactStore(root, existing_only=True)
    graph = TaskGraph(store, *scope)
    with exclusive(store), store._write() as db:
        if _load(db, plan.ident)[0] != plan:
            raise PermissionError
        task = graph._record(db, plan.child)
        if action == "priority":
            rank = PRIORITIES.index(priority)
            if not any(row[1] == "priority" for row in db.execute("PRAGMA table_info(department_plans)")):
                db.execute("""ALTER TABLE department_plans ADD COLUMN priority INTEGER
                              NOT NULL DEFAULT 1 CHECK(priority BETWEEN 0 AND 2)""")
            changed = db.execute("UPDATE department_plans SET priority=? WHERE id=? AND priority=?",
                                 (rank, plan.ident, PRIORITIES.index(line.priority)))
            if changed.rowcount != 1:
                raise PermissionError
            return
        if (db.execute("SELECT 1 FROM operator_decisions WHERE project=? AND version=?", scope).fetchone()
                or task.inputs or task.dependencies or task.output_id is not None or
                db.execute("SELECT count(*) FROM tasks WHERE project=? AND version=?", scope).fetchone()[0] != 1):
            raise PermissionError
        if action == "cancel" and line.entry.pending and task.status == S.PENDING:
            target = S.CANCELLED
        elif (action == "retry" and line.retry and task.status == S.FAILED
              and not task.requires_approval and task.kind == submission.KIND):
            target = S.PENDING
        else:
            raise PermissionError
        if not _clean(db, task.id, task.retries, action == "retry"):
            raise PermissionError
        graph._transition(db, task.id, target)
        graph._event(db, task, "plan_retry" if action == "retry" else "plan_cancelled")
