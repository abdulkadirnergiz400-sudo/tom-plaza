"""Local production and separate operator-gated, create-only exports."""
import os
import sys
from dataclasses import dataclass

from mas.artifacts import ArtifactStore, ArtifactStatus as A
from mas.artifacts.store import _check_path
from . import products, product_spec as spec, submission as sub
from .approval import ApprovalGate, display_notice
from .executor import TaskExecutor, Handler, Result
from .graph import TaskGraph
from .models import Task, TaskStatus as S
from .review_source import pack, sha

FORMATS = ("xlsx", "pdf")


@dataclass(frozen=True)
class Source:
    parent: str
    project: str
    definition: dict
    inputs: tuple

    def scope(self, fmt, export=False):
        if fmt not in FORMATS:
            raise ValueError
        return self.project, ("export-" if export else "make-") + fmt + "-" + self.definition["id"]


def source(db, root, parent):
    from .directorate import _load
    plan, params = _load(db, parent)
    if plan.template != products.TEAM or products.entry(db, root, plan.child).state != "Tamamlandı":
        raise PermissionError
    scope, _ = products.stored(db, plan.child)
    draft, digest, _, _ = sub.center.artifact(db, root, plan.child, "summary_draft", scope)
    proof, = db.execute("SELECT output_id FROM tasks WHERE project=? AND version=? AND kind='validate'",
                        scope).fetchone()
    return Source(parent, scope[0], spec.architect(params, plan.child, draft, digest), (draft, proof))


def path(root, src, fmt):
    src.scope(fmt)
    if not sub.HEX.fullmatch(src.definition["id"]):
        raise ValueError
    if "key" in src.definition:
        from .product_registry import check
        check(src.definition)
    return _check_path(root / "exports" / src.definition["id"] / (src.definition.get("key", "butce") + "." + fmt))


def job(src, fmt, output=None):
    if output is None:
        return Task("product." + fmt, src.inputs, src.definition, max_retries=1)
    item, digest, _ = output
    return Task("product.export." + fmt, (item,), dict(product=src.definition["id"], sha256=digest,
                format=fmt, plan=src.parent), requires_approval=True, max_retries=0)


def record(db, src, fmt, output=None):
    task = job(src, fmt, output)
    scope = src.scope(fmt, output is not None)
    key = sha(pack([*scope, task.kind, task.params, task.inputs, [], task.requires_approval, task.max_retries]))
    rows = db.execute("""SELECT id,status,output_id,kind,params,params_hash,inputs,requires_approval,
        max_retries,retries,updated_at FROM tasks WHERE project=? AND version=? LIMIT 2""", scope).fetchall()
    if not rows:
        return None
    row, = rows
    if (row[0] != key or row[3:9] != (task.kind, pack(task.params).decode(), sha(pack(task.params)),
            pack(task.inputs).decode(), int(task.requires_approval), task.max_retries)
            or not 0 <= row[9] <= task.max_retries
            or db.execute("SELECT 1 FROM task_edges WHERE task_id=?", (key,)).fetchone()):
        raise ValueError
    return row


def binary(db, root, src, fmt, *, draft=False):
    row = record(db, src, fmt)
    if not row or row[1] != "succeeded":
        raise PermissionError
    key, _, item = row[:3]
    digest, status = db.execute("""SELECT a.digest,a.status FROM artifacts a
        JOIN artifact_blobs b ON a.digest=b.digest AND b.available=1
        JOIN task_artifacts t ON a.id=t.id WHERE a.id=? AND a.producer=? AND a.kind=? AND t.project=?""",
        (item, key, "product_"+fmt, src.project)).fetchone()
    links = db.execute("SELECT position,parent FROM artifact_inputs WHERE child=? ORDER BY position LIMIT 3",
                       (item,)).fetchall()
    events = db.execute("SELECT event FROM execution_events WHERE task_id=? AND attempt=? ORDER BY seq LIMIT 3",
                        (key, row[9]+1)).fetchall()
    if (not sub.HEX.fullmatch(digest) or links != list(enumerate(src.inputs))
            or status not in (("verified", "draft") if draft else ("verified",))
            or events != [("local_permitted",), ("succeeded",)]):
        raise ValueError
    data = sub.center.read(root / "artifacts" / digest[:2] / digest, digest, limit=512000)
    return item, digest, data


