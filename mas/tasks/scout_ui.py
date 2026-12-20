"""Registered public GitHub reviews. Only the interactive entry point runs the pipeline."""
from dataclasses import dataclass
from datetime import datetime
import json
import sys

from mas.artifacts import ArtifactStore
from . import public_academy as crossflow
from . import github_source as gh, submission as sub, control_center as center
from .graph import TaskGraph
from .models import Task
from .review_source import pack, sha

PREFIX = "scout-ui-"
VERSION = "public-v1-"
RESOLVE = "scout.resolve"
FETCH = "scout.fetch"
KINDS = (RESOLVE, FETCH, "forge.scan", "docs.index", "review.summary", "validate", "deliver")
LABELS = ("Scout · Meta bilgileri izni", "Scout · Commit içeriği izni", "Forge · Tarama",
          "Scout · Belge dizini", "Rapor taslağı", "Doğrulama", "Teslim izni")
OUTPUTS = ("search_results", "repo_snapshot", "security_report", "indexed_text",
           "summary_draft", "validation_report", "delivery_manifest")
PARENTS = ((), (0,), (1,), (1, 2), (0, 2, 3), (4,), (4, 5))


def definition(url, goal_hash, *, cross=False):
    gh.repository(url)
    if not sub.HEX.fullmatch(goal_hash):
        raise ValueError
    namespace = [sub.principal(), url]
    if cross:
        namespace.append(crossflow.VERSION)
    scope = (PREFIX + sha(pack(namespace)), (crossflow.VERSION if cross else VERSION) + goal_hash)
    # Commit is unknown until approved resolution. Bind the fetch policy as well.
    policy = gh.intent(FETCH, url, "0" * 40, "pinned")
    request = sha(pack([scope, policy, "deliver"]))[:32]
    return scope, gh.intent(RESOLVE, url, "DEFAULT_REF_ONLY", request)


def plan(url, goal, *, cross=False):
    if (len(goal) > 1500 or len(goal.encode()) > 4096
            or any(not c.isprintable() and c != "\n" for c in goal)):
        raise ValueError
    return definition(url, sha(goal.encode()), cross=cross)


def save(url, goal=""):
    scope, params = plan(url, goal)
    graph = TaskGraph(ArtifactStore(sub.workspace()), *scope)
    return graph.add_task(Task(RESOLVE, params=params, requires_approval=True, max_retries=0)).id


def stored(db, ident):
    if not sub.HEX.fullmatch(ident):
        raise ValueError
    row, = db.execute("""SELECT project,version,params,params_hash FROM tasks
        WHERE id=? AND kind='scout.resolve' AND requires_approval=1 AND max_retries=0
        AND retries=0 AND inputs='[]' AND length(params)<4096 LIMIT 2""", (ident,))
    project, version, raw, checksum = row
    cross = version.startswith(crossflow.VERSION)
    goal_hash = version.removeprefix(crossflow.VERSION if cross else VERSION)
    scope, params = definition(json.loads(raw)["url"], goal_hash, cross=cross)
    if cross:
        from .directorate import _bind
        parent, = db.execute("""SELECT id,name,template FROM department_plans
            WHERE project=? AND version=? AND child=? AND owner=? AND length(name)<=48 LIMIT 2""",
                             (*scope, ident, sha(sub.principal().encode())))
        if _bind(parent[1], parent[2], scope, ident).ident != parent[0]:
            raise ValueError
    if (scope != (project, version) or pack(params) != raw.encode() or sha(pack(params)) != checksum
            or sha(pack([*scope, RESOLVE, params, [], [], True, 0])) != ident):
        raise ValueError
    return scope, params


def pending(root, ident):
    with sub.reader(root) as db:
        scope, params = stored(db, ident)
        rows = db.execute("""SELECT id,status,output_id FROM tasks WHERE project=? AND version=?
                            LIMIT 2""", scope).fetchall()
        if rows != [(ident, "pending", None)] or db.execute("""
            SELECT 1 FROM task_edges WHERE task_id=? OR depends_on=?
            UNION ALL SELECT 1 FROM execution_claims WHERE task_id=?
            UNION ALL SELECT 1 FROM execution_events WHERE task_id=?
            UNION ALL SELECT 1 FROM operator_decisions WHERE task_id=? OR (project=? AND version=?)
            UNION ALL SELECT 1 FROM artifacts WHERE producer=? LIMIT 1
        """, (ident, ident, ident, ident, ident, *scope, ident)).fetchone():
            raise PermissionError
    return scope, params


