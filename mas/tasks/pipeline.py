"""Operator-approved offline review of a bounded, local source export."""
import argparse
import json
import os
import tempfile
from pathlib import Path
from uuid import uuid4

from mas.artifacts import ArtifactStore, ArtifactStatus as A, IntegrityError
from mas.artifacts.store import _check_path
from . import public_academy
from .approval import ApprovalGate, display_notice, principal
from .executor import Handler, Result, TaskExecutor
from .graph import TaskGraph
from .models import Task, TaskStatus as S
from .review_source import capture, index, inspect, local, pack, render, sha


def _publish_directory(target, report, manifest):
    """Publish a complete directory once. Never replace an existing report."""
    _check_path(target.parent).mkdir(exist_ok=True)
    if _check_path(target).exists():
        raise FileExistsError("Delivery exists. Reconcile manually.")
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".pending-") as temp:
        stage = Path(temp) / "bundle"
        stage.mkdir()
        for name, data in (("rapor.md", report), ("manifest.json", manifest)):
            with (stage / name).open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        stage.rename(_check_path(target))


def _verify_files(target, report, manifest):
    for name, expected in (("rapor.md", report), ("manifest.json", manifest)):
        path = _check_path(target / name)
        if not path.is_file() or path.stat().st_nlink != 1:
            raise IntegrityError("Missing or linked delivery")
        with path.open("rb") as stream:
            if stream.read(len(expected) + 1) != expected:
                raise IntegrityError("Delivery changed")


def review(source, workspace, *, gate=None, ollama_model=None):
    source, workspace = local(source), local(workspace)
    if source == workspace or source in workspace.parents or workspace in source.parents:
        raise ValueError("Keep source and private workspace separate")
    snapshot = capture(source)
    digest = sha(snapshot)
    identity = pack({"source": "local-snapshot/" + digest[:16], "sha256": digest})
    store = ArtifactStore(workspace, max_artifact_bytes=4_000_000, max_read_bytes=6_000_000)
    graph = TaskGraph(store, "review-" + digest, "review-v1")
    return _review(graph, workspace, gate, snapshot, identity, digest, ollama_model=ollama_model)


def _network(graph, spec, kind, function, gate, parents=(), *, wait=None):
    task = graph.get(wait.task) if wait else graph.add_task(spec, parents)

    def gated(data, params):
        if public_academy.coordinated(graph.scope):
            from .scout_ui import check_running
            inputs = [graph.store.get(key) for key in spec.inputs]
            check_running(graph.store.db.parent.parent, graph.scope,
                          parents[0] if parents else task.id, task.id, inputs)
        return function(data, params)

    handler = Handler(gated, kind, pure=False)
    executor = TaskExecutor(graph, {spec.kind: handler}, gate)
    if wait:
        from .scout_ui import network_review

        def recheck():
            if (task.params != spec.params or tuple(spec.inputs) != task.inputs
                    or network_review(graph.store.db.parent.parent, task.id) != wait):
                raise PermissionError

        executor.resume_approval(task.id, spec.kind, recheck,
                                 lambda: display_notice("Yalnız bekleyen ağ izni için yeni karar isteniyor."))
    else:
        executor.run(only=task.id)
    state = graph.get(task.id)
    if state.status != S.SUCCEEDED:
        return state.status, None
    item = graph.store.get(state.output_id)
    if item.kind != kind or item.inputs != spec.inputs or item.producer_task_id != task.id:
        raise IntegrityError("Network lineage mismatch")
    if item.status == A.DRAFT:
        item = graph.store.decide(item.id, A.VERIFIED)
    return state.status, item


