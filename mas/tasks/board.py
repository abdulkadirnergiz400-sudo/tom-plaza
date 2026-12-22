"""Scoped, read-only Academy dashboard. No raw goal, document or SQL text leaves here."""
from dataclasses import dataclass
from datetime import datetime
import re

from . import submission as sub, products
from .control_center import STATUS, STAGES
from .review_source import sha, pack

LIMIT = 100
KINDS = (sub.KIND, "forge.scan", "academy.index", "review.summary", "validate", "deliver")
OUTPUTS = ("search_results", "security_report", "indexed_text", "summary_draft", "validation_report")
DEPARTMENTS = ("Tümü", "Academy", "Forge", "Scout", products.TEAM)
STATES = ("Tümü", "Bekliyor", "Onay bekliyor", "Tamamlandı", "Hata", "Kesildi",
          "Reddedildi", "Çalışıyor", "Engelli", "İptal edildi")
LABELS = dict(STATUS, failed="Hata")
ERROR = "Kayıtlar doğrulanamadı. Terminal işlemi bittikten sonra yenileyin ve izinleri kontrol edin."


@dataclass(frozen=True)
class Entry:
    ident: str
    project: str
    updated: str
    state: str
    stages: tuple
    receipt: str = ""
    scout: bool = False
    delivery_ready: bool = False
    network_task: str = ""
    product: bool = False
    unsupported: bool = False
    can_generate: bool = False
    exports: tuple = ()

    @property
    def pending(self):
        return self.state == "Bekliyor" and len(self.stages) == 1

    def detail(self):
        return "\n".join([self.project + "  ·  " + self.ident[:16], *(
            f"{label}  ·  {status}" for _, label, status in self.stages), self.receipt]).strip()


def inspect(db, root, ident):
    scope, params = sub.stored(db, ident)
    rows = db.execute("""SELECT id,kind,status,output_id,updated_at,inputs,params,params_hash,
                        requires_approval,max_retries,retries FROM tasks
                        WHERE project=? AND version=? ORDER BY rowid LIMIT 7""", scope).fetchall()
    if not 1 <= len(rows) <= len(KINDS) or rows[0][0] != ident:
        raise ValueError
    stages, stamps, outputs, producers = [], [], [], []
    receipt = ""
    for index, row in enumerate(rows):
        task, kind, status, output, stamp, inputs, raw, checksum, approval, retries, attempt = row
        if (kind != KINDS[index] or status not in LABELS or approval != int(kind == "deliver")
                or retries != 2 or not 0 <= attempt <= retries
                or (index < len(rows) - 1 and status != "succeeded")):
            raise ValueError
        if datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").isoformat(" ") != stamp:
            raise ValueError
        stamps.append(stamp)
        # The local catalog, scan, index, summary, validation and delivery form one DAG.
        start = (0, 0, 0, 0, 3, 3)[index]
        parents = outputs[start:]
        deps = sorted(producers[start:])
        edges = db.execute("""SELECT project,version,depends_on FROM task_edges
                              WHERE task_id=? ORDER BY depends_on LIMIT 5""", (task,)).fetchall()
        definition = params if not index else {}
        if (edges != [(*scope, dep) for dep in deps] or pack(parents).decode() != inputs
                or pack(definition).decode() != raw or sha(pack(definition)) != checksum
                or sha(pack([*scope, kind, definition, parents, deps, bool(approval), retries])) != task):
            raise ValueError
        decisions = db.execute("""SELECT operator_hash,decision,attempt FROM operator_decisions
            WHERE project=? AND version=? AND task_id=? LIMIT 2""", (*scope, task)).fetchall()
        label = LABELS[status]
        if decisions:
            (operator, decision, number), = decisions
            if (kind != "deliver" or operator != sha(sub.principal().encode())
                    or number != attempt + 1 or decision not in ("approved", "rejected")):
                raise ValueError
            if decision == "rejected":
                if status != "cancelled":
                    raise ValueError
                label = "Reddedildi"
            elif status not in ("running", "succeeded", "failed", "interrupted"):
                raise ValueError
        elif kind == "deliver" and status in ("succeeded", "running"):
            raise ValueError
        if status == "succeeded":
            if not re.fullmatch("[0-9a-f]{32}", output or ""):
                raise ValueError
            if kind != "deliver":
                output_kind = OUTPUTS[index]
                try:
                    # Validation promotes the summary atomically. Before that point
                    # only check its provenance and bytes, never issue a receipt.
                    if kind == "review.summary" and (len(rows) == 4 or (
                            len(rows) == 5 and rows[4][1] == "validate"
                            and rows[4][2] in ("pending", "running", "interrupted", "failed", "cancelled"))):
                        item, digest, links = sub.center.pending_summary(db, root, task, scope)
                    else:
                        item, digest, links, _ = sub.center.artifact(db, root, task, output_kind, scope)
                except (ValueError, OSError, KeyError, TypeError, IndexError, RecursionError):
                    return Entry(ident, params["project"], max(stamps), "Hata",
                                 tuple(stages) + (("Forge" if index == 1 else "Academy",
                                                   "Çıktı doğrulanamadı", "Hata"),))
                actual = db.execute("""SELECT position,parent FROM artifact_inputs WHERE child=?
                                    ORDER BY position LIMIT 5""", (item,)).fetchall()
                if (item != output or links != parents or actual != list(enumerate(parents))
                        or (not index and params["set"] != digest)):
                    raise ValueError
            if kind == "deliver":
                try:
                    receipt = sub.delivery(db, root, scope, params, task)
                except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError):
                    label = "Hata"
                    receipt = "Teslim doğrulanamadı. Dosya yolları gizlendi."
            outputs.append(output)
            producers.append(task)
        elif output is not None:
            raise ValueError
        name = "Academy · Belge kaydı" if not index else STAGES[kind]
        stages.append(("Forge" if kind == "forge.scan" else "Academy", name, label))
    state = stages[-1][2]
    if state == "Tamamlandı" and len(rows) < len(KINDS):
        state = "Kesildi"
    return Entry(ident, params["project"], max(stamps), state, tuple(stages), receipt)