def render(fmt, definition):
    from . import product_quality
    legacy = definition["schema"] == "student-budget-v1"
    if not legacy:
        from .product_registry import check
        check(definition)
    if fmt == "pdf":
        from .product_pdf import generate
    elif fmt == "xlsx" and legacy:
        from .product_excel import generate
    elif fmt == "xlsx":
        from .product_tables import workbook as generate
    else:
        raise ValueError("Unsupported product format")
    data = generate(definition)
    product_quality.inspect(fmt, data, definition)
    return data


def produce(parent):
    from . import product_excel, product_pdf  # Check installed generators before creating tasks.
    from .product_quality import inspect
    root = sub.workspace()
    with sub.reader(root) as db:
        src = source(db, root, parent)
    store = ArtifactStore(root, existing_only=True, max_artifact_bytes=512000, max_read_bytes=512000)
    for fmt in FORMATS:
        graph = TaskGraph(store, *src.scope(fmt))
        with sub.reader(root) as db:
            if source(db, root, parent) != src:
                raise PermissionError
            record(db, src, fmt)
        task = graph.add_task(job(src, fmt))

        def build(inputs, params, kind=fmt):
            if (params != src.definition or len(inputs) != 2 or sha(inputs[0]) != params["source"]["sha256"]
                    or inputs[1] != products.proof(inputs[0])):
                raise ValueError
            return Result(render(kind, params))

        if task.status != S.SUCCEEDED:
            handler = Handler(build, "product_"+fmt, pure=True)
            TaskExecutor(graph, {task.kind: handler}).run(only=task.id)
        with sub.reader(root) as db:
            if source(db, root, parent) != src:
                raise PermissionError
            item, digest, data = binary(db, root, src, fmt, draft=True)
        if inspect(fmt, data, src.definition) != digest:
            raise ValueError
        if store.get(item).status == A.DRAFT:
            store.decide(item, A.VERIFIED)


def unused(db, src, fmt, output):
    row = record(db, src, fmt, output)
    if not row:
        return True
    key = row[0]
    if row[1] not in ("pending", "awaiting_approval") or row[2] is not None:
        return False
    if db.execute("""SELECT 1 FROM operator_decisions WHERE task_id=?
        UNION ALL SELECT 1 FROM execution_claims WHERE task_id=?
        UNION ALL SELECT 1 FROM artifacts WHERE producer=? LIMIT 1""", (key, key, key)).fetchone():
        return False
    events = db.execute("SELECT attempt,event FROM execution_events WHERE task_id=? ORDER BY seq LIMIT 1025",
                        (key,)).fetchall()
    if row[1] == "pending":
        return not events
    return bool(events and len(events) <= 1024 and events[0] == (1, "approval_required")
                and all(e == (1, "permission_denied") for e in events[1:]))


def history(db, root, parent):
    src = source(db, root, parent)
    lines = ["Üretim geçmişi · " + src.definition["id"][:12]]
    definition = src.definition
    lines.append(f'{definition["type"]} · {definition["schema"]} · {definition["design"]["theme"]}')
    ready = []
    generate = False
    for fmt in FORMATS:
        row = record(db, src, fmt)
        title = "Excel" if fmt == "xlsx" else "PDF"
        if not row or row[1] != "succeeded":
            state = "Henüz üretilmedi" if not row else sub.center.STATUS[row[1]]
            lines.append(title + " · " + state)
            generate |= not row or row[1] in ("pending", "running")
            continue
        if db.execute("SELECT status FROM artifacts WHERE id=?", (row[2],)).fetchone() == ("draft",):
            lines.append(title + " · Kalite kontrolü bekliyor")
            generate = True
            continue
        output = binary(db, root, src, fmt)
        labels = definition["sheets" if fmt == "xlsx" else "pages"]
        checks = "Formüller ve giriş kuralları" if fmt == "xlsx" else "A4, metin ve Türkçe karakterler"
        if fmt == "xlsx":
            checks = definition.get("quality", checks)
        lines.extend((f"{title} · {row[10]} UTC · {checks} doğrulandı", " / ".join(labels),
                      f"{len(output[2])} bayt · SHA-256 {output[1]}"))
        target = path(root, src, fmt)
        export = record(db, src, fmt, output)
        if unused(db, src, fmt, output) and not target.exists():
            ready.append(fmt)
            lines.append("Dışa aktarılmadı · Terminal onayı gerekir")
        elif export and export[1] == "succeeded":
            receipt = job(src, fmt, output)
            decision = db.execute("""SELECT operator_hash,decision,attempt FROM operator_decisions
                WHERE task_id=? AND project=? AND version=?""", (export[0], *src.scope(fmt, True))).fetchall()
            proof = db.execute("""SELECT a.digest FROM artifacts a JOIN artifact_blobs b
                ON a.digest=b.digest AND b.available=1 JOIN task_artifacts t ON t.id=a.id
                WHERE a.id=? AND a.producer=? AND a.kind='delivery_manifest' AND a.status='verified'
                AND t.project=?""", (export[2], export[0], src.project)).fetchone()
            if decision != [(sha(sub.principal().encode()), "approved", 1)] or proof != (sha(pack(receipt.params)),):
                lines.append("Dışa aktarım kanıtı eksik · Tekrar yok")
                continue
            digest = proof[0]
            sub.center.read(root / "artifacts" / digest[:2] / digest, digest)
            try:
                sub.center.read(target, output[1], limit=512000)
                lines.append("Dışa aktarıldı · " + str(target.relative_to(root)))
            except (OSError, ValueError):
                lines.append("Hedef dosya değişmiş veya eksik · Tekrar yok")
        elif export and export[1] == "cancelled":
            lines.append("Dışa aktarım reddedildi")
        else:
            lines.append("Hedef dolu veya işlem belirsiz · Tekrar yok")
    return "\n".join(lines), generate, tuple(ready)