def github_review(url, workspace, *, gate=None, ollama_model=None, academy=None, registered=None,
                  network_wait=None):
    from .github_source import fetch, intent, inventory, repository, resolve
    repository(url)
    workspace = local(workspace)
    if network_wait is not None and registered is None:
        raise PermissionError
    if registered is not None:
        from .scout_ui import pending, network_review
        from .submission import workspace as trusted_root
        if (workspace != trusted_root() or academy is not None or ollama_model is not None
                or gate is not None):
            raise PermissionError
        if network_wait is None:
            scope, params = pending(workspace, registered)
        else:
            if (registered != network_wait.ident
                    or network_review(workspace, network_wait.task) != network_wait):
                raise PermissionError
            scope, params = network_wait.scope, network_wait.params
        if params["url"] != url:
            raise ValueError
        gate = ApprovalGate({(*scope, kind): {principal()}
                             for kind in ("scout.resolve", "scout.fetch", "deliver")}, retry_input=True)
    else:
        scope = academy.scope if academy else ("github-" + sha(url.encode()), "github-v1")
        params = intent("scout.resolve", url, "DEFAULT_REF_ONLY", uuid4().hex)
    store = ArtifactStore(workspace, max_artifact_bytes=4_000_000, max_read_bytes=6_000_000,
                          existing_only=network_wait is not None)
    graph = TaskGraph(store, *scope)
    spec = Task("scout.resolve", params=params, requires_approval=True, max_retries=0)
    resolved_here = False

    def metadata(_, actual):
        nonlocal resolved_here
        if actual != spec.params:
            raise ValueError
        resolved_here = True
        return Result(pack(resolve(url)))

    fetch_wait = network_wait if network_wait and network_wait.kind == "scout.fetch" else None
    if fetch_wait:
        # Never resolve HEAD again after the operator has approved metadata.
        search = store.get(graph.get(registered).output_id)
        if (search.status != A.VERIFIED or search.producer_task_id != registered
                or store.read(search.id) != fetch_wait.pin):
            raise PermissionError
    else:
        if registered is not None and not network_wait and graph.get(registered).status != S.PENDING:
            raise PermissionError
        status, search = _network(graph, spec, "search_results", metadata, gate, wait=network_wait)
        if search is None:
            return status, None
        if registered is not None and (not resolved_here or search.producer_task_id != registered):
            raise PermissionError
    pin = json.loads(store.read(search.id))
    params = intent("scout.fetch", url, pin["commit"], "pinned")
    # Recheck HEAD each invocation. Reuse the original provenance for the
    # same pin, including a refused or interrupted fetch, never a different SHA.
    with store._connection() as db:
        previous = db.execute("""SELECT id FROM tasks WHERE project=? AND version=?
            AND kind='scout.fetch' AND params_hash=? ORDER BY rowid LIMIT 1""",
                              (*graph.scope, sha(pack(params)))).fetchone()
    if fetch_wait:
        if not previous or previous[0] != fetch_wait.task:
            raise PermissionError
    elif previous and registered is not None:
        raise PermissionError
    elif previous:
        original = graph.get(previous[0])
        search = store.get(original.inputs[0])
        old = json.loads(store.read(search.id))
        if (old["url"], old["commit"]) != (url, pin["commit"]):
            raise IntegrityError("Original pin mismatch")
        pin = old
    spec = Task("scout.fetch", (search.id,), params, requires_approval=True, max_retries=0)
    status, snap = _network(graph, spec, "repo_snapshot",
                            lambda data, _: Result(fetch(json.loads(data[0]))), gate,
                            (search.producer_task_id,), wait=fetch_wait)
    if snap is None:
        return status, None
    snapshot = store.read(snap.id)
    identity = pack(dict(pin, source=url, sha256=sha(snapshot), files=inventory(snapshot),
                         excluded=[], intent=params["intent"]))
    target_key = params["intent"] if registered is None else sha(pack([scope, params["intent"]]))
    return _review(graph, workspace, gate, snapshot, identity, target_key, (search, snap),
                   ollama_model=ollama_model, academy=academy)