def check_running(root, scope, ident, current, parents):
    """Re-read the registered chain inside a claimed handler, including terminal decisions."""
    from .board import LABELS as states
    with sub.reader(root) as db:
        actual, params = stored(db, ident)
        if actual != scope:
            raise PermissionError
        row = _stages(db, root, ident, scope, params, states)
        if row.state != states["running"] or len(row.stages) != len(parents) + 1:
            raise PermissionError
        tasks = db.execute("""SELECT id,output_id FROM tasks WHERE project=? AND version=?
                              ORDER BY rowid LIMIT 8""", scope).fetchall()
        if tasks != [(a.producer_task_id, a.id) for a in parents] + [(current, None)]:
            raise PermissionError
        for item in parents:
            if db.execute("SELECT digest FROM artifacts WHERE id=?", (item.id,)).fetchone() != (item.content_hash,):
                raise ValueError


@dataclass(frozen=True, repr=False)
class NetworkWait:
    ident: str
    task: str
    kind: str
    scope: tuple
    params: dict
    pin: bytes | None
    history: tuple


def _unused_network(db, scope, task, ids):
    from .delivery_recovery import _unused
    _unused(db, scope, task)
    if db.execute("""SELECT 1 FROM execution_claims
                     UNION ALL SELECT 1 FROM task_edges WHERE depends_on=? LIMIT 1""",
                  (task,)).fetchone():
        raise PermissionError
    decisions = db.execute("""SELECT task_id FROM operator_decisions WHERE
        (project=? AND version=?) OR task_id=? OR task_id=? LIMIT 2""",
                           (*scope, ids[0], task)).fetchall()
    if decisions != [(ident,) for ident in ids[:-1]]:
        raise PermissionError
    return tuple(db.execute("SELECT seq,event FROM execution_events WHERE task_id=? ORDER BY seq LIMIT 1025",
                            (task,)))


def network_review(root, task):
    from .board import LABELS
    if not sub.HEX.fullmatch(task):
        raise ValueError
    with sub.reader(root) as db:
        (ident,), = db.execute("""SELECT a.id FROM tasks a JOIN tasks t
            ON a.project=t.project AND a.version=t.version WHERE a.kind='scout.resolve'
              AND t.id=? AND t.kind IN ('scout.resolve','scout.fetch')
              AND t.status='awaiting_approval' LIMIT 2""", (task,))
        scope, params = stored(db, ident)
        return _stages(db, root, ident, scope, params, LABELS, network=task)


def resume_network(task):
    from .pipeline import github_review
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError
    root = sub.workspace()
    wait = network_review(root, task)
    return github_review(wait.params["url"], root, registered=wait.ident, network_wait=wait)


def run(ident):
    from .pipeline import github_review
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError
    root = sub.workspace()
    scope, params = pending(root, ident)
    if crossflow.coordinated(scope):
        print("Scout → Forge → Academy · Public belgeler, yerel inbox erişimi yok.")
    return github_review(params["url"], root, registered=ident)


def _decision(db, scope, task, status, gated):
    rows = db.execute("""SELECT operator_hash,decision,attempt FROM operator_decisions
        WHERE project=? AND version=? AND task_id=? LIMIT 2""", (*scope, task)).fetchall()
    if not gated or status in ("pending", "awaiting_approval"):
        if rows:
            raise ValueError
        return
    decision = "rejected" if status == "cancelled" else "approved"
    if rows != [(sha(sub.principal().encode()), decision, 1)]:
        raise ValueError
    events = [row[0] for row in db.execute("""SELECT event FROM execution_events WHERE task_id=? AND attempt=1
                           ORDER BY seq LIMIT 1030""", (task,))]
    # Only unanswered prompts can precede the one durable gate decision.
    start = 1
    while start < len(events) and events[start] == "permission_denied":
        start += 1
    events = events[:1] + events[start:]
    expected = ["approval_required", decision, "cancelled" if decision == "rejected" else "external_intent"]
    if events[:3] != expected or (status == "succeeded" and events != expected + ["succeeded"]):
        raise ValueError