def page(department="Tümü", state="Tümü", offset=0):
    if department not in DEPARTMENTS or state not in STATES or type(offset) is not int or offset < 0:
        raise ValueError
    root = sub.workspace()
    path = root / "data/tom_core.db"
    if not path.exists():
        return [], False, "Gerçek görev kaydı yok. Yeni Görev ile başlayın."
    items = []
    hidden = False
    with sub.reader(root) as db:
        rows = db.execute("""SELECT a.id, MAX(t.updated_at) AS stamp, a.kind FROM tasks a
            JOIN tasks t ON a.project=t.project AND a.version=t.version
            WHERE (a.kind='academy.review' OR (a.kind='review.summary' AND a.project GLOB 'product-*')
                   OR (a.kind='scout.resolve' AND a.project GLOB 'scout-ui-*'))
              AND length(a.id)=64
            GROUP BY a.rowid ORDER BY stamp DESC,a.rowid DESC LIMIT ? OFFSET ?""",
                          (LIMIT + 1, offset)).fetchall()
        for ident, _, kind in rows[:LIMIT]:
            try:
                if kind == "review.summary":
                    item = products.entry(db, root, ident)
                elif kind == "scout.resolve":
                    from .scout_ui import entry
                    item = entry(db, root, ident)
                else:
                    item = inspect(db, root, ident)
            except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError, IndexError):
                hidden = True
                continue
            if department == "Tümü":
                match = state in ("Tümü", item.state)
            else:
                match = any(team == department and state in ("Tümü", status)
                            for team, _, status in item.stages)
            if match:
                items.append(item)
    verified = sum(not item.product and item.state == "Tamamlandı" for item in items)
    message = f"{len(items)} istek  ·  {verified} doğrulanmış teslim"
    drafts = sum(item.product and item.state == "Tamamlandı" for item in items)
    if drafts:
        message += f"  ·  {drafts} yerel ürün taslağı"
    if items:
        message += "  ·  Son güncelleme: " + items[0].project
    if not rows:
        message = "Bu sayfada görev kaydı yok."
    elif not items:
        message = "Bu sayfada gösterilebilen eşleşme yok."
    if hidden:
        message += "  ·  Yalnız doğrulanmış kapsamlar gösterilir."
    return items, len(rows) > LIMIT, message


def resume(terminal, selected):
    if selected.product:
        raise PermissionError
    if selected.scout and selected.network_task:
        terminal.network(selected.ident, selected.network_task)
        return
    if not selected.pending:
        raise ValueError
    if selected.scout:
        terminal.scout(selected.ident)
        return
    root = sub.workspace()
    with sub.reader(root) as db:
        current = inspect(db, root, selected.ident)
        if current != selected or not current.pending:
            raise ValueError
        _, params = sub.stored(db, current.ident)
    # Terminal.start rechecks the current document set and the exact persisted intent.
    terminal.start(current.project, params["goal"], current.ident)


def work(result, filters, terminal, selected=None, delivery=False):
    try:
        if delivery:
            if not selected or not selected.scout or not selected.delivery_ready:
                raise PermissionError
            terminal.delivery(selected.ident)
            result.put(([], False, "Teslim terminali açıldı. Yeni karar sonrası yenileyin."))
        elif selected is not None:
            resume(terminal, selected)
            message = "Terminal açıldı. Onay terminalden verilir. İşlem bitince yenileyin."
            result.put(([], False, message))
        else:
            result.put(page(*filters))
    except Exception:
        result.put(([], False, ERROR if selected is None else
                    "Devam edilemedi. Kayıt, dosyalar veya durum değişmiş olabilir. Yenileyin."))
