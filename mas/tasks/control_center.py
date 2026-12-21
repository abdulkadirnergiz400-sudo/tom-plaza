"""Bounded, read-only view of the Sprint 08 first-use workspace."""
from contextlib import closing
from datetime import datetime
import json
import os
import re
import sqlite3
import stat
import sys
import time

from mas.artifacts.store import _check_path
from . import doctor, public_academy
from .academy_review import scope
from .review_source import pack, sha

SCOPE = scope("demo")
PAGES = ("Genel Durum", "Görevler", "Academy", "Scout/Forge", "Raporlar", "Onaylar ve Denetim")
STAGES = {
    "academy.catalog": "Academy · Belge kaydı", "forge.scan": "Forge · Tarama",
    "academy.index": "Academy · Dizin", "review.summary": "Rapor taslağı",
    "validate": "Doğrulama", "deliver": "Teslim",
    "scout.resolve": "Scout · Kaynak", "scout.fetch": "Scout · Alma",
}
STATUS = {
    "pending": "Bekliyor", "running": "Çalışıyor", "blocked": "Engelli",
    "awaiting_approval": "Onay bekliyor", "failed": "Başarısız",
    "succeeded": "Tamamlandı", "cancelled": "İptal edildi", "interrupted": "Kesildi",
}
PRODUCERS = {
    "search_results": "academy.catalog", "security_report": "forge.scan",
    "indexed_text": "academy.index", "summary_draft": "review.summary",
    "validation_report": "validate", "delivery_manifest": "deliver",
}
# Only the published synthetic demo is eligible for preview, never arbitrary Markdown.
CATALOG = "3fdc60490e05944b19db3622c6e1700069f07c59c8162e33e81a8f50d57bc1e7"
REPORT = "bb0ae4aa6dda6af52d56c13c176600062fcec5aaa3ea42955ed4e30d97228549"
STEP = "Ayrı PowerShell penceresinde proje kökünden .\\tom-review.cmd çalıştırın."
EMPTY = "Henüz demo kaydı yok. " + STEP
ERROR = "Kayıtlar okunamadı. İzinleri kontrol edin ve işlem bitince yenileyin."
BLOCKED = "Teslim doğrulanamadı. Önizleme kapalı."


def regular(path, limit):
    info = _check_path(path).lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
        raise ValueError
    return info