def _bundle(root, scope, ids, chain, data, params):
    """Reconstruct delivery bytes from verified, persisted outputs only."""
    pin, snapshot, scan, docs, report, validation = data
    source = dict(json.loads(pin), source=params["url"], sha256=sha(snapshot),
                  files=gh.inventory(snapshot), excluded=[], intent=params["intent"])
    if (len(report) > 64000 or not report or
            validation != pack({"report": sha(report), "valid": True, "publication": False})):
        raise ValueError
    header = report.decode("utf-8").splitlines()
    if (header[:7] != ["# GitHub proje incelemesi", "", "Kaynak: `" + source["url"] + "`",
                       "Commit: `" + source["commit"] + "`", "",
                       "İlk metadata alımı (UTC): " + source["fetched_utc"], ""]
            or "Snapshot SHA-256: `" + source["sha256"] + "`" not in header):
        raise ValueError
    folder = root / "deliveries" / sha(pack([scope, params["intent"]]))
    target = folder / "rapor.md"
    expected = pack({"source": source, "sources": json.loads(docs)["sources"],
                     "license": json.loads(docs)["license"], "forge": json.loads(scan),
                     "artifacts": chain, "kind": "delivery_manifest", "producer": ids[-1],
                     "inputs": [row["id"] for row in chain[-2:]], "status": "delivered", "publication": False,
                     "report_path": target.relative_to(root).as_posix(), "report_sha256": sha(report)})
    if crossflow.coordinated(scope):
        proof = json.loads(docs)["academy"]
        if (proof["snapshot"] != source["sha256"] or proof["forge"] != sha(scan)
                or "## Academy · Herkese açık belge beyanları" not in header):
            raise ValueError
        expected = pack(dict(json.loads(expected), academy=proof))
    if len(expected) > 65536:
        raise ValueError
    return folder, source, expected


def _verify(root, scope, ids, chain, data, params):
    folder, source, expected = _bundle(root, scope, ids, chain[:-1], data[:-1], params)
    report, manifest = data[4], data[6]
    target = folder / "rapor.md"
    if (manifest != expected or center.read(folder / "manifest.json", sha(expected)) != expected
            or center.read(target, sha(report)) != report):
        raise ValueError
    return (f"Doğrulandı · Önizleme yok\nCommit  {source['commit']}\nUTC  {source['fetched_utc']}"
            f"\nRapor SHA-256  {sha(report)}\nManifest SHA-256  {sha(manifest)}\n{folder.relative_to(root).as_posix()}/"
            "\nrapor.md · manifest.json")


def entry(db, root, ident):
    from .board import Entry, LABELS as states
    scope, plan_params = stored(db, ident)
    try:
        return _stages(db, root, ident, scope, plan_params, states)
    except (OSError, ValueError, KeyError, TypeError, IndexError, RecursionError, OverflowError):
        return Entry(ident, "Scout · " + scope[0][len(PREFIX):][:10], "—", "Hata",
                     (("Scout", "Kayıt doğrulanamadı", "Hata"),),
                     "Görev bağı, onay veya çıktı bütünlüğü doğrulanamadı. Aktarım engellendi."
                     if crossflow.coordinated(scope) else "", scout=True)