def _review(graph, workspace, gate, snapshot, identity, digest, remote=None, *, ollama_model=None,
            academy=None):
    store = graph.store
    if academy:
        digest = sha(pack([graph.scope, digest, academy.digest]))
    target = workspace / "deliveries" / digest
    records = []
    cross = public_academy.coordinated(graph.scope)
    captured = []
    if cross:
        if not remote or academy is not None or ollama_model is not None:
            raise PermissionError
        captured.extend(remote)

    def guard(task_id):
        if cross:
            from .scout_ui import check_running
            check_running(workspace, graph.scope, remote[0].producer_task_id, task_id, captured)

    def stage(name, kind, parents, function, expected, *, draft=False, params=None):
        spec = Task(name, tuple(a.id for a in parents), params or {})
        task = graph.add_task(spec, [a.producer_task_id for a in parents])

        def checked(data, actual):
            guard(task.id)
            return function(data, actual)

        handler = Handler(checked, kind, pure=True)
        TaskExecutor(graph, {name: handler}).run(only=task.id)
        done = graph.get(task.id)
        if done.status != S.SUCCEEDED:
            raise RuntimeError(f"{name}: {done.status.value}")
        item = store.get(done.output_id)
        if callable(expected):
            expected = expected()
        if (item.kind != kind or item.inputs != spec.inputs or item.producer_task_id != task.id
                or item.content_hash != sha(expected) or item.status == A.REJECTED):
            raise IntegrityError("Unexpected stage output")
        if not draft and item.status == A.DRAFT:
            item = store.decide(item.id, A.VERIFIED)
        records.append(item.id)
        if cross:
            captured.append(item)
        return item

    if remote:
        search, snap = remote
        records.extend((search.id, snap.id))
    elif not academy:
        search = stage("local.search", "search_results", (),
                       lambda *_: Result(identity), identity)
        snap = stage("local.snapshot", "repo_snapshot", (search,),
                     lambda data, _: Result(snapshot if json.loads(data[0])["sha256"] == digest else b""),
                     snapshot)
    if academy:
        catalog, scan, docs = academy.stages(stage, snap if remote else None, snapshot)
        security, documents = store.read(scan.id), store.read(docs.id)
        sources = (catalog, scan, docs)
        render_core = academy.render

        def rebuild():
            return academy.rebuild(identity, snapshot)
    else:
        security = inspect(snapshot)
        scan = stage("forge.scan", "security_report", (snap,),
                     lambda data, _: Result(inspect(data[0])), security)
        if cross:
            if public_academy.blocked(snapshot, security):
                display_notice("Forge riskli kalıp buldu. Academy aktarımı ve teslim engellendi.")
                return S.BLOCKED, None
            # Extract only after the graph admits both verified inputs.
            docs = stage(public_academy.KIND, "indexed_text", (snap, scan),
                         lambda data, _: Result(public_academy.extract(*data)),
                         lambda: public_academy.extract(snapshot, security))
            documents = store.read(docs.id)
            render_core = public_academy.report
        else:
            documents = index(snapshot)
            docs = stage("docs.index", "indexed_text", (snap, scan),
                         lambda data, _: Result(index(data[0])), documents)
            render_core = render
        sources = (search, scan, docs)

        def rebuild():
            checked = inspect(snapshot)
            evidence = public_academy.extract(snapshot, checked) if cross else index(snapshot)
            return render_core(identity, checked, evidence)

    report = render_core(identity, security, documents)
    summary = stage("review.summary", "summary_draft", sources,
                    lambda data, _: Result(render_core(identity, data[1], data[2])), report, draft=True)

    def validate(data, _):
        # Match the entire report against the captured source, not a model flag.
        valid = (len(data) == 1 and data[0] == rebuild()
                 and len(data[0]) <= 64_000)
        return Result(pack({"report": sha(data[0]), "valid": valid, "publication": False}),
                      A.VERIFIED if valid else A.REJECTED)

    validation = stage("validate", "validation_report", (summary,), validate,
                       pack({"report": sha(report), "valid": True, "publication": False}))
    if store.get(summary.id).status != A.VERIFIED:
        raise IntegrityError("Report not verified")
    delivery_inputs = [summary, validation]
    provenance = {}
    if cross:
        provenance["academy"] = json.loads(documents)["academy"]
    if academy:
        provenance["academy"] = json.loads(documents)
        provenance["forge"] = json.loads(security)
    if ollama_model is not None:
        from .ollama import VERSION, allowed, appendix, suggest
        model = allowed(ollama_model)
        parents = (scan, docs, validation)
        params = {"model": model, "template": VERSION, "core_sha256": sha(report)}
        spec = Task("ollama.suggest", tuple(p.id for p in parents), params,
                    requires_approval=True, max_retries=0)

        def infer(data, _):
            if data != (security, documents, store.read(validation.id)):
                raise IntegrityError("Evidence changed")
            receipt = suggest(model, json.loads(data[0]), json.loads(data[1]))
            return Result(pack(receipt))

        state, receipt = _network(graph, spec, "indexed_text", infer, gate,
                                  [p.producer_task_id for p in parents])
        if receipt is None:
            return state, None
        records.append(receipt.id)
        proof = json.loads(store.read(receipt.id))
        if proof["template"] != VERSION or proof["model"] != model:
            raise IntegrityError("Unexpected inference receipt")
        provenance["inference"] = dict(proof, core_sha256=sha(report))
        extra = appendix(proof, json.loads(security), json.loads(documents))
        if extra:
            display_notice(extra.decode("utf-8"))
            core = store.read(summary.id)
            if core != rebuild():
                raise IntegrityError("Verified core changed")
            report = core + extra
            annotated = stage("review.annotated", "summary_draft", (summary, validation, receipt),
                              lambda data, _: Result(data[0] + extra), report, draft=True)

            def validate_annotation(data, _):
                appendix_bytes = appendix(json.loads(store.read(receipt.id)),
                                          json.loads(security), json.loads(documents))
                valid = (data == (store.read(summary.id) + appendix_bytes,)
                         and len(data[0]) <= 64000)
                return Result(pack({"core": sha(core), "report": sha(data[0]),
                                    "valid": valid, "publication": False}),
                              A.VERIFIED if valid else A.REJECTED)

            check = stage("validate", "validation_report", (annotated,), validate_annotation,
                          pack({"core": sha(core), "report": sha(report),
                                "valid": True, "publication": False}))
            delivery_inputs = [annotated, check, receipt]
        else:
            display_notice("Ollama önerisi yok. Kaynaklı şablon korunuyor.")
            delivery_inputs.append(receipt)
        target = workspace / "deliveries" / sha(pack([digest, params, receipt.content_hash]))

    delivery = graph.add_task(Task("deliver", tuple(i.id for i in delivery_inputs)),
                              [i.producer_task_id for i in delivery_inputs])
    chain = []
    for record in records:
        item = store.get(record)
        if item.status != A.VERIFIED:
            raise IntegrityError("Unverified lineage")
        chain.append({"id": item.id, "kind": item.kind.value, "sha256": item.content_hash,
                      "producer": item.producer_task_id, "inputs": item.inputs,
                      "status": item.status.value})
    warnings = ({"license": json.loads(documents)["license"], "forge": json.loads(security)}
                if remote else {})
    manifest = pack({"source": json.loads(identity), "sources": json.loads(documents)["sources"],
                     **warnings, **provenance,
                     "artifacts": chain, "kind": "delivery_manifest", "producer": delivery.id,
                     "inputs": delivery.inputs, "status": "delivered", "publication": False,
                     "report_path": (target / "rapor.md").relative_to(workspace).as_posix(),
                     "report_sha256": sha(report)})

    if cross and len(manifest) > 65536:
        raise IntegrityError("Public manifest limit")

    def deliver(data, _):
        guard(delivery.id)
        if data != (report, *(store.read(i.id) for i in delivery_inputs[1:])):
            raise IntegrityError("Delivery input mismatch")
        _publish_directory(target, data[0], manifest)
        _verify_files(target, report, manifest)
        return Result(manifest)

    if remote or academy or ollama_model is not None:
        print("Yerel teslimat:", target.relative_to(workspace))
        print("Kaynak:", json.loads(identity)["source"], json.loads(identity).get("commit", ""))
        print("Rapor SHA-256:", sha(report))
    TaskExecutor(graph, {"deliver": Handler(deliver, "delivery_manifest")}, gate).run(only=delivery.id)
    state = graph.get(delivery.id)
    if state.status == S.SUCCEEDED:
        _verify_files(target, report, manifest)
        receipt = store.get(state.output_id)
        if receipt.content_hash != sha(manifest):
            raise IntegrityError("Receipt mismatch")
        if receipt.status == A.DRAFT:
            store.decide(receipt.id, A.VERIFIED)
    return state.status, target