def read(path, digest, *, limit=65536):
    info = regular(path, limit)
    with path.open("rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError
        data = stream.read(limit + 1)
    if len(data) > limit or sha(data) != digest:
        raise ValueError
    return data


def artifact(db, root, producer, kind, scope=SCOPE):
    return _checked_artifact(db, root, producer, kind, scope, "verified")


def pending_summary(db, root, producer, scope):
    """Check Academy draft bytes without exposing them to the viewer or delivery."""
    if not scope[0].startswith("gui-") and not public_academy.coordinated(scope):
        raise ValueError
    item, digest, inputs, _ = _checked_artifact(
        db, root, producer, "summary_draft", scope, "draft")
    return item, digest, inputs


def _checked_artifact(db, root, producer, kind, scope, status):
    scout = scope[0].startswith("scout-ui-")
    if scout:
        stage = {**PRODUCERS, "search_results": "scout.resolve",
                 "repo_snapshot": "scout.fetch", "indexed_text": (
                     public_academy.KIND if public_academy.coordinated(scope) else "docs.index")}[kind]
    elif scope != SCOPE and kind == "search_results":
        stage = "academy.review"
    else:
        stage = PRODUCERS[kind]
    item, = db.execute("""
        SELECT a.id,a.digest,t.inputs FROM tasks t
        JOIN artifacts a ON t.output_id=a.id AND a.producer=t.id
        JOIN task_artifacts ta ON ta.id=a.id AND ta.project=t.project
        JOIN artifact_blobs b ON b.digest=a.digest AND b.available=1
        WHERE t.project=? AND t.version=? AND t.id=? AND a.kind=? AND t.kind=?
          AND t.status='succeeded' AND a.status=? LIMIT 2
    """, (*scope, producer, kind, stage, status))
    ident, digest, inputs = item
    if not re.fullmatch("[0-9a-f]{64}", digest) or not re.fullmatch("[0-9a-f]{32}", ident):
        raise ValueError
    limit = 4_000_000 if scout and kind == "repo_snapshot" else 65536
    data = read(root / "artifacts" / digest[:2] / digest, digest, limit=limit)
    return ident, digest, json.loads(inputs), data


def preview(db, root, producer):
    _, digest, inputs, raw = artifact(db, root, producer, "delivery_manifest")
    folder = root / "deliveries" / sha(pack([SCOPE, CATALOG, CATALOG]))
    if read(folder / "manifest.json", digest) != raw:
        raise ValueError
    doc = json.loads(raw)
    report = folder / "rapor.md"
    if (pack(doc) != raw or doc["producer"] != producer or doc["status"] != "delivered"
            or doc["kind"] != "delivery_manifest" or doc["publication"] is not False
            or doc["report_path"] != report.relative_to(root).as_posix()
            or doc["report_sha256"] != REPORT or doc["source"]["sha256"] != CATALOG
            or doc["inputs"] != inputs or len(doc["artifacts"]) != 5):
        raise ValueError
    ids = []
    kinds = ("search_results", "security_report", "indexed_text", "summary_draft", "validation_report")
    for kind, row in zip(kinds, doc["artifacts"]):
        ident, checksum, parents, data = artifact(db, root, row["producer"], kind)
        if (row["id"] != ident or row["kind"] != kind or row["status"] != "verified"
                or row["sha256"] != checksum or row["inputs"] != parents
                or parents != (ids[-1:] if kind == "validation_report" else ids)):
            raise ValueError
        if kind == "search_results" and checksum != CATALOG:
            raise ValueError
        if kind == "summary_draft" and checksum != REPORT:
            raise ValueError
        if kind == "security_report" and pack(doc["forge"]) != data:
            raise ValueError
        if kind == "indexed_text" and pack(doc["academy"]) != data:
            raise ValueError
        ids.append(ident)
    if inputs != ids[-2:]:
        raise ValueError
    text = read(report, REPORT).decode("utf-8")
    return (f"Doğrulandı   ·   SHA-256\n{REPORT}\n\n{folder.relative_to(root).as_posix()}/"
            f"\nrapor.md  ·  manifest.json\nManifest SHA-256\n{digest}\n\n{text}")


def pages(db, root):
    rows = db.execute("""
        SELECT kind,status,updated_at,id FROM tasks WHERE project=? AND version=?
        AND length(kind)<=64 AND length(status)<=32 AND length(updated_at)=19 AND length(id)=64
        ORDER BY updated_at DESC,rowid DESC LIMIT 100
    """, SCOPE).fetchall()
    if not rows:
        return dict.fromkeys(PAGES, EMPTY)
    audit = db.execute("""
        SELECT d.task_id,d.decision,d.decided FROM operator_decisions d
        JOIN tasks t ON t.id=d.task_id AND t.project=d.project AND t.version=d.version
        WHERE d.project=? AND d.version=? AND t.kind='deliver' AND t.requires_approval=1
        AND length(d.task_id)=64 AND length(d.decision)<=16 AND length(d.decided)=19
        ORDER BY d.decided DESC,d.rowid DESC LIMIT 100
    """, SCOPE).fetchall()
    tasks, decisions, latest = [], [], {}
    for kind, status, stamp, task in rows:
        if kind in STAGES and re.fullmatch("[0-9a-f]{64}", task):
            line = f"{datetime.fromisoformat(stamp)}   ·   {STAGES[kind]}   ·   {STATUS[status]}"
            tasks.append(line + "   /   " + task[:10])
            latest.setdefault(kind, line)
    for task, action, stamp in audit:
        if re.fullmatch("[0-9a-f]{64}", task):
            label = {"approved": "Onaylandı", "rejected": "Reddedildi"}[action]
            decisions.append(f"{datetime.fromisoformat(stamp)}   ·   {label}   /   {task[:10]}")
    result = "Doğrulanmış teslim yok."
    report = result + "\n\n" + STEP
    for kind, status, _, task in rows:
        if kind == "deliver" and status == "succeeded":
            try:
                if next(a for t, a, _ in audit if t == task) != "approved":
                    raise ValueError
                report = preview(db, root, task)
                result = "Rapor ve manifest doğrulandı."
            except (ValueError, TypeError, KeyError, OSError, StopIteration, IndexError):
                result = report = BLOCKED
            break
    academy = [latest[k] for k in ("academy.catalog", "academy.index") if k in latest]
    scout = latest.get("scout.fetch", latest.get("scout.resolve", "Scout   ·   Bağlı / çalıştırılmadı"))
    return dict(zip(PAGES, [
        f"Demo   /   {SCOPE[1]}\n\n{result}\n\nGösterilen görev sayısı   {len(tasks)}"
        f"\nTeslim kararları   {len(decisions)}\n\n{STEP}",
        "\n\n".join(tasks) or EMPTY, "\n\n".join(academy) or "Academy kaydı yok.",
        scout + "\n\n" + latest.get("forge.scan", "Forge kaydı yok."), report,
        "Onay yalnız terminalde verilir.\n\n" + ("\n\n".join(decisions) or "Teslim kararı yok."),
    ]))


def snapshot(path):
    info = regular(path, 64 * 1024**2)
    for suffix in ("-wal", "-journal", "-shm"):
        try:
            side = regular(path.with_name(path.name + suffix), 64 * 1024**2)
        except FileNotFoundError:
            continue
        if suffix != "-shm" and side.st_size:
            raise ValueError
    return info.st_ino, info.st_size, info.st_mtime_ns


def load():
    try:
        if sys.version_info < (3, 10) or not doctor.packages():
            return dict.fromkeys(PAGES, "Kurulumu .\\tom-doctor.cmd ile kontrol edin.")
        root = doctor.workspace()
        path = root / "data" / "tom_core.db"
        try:
            before = snapshot(path)
        except FileNotFoundError:
            return dict.fromkeys(PAGES, EMPTY)
        # Never create WAL/SHM files. Only display a stable checkpoint.
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA temp_store=MEMORY")
            deadline = time.monotonic() + 3
            db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
            result = pages(db, root)
        if snapshot(path) != before:
            raise ValueError
        return result
    except Exception:
        # Do not surface exception messages, database contents or personal paths.
        return dict.fromkeys(PAGES, ERROR)