def export(parent, fmt):
    from .product_quality import inspect
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError
    root = sub.workspace()
    with sub.reader(root) as db:
        src = source(db, root, parent)
        target = path(root, src, fmt)
        output = binary(db, root, src, fmt)
        if not unused(db, src, fmt, output) or target.exists():
            raise PermissionError
    if inspect(fmt, output[2], src.definition) != output[1]:
        raise ValueError
    graph = TaskGraph(ArtifactStore(root, existing_only=True, max_read_bytes=512000), *src.scope(fmt, True))
    task = graph.add_task(job(src, fmt, output))
    operator = sub.principal()
    gate = ApprovalGate({(*graph.scope, task.kind): {operator}}, retry_input=True)

    def write(inputs, params):
        if (inputs != (output[2],) or params != job(src, fmt, output).params
                or sub.principal() != operator or sub.workspace() != root):
            raise PermissionError
        with sub.reader(root) as db:
            if (source(db, root, parent) != src or binary(db, root, src, fmt) != output
                    or record(db, src, fmt, output)[1] != "running"
                    or db.execute("""SELECT operator_hash,decision,attempt FROM operator_decisions
                        WHERE task_id=? AND project=? AND version=?""", (task.id, *graph.scope)).fetchall()
                    != [(sha(operator.encode()), "approved", 1)]):
                raise PermissionError
        path(root, src, fmt).parent.mkdir(parents=True, exist_ok=True)
        with path(root, src, fmt).open("xb") as stream:
            stream.write(inputs[0])
            stream.flush()
            os.fsync(stream.fileno())
        sub.center.read(target, output[1], limit=512000)
        return Result(pack(params))

    display_notice(f"Yalnız yerel {fmt} dışa aktarımı\nHedef {target}\nSHA-256 {output[1]}")
    TaskExecutor(graph, {task.kind: Handler(write, "delivery_manifest")}, gate).run(only=task.id)
    done = graph.get(task.id)
    if done.status == S.SUCCEEDED:
        graph.store.decide(done.output_id, A.VERIFIED)
    return done.status


if __name__ == "__main__":
    try:
        if len(sys.argv) != 3 or sys.argv[1] not in FORMATS:
            raise ValueError
        status = export(sys.argv[2], sys.argv[1])
        display_notice({S.SUCCEEDED: "Dosya oluşturuldu ve doğrulandı.", S.CANCELLED: "Reddedildi.",
                        S.AWAITING_APPROVAL: "Karar yok. Yenileyip yeni kod isteyin."}.get(
                            status, "İşlem durdu. Hedefi kontrol edin. Otomatik tekrar yok."))
    except (Exception, KeyboardInterrupt):
        status = None
        display_notice("Kapsam, kanıt veya hedef doğrulanamadı. Üzerine yazılmadı.")
    try:
        input("Yenile seçin. Kapatmak için Enter: ")
    except (EOFError, KeyboardInterrupt):
        pass
    raise SystemExit(0 if status == S.SUCCEEDED else 1)