def main():
    parser = argparse.ArgumentParser(description="Yerel veya herkese açık GitHub projesi")
    parser.add_argument("source")
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--ollama", metavar="MODEL", help="İsteğe bağlı yerel öncelik önerisi")
    args = parser.parse_args()
    optional = ()
    if args.ollama is not None:
        from .ollama import allowed
        allowed(args.ollama)
        optional = ("ollama.suggest",)
    if "://" in args.source:
        scope = ("github-" + sha(args.source.encode()), "github-v1")
        gate = ApprovalGate({(*scope, kind): {principal()}
                             for kind in ("scout.resolve", "scout.fetch", "deliver", *optional)})
        status, target = github_review(args.source, args.workspace, gate=gate, ollama_model=args.ollama)
    else:
        digest = sha(capture(args.source))
        if not optional:
            print("Yerel rapor ve kayıt hedefi:", ascii(str(local(args.workspace) / "deliveries" / digest)))
        gate = ApprovalGate({("review-" + digest, "review-v1", kind): {principal()}
                             for kind in ("deliver", *optional)})
        status, target = review(args.source, args.workspace, gate=gate, ollama_model=args.ollama)
    print(status.value)
    if status == S.SUCCEEDED:
        print(target / "rapor.md", target / "manifest.json", sep="\n")
    else:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