def _stages(db, root, ident, scope, plan_params, states, *, recovery=False, network=None):
    from .board import Entry
    rows = db.execute("""SELECT id,kind,status,output_id,updated_at,inputs,params,params_hash,
        requires_approval,max_retries,retries FROM tasks WHERE project=? AND version=?
        ORDER BY rowid LIMIT 8""", scope).fetchall()
    if not 1 <= len(rows) <= 7 or rows[0][0] != ident:
        raise ValueError
    cross = crossflow.coordinated(scope)
    kinds = (*KINDS[:3], crossflow.KIND, *KINDS[4:]) if cross else KINDS
    waiting = len(rows) == 7 and rows[-1][2] == "awaiting_approval"
    if recovery and not waiting:
        raise PermissionError
    stages, ids, chain, data, stamps = [], [], [], [], []
    receipt = ""
    fetch_params = None
    for i, row in enumerate(rows):
        task, kind, status, output, stamp, inputs, raw, checksum, approval, retries, attempt = row
        gated = i in (0, 1, 6)
        parents = [chain[n]["id"] for n in PARENTS[i]]
        deps = sorted(ids[n] for n in PARENTS[i])
        edges = db.execute("""SELECT project,version,depends_on FROM task_edges
            WHERE task_id=? ORDER BY depends_on LIMIT 5""", (task,)).fetchall()
        params = plan_params if i == 0 else fetch_params if i == 1 else {}
        if (kind != kinds[i] or status not in states or approval != gated or attempt != 0
                or retries != (0 if i < 2 else 2) or (i < len(rows)-1 and status != "succeeded")
                or pack(params).decode() != raw or checksum != sha(pack(params))
                or pack(parents).decode() != inputs or edges != [(*scope, d) for d in deps]
                or task != sha(pack([*scope, kind, params, parents, deps, gated, retries]))
                or datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").isoformat(" ") != stamp):
            raise ValueError
        stamps.append(stamp)
        ids.append(task)
        cancelled_before_start = (i == 0 and status == "cancelled" and
            db.execute("SELECT attempt,event FROM execution_events WHERE task_id=? LIMIT 2",
                       (task,)).fetchall() == [(1, "plan_cancelled")])
        _decision(db, scope, task, status, gated and not cancelled_before_start)
        label = ("Reddedildi" if status == "cancelled" and gated and not cancelled_before_start
                 else states[status])
        if status == "succeeded":
            if cross and i == 4 and (len(rows) == 5 or (len(rows) == 6 and rows[5][2] != "succeeded")):
                item, digest, links = center.pending_summary(db, root, task, scope)
                content = None  # Draft bytes are never displayed or delivered.
            else:
                item, digest, links, content = center.artifact(db, root, task, OUTPUTS[i], scope)
            actual = db.execute("""SELECT position,parent FROM artifact_inputs WHERE child=?
                                ORDER BY position LIMIT 5""", (item,)).fetchall()
            if output != item or links != parents or actual != list(enumerate(parents)):
                raise ValueError
            chain.append(dict(id=item, kind=OUTPUTS[i], producer=task, sha256=digest,
                              inputs=links, status="verified"))
            data.append(content)
            if i == 0:
                pin = json.loads(content)
                datetime.strptime(pin["fetched_utc"], "%Y-%m-%dT%H:%M:%S+00:00")
                if pin["url"] != plan_params["url"] or set(pin) != {"url", "commit", "fetched_utc"}:
                    raise ValueError
                fetch_params = gh.intent(FETCH, pin["url"], pin["commit"], "pinned")
            if cross and i == 2 and crossflow.blocked(data[1], content):
                if len(rows) != 3:
                    raise ValueError
                stages.append(("Forge", LABELS[i], label))
                stages.append(("Academy", "Belge aktarımı", "Engelli"))
                return Entry(ident, crossflow.TEMPLATE, max(stamps), "Engelli", tuple(stages),
                             "Forge riskli kalıp buldu. Academy aktarımı ve teslim durduruldu.", scout=True)
            if cross and i == 3:
                proof = json.loads(content)["academy"]
                if proof["snapshot"] != sha(data[1]) or proof["forge"] != sha(data[2]):
                    raise ValueError
            if cross and i == 5 and content != pack({
                    "report": sha(data[4]), "valid": True, "publication": False}):
                raise ValueError
            if i == 6:
                receipt = _verify(root, scope, ids, chain, data, fetch_params)
        elif output is not None:
            raise ValueError
        team = "Forge" if i == 2 else "Academy" if cross and i in (3, 4, 5) else "Scout"
        title = "Academy · Public belge dizini" if cross and i == 3 else LABELS[i]
        stages.append((team, title, label))
    eligible = False
    network_task = ""
    if network is not None and (len(rows) > 2 or ids[-1] != network or rows[-1][2] != "awaiting_approval"):
        raise PermissionError
    if waiting:
        from .delivery_recovery import prepare, idle
        plan = prepare(db, root, scope, ids, chain, data, fetch_params)
        if recovery:
            return plan
        eligible = idle(root)
        receipt = ("Yalnız yerel teslim bekliyor. Teslim onayına dön ile yeni terminal açın."
                   if eligible else "Başka işlem açık. Terminali kontrol edip yenileyin.")
    elif stages[-1][2] == "Onay bekliyor":
        from .delivery_recovery import idle
        if len(rows) > 2:
            raise PermissionError
        history = _unused_network(db, scope, ids[-1], ids)
        if network is not None:
            return NetworkWait(ident, network, rows[-1][1], scope, plan_params,
                               data[0] if data else None, history)
        if idle(root):
            network_task = ids[-1]
            receipt = "Ağ izni bekliyor. Ağ onayına dön ile yeni kod alın."
        else:
            receipt = "Ağ izni bekliyor. Mevcut terminali kontrol edin."
    state = stages[-1][2]
    if state == "Tamamlandı" and not receipt:
        state = "Kesildi"
    if state == "Bekliyor" and len(rows) == 1:
        if db.execute("SELECT 1 FROM execution_events WHERE task_id=? LIMIT 1", (ident,)).fetchone():
            raise ValueError
    if cross and state in ("Kesildi", "Hata", "Reddedildi", "İptal edildi"):
        receipt = f"{stages[-1][1]} · {state}. Sonraki aşamalar için doğrulanmış çıktı yok."
    return Entry(ident, crossflow.TEMPLATE if cross else "Scout · " + scope[0][len(PREFIX):][:10], max(stamps), state,
                 tuple(stages), receipt, scout=True, delivery_ready=eligible, network_task=network_task)


if __name__ == "__main__":
    try:
        if len(sys.argv) != 3 or sys.argv[1] not in ("--submission", "--network"):
            raise ValueError
        # With python -m, this file runs as __main__. Use the same module
        # as pipeline for both snapshots so NetworkWait has one type.
        from . import scout_ui
        action = scout_ui.resume_network if sys.argv[1] == "--network" else scout_ui.run
        state, _ = action(sys.argv[2])
    except (Exception, KeyboardInterrupt):
        state = None
    from .approval import finish_terminal
    finish_terminal(state)
