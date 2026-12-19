"""Registered public GitHub reviews. Only the interactive entry point runs the pipeline."""
from datetime import datetime
import json
import sys

from mas.artifacts import ArtifactStore
from . import github_source as gh, submission as sub, control_center as center
from .graph import TaskGraph
from .models import Task
from .review_source import pack, sha, inspect, index, render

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


def definition(url, goal_hash):
    gh.repository(url)
    if not sub.HEX.fullmatch(goal_hash):
        raise ValueError
    scope = (PREFIX + sha(pack([sub.principal(), url])), VERSION + goal_hash)
    # Commit is unknown until approved resolution. Bind the fetch policy as well.
    policy = gh.intent(FETCH, url, "0" * 40, "pinned")
    request = sha(pack([scope, policy, "deliver"]))[:32]
    return scope, gh.intent(RESOLVE, url, "DEFAULT_REF_ONLY", request)


def plan(url, goal):
    if (len(goal) > 1500 or len(goal.encode()) > 4096
            or any(not c.isprintable() and c != "\n" for c in goal)):
        raise ValueError
    return definition(url, sha(goal.encode()))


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
    scope, params = definition(json.loads(raw)["url"], version.removeprefix(VERSION))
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


def run(ident):
    from .pipeline import github_review
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError
    root = sub.workspace()
    _, params = pending(root, ident)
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
    events = db.execute("""SELECT event FROM execution_events WHERE task_id=? AND attempt=1
                           ORDER BY seq LIMIT 8""", (task,)).fetchall()
    expected = ["approval_required", decision, "cancelled" if decision == "rejected" else "external_intent"]
    if [e[0] for e in events[:3]] != expected or (status == "succeeded" and events[-1] != ("succeeded",)):
        raise ValueError


def _verify(root, scope, ids, chain, data, params):
    pin, snapshot, scan, docs, report, validation, manifest = data
    source = dict(json.loads(pin), source=params["url"], sha256=sha(snapshot),
                  files=gh.inventory(snapshot), excluded=[], intent=params["intent"])
    if (inspect(snapshot) != scan or index(snapshot) != docs or render(pack(source), scan, docs) != report
            or validation != pack({"report": sha(report), "valid": True, "publication": False})):
        raise ValueError
    folder = root / "deliveries" / sha(pack([scope, params["intent"]]))
    target = folder / "rapor.md"
    expected = pack({"source": source, "sources": json.loads(docs)["sources"],
                     "license": json.loads(docs)["license"], "forge": json.loads(scan),
                     "artifacts": chain[:-1], "kind": "delivery_manifest", "producer": ids[-1],
                     "inputs": chain[-1]["inputs"], "status": "delivered", "publication": False,
                     "report_path": target.relative_to(root).as_posix(), "report_sha256": sha(report)})
    if (manifest != expected or center.read(folder / "manifest.json", sha(expected)) != expected
            or center.read(target, sha(report)) != report):
        raise ValueError
    return (f"Doğrulandı · Önizleme yok\nCommit  {source['commit']}\nUTC  {source['fetched_utc']}"
            f"\nRapor SHA-256  {sha(report)}\n{folder.relative_to(root).as_posix()}/"
            "\nrapor.md · manifest.json")


def entry(db, root, ident):
    from .board import Entry, LABELS as states
    scope, plan_params = stored(db, ident)
    try:
        return _stages(db, root, ident, scope, plan_params, states)
    except (OSError, ValueError, KeyError, TypeError, IndexError, RecursionError, OverflowError):
        return Entry(ident, "Scout · " + scope[0][len(PREFIX):][:10], "—", "Hata",
                     (("Scout", "Kayıt doğrulanamadı", "Hata"),), scout=True)


def _stages(db, root, ident, scope, plan_params, states):
    from .board import Entry
    rows = db.execute("""SELECT id,kind,status,output_id,updated_at,inputs,params,params_hash,
        requires_approval,max_retries,retries FROM tasks WHERE project=? AND version=?
        ORDER BY rowid LIMIT 8""", scope).fetchall()
    if not 1 <= len(rows) <= 7 or rows[0][0] != ident:
        raise ValueError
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
        if (kind != KINDS[i] or status not in states or approval != gated or attempt != 0
                or retries != (0 if i < 2 else 2) or (i < len(rows)-1 and status != "succeeded")
                or pack(params).decode() != raw or checksum != sha(pack(params))
                or pack(parents).decode() != inputs or edges != [(*scope, d) for d in deps]
                or task != sha(pack([*scope, kind, params, parents, deps, gated, retries]))
                or datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").isoformat(" ") != stamp):
            raise ValueError
        stamps.append(stamp)
        ids.append(task)
        _decision(db, scope, task, status, gated)
        label = "Reddedildi" if status == "cancelled" and gated else states[status]
        if status == "succeeded":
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
            if i == 6:
                receipt = _verify(root, scope, ids, chain, data, fetch_params)
        elif output is not None:
            raise ValueError
        stages.append(("Forge" if i == 2 else "Scout", LABELS[i], label))
    state = stages[-1][2]
    if state == "Tamamlandı" and not receipt:
        state = "Kesildi"
    if state == "Bekliyor" and len(rows) == 1:
        if db.execute("SELECT 1 FROM execution_events WHERE task_id=? LIMIT 1", (ident,)).fetchone():
            raise ValueError
    return Entry(ident, "Scout · " + scope[0][len(PREFIX):][:10], max(stamps), state,
                 tuple(stages), receipt, scout=True)


if __name__ == "__main__":
    try:
        if len(sys.argv) != 3 or sys.argv[1] != "--submission":
            raise ValueError
        state, _ = run(sys.argv[2])
    except (Exception, KeyboardInterrupt):
        raise SystemExit("Scout durdu. Görev kaydını ve izinleri kontrol edin.") from None
    print(state.value)
    raise SystemExit(0 if state.value == "succeeded" else 1)
