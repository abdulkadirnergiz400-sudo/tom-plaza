"""Operator-approved offline review of a bounded, local source export."""
import argparse
import json
import os
import tempfile
from pathlib import Path

from mas.artifacts import ArtifactStore, ArtifactStatus as A, IntegrityError
from mas.artifacts.store import _check_path
from .approval import ApprovalGate, principal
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


def review(source, workspace, *, gate=None):
    source, workspace = local(source), local(workspace)
    if source == workspace or source in workspace.parents or workspace in source.parents:
        raise ValueError("Keep source and private workspace separate")
    snapshot = capture(source)
    digest = sha(snapshot)
    identity = pack({"source": "local-snapshot/" + digest[:16], "sha256": digest})
    store = ArtifactStore(workspace, max_artifact_bytes=4_000_000, max_read_bytes=6_000_000)
    graph = TaskGraph(store, "review-" + digest, "review-v1")
    target = workspace / "deliveries" / digest
    records = []

    def stage(name, kind, parents, function, expected, *, draft=False):
        spec = Task(name, tuple(a.id for a in parents))
        task = graph.add_task(spec, [a.producer_task_id for a in parents])
        handler = Handler(function, kind, pure=True)
        TaskExecutor(graph, {name: handler}).run()
        done = graph.get(task.id)
        if done.status != S.SUCCEEDED:
            raise RuntimeError(f"{name}: {done.status.value}")
        item = store.get(done.output_id)
        if (item.kind != kind or item.inputs != spec.inputs or item.producer_task_id != task.id
                or item.content_hash != sha(expected) or item.status == A.REJECTED):
            raise IntegrityError("Unexpected stage output")
        if not draft and item.status == A.DRAFT:
            item = store.decide(item.id, A.VERIFIED)
        records.append(item.id)
        return item

    search = stage("local.search", "search_results", (),
                   lambda *_: Result(identity), identity)
    snap = stage("local.snapshot", "repo_snapshot", (search,),
                 lambda data, _: Result(snapshot if json.loads(data[0])["sha256"] == digest else b""),
                 snapshot)
    security = inspect(snapshot)
    scan = stage("forge.scan", "security_report", (snap,),
                 lambda data, _: Result(inspect(data[0])), security)
    documents = index(snapshot)
    docs = stage("docs.index", "indexed_text", (snap, scan),
                 lambda data, _: Result(index(data[0])), documents)
    report = render(identity, security, documents)
    summary = stage("review.summary", "summary_draft", (search, scan, docs),
                    lambda data, _: Result(render(*data)), report, draft=True)

    def validate(data, _):
        # Match the entire report against the captured source, not a model flag.
        valid = (len(data) == 1 and data[0] == render(identity, inspect(snapshot), index(snapshot))
                 and len(data[0]) <= 64_000)
        return Result(pack({"report": sha(data[0]), "valid": valid, "publication": False}),
                      A.VERIFIED if valid else A.REJECTED)

    validation = stage("validate", "validation_report", (summary,), validate,
                       pack({"report": sha(report), "valid": True, "publication": False}))
    if store.get(summary.id).status != A.VERIFIED:
        raise IntegrityError("Report not verified")
    delivery = graph.add_task(Task("deliver", (summary.id, validation.id)),
                              [summary.producer_task_id, validation.producer_task_id])
    chain = []
    for record in records:
        item = store.get(record)
        if item.status != A.VERIFIED:
            raise IntegrityError("Unverified lineage")
        chain.append({"id": item.id, "kind": item.kind.value, "sha256": item.content_hash,
                      "producer": item.producer_task_id, "inputs": item.inputs,
                      "status": item.status.value})
    manifest = pack({"source": json.loads(identity), "sources": json.loads(documents)["sources"],
                     "artifacts": chain, "kind": "delivery_manifest", "producer": delivery.id,
                     "inputs": delivery.inputs, "status": "delivered", "publication": False,
                     "report_path": (target / "rapor.md").relative_to(workspace).as_posix(),
                     "report_sha256": sha(report)})

    def deliver(data, _):
        if data != (report, store.read(validation.id)):
            raise IntegrityError("Delivery input mismatch")
        _publish_directory(target, data[0], manifest)
        _verify_files(target, report, manifest)
        return Result(manifest)

    TaskExecutor(graph, {"deliver": Handler(deliver, "delivery_manifest")}, gate).run()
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
    parser = argparse.ArgumentParser(description="Yerel proje incelemesi")
    parser.add_argument("source", type=Path)
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    digest = sha(capture(args.source))
    print("Yerel rapor ve kayıt hedefi:", ascii(str(local(args.workspace) / "deliveries" / digest)))
    gate = ApprovalGate({("review-" + digest, "review-v1", "deliver"): {principal()}})
    status, target = review(args.source, args.workspace, gate=gate)
    print(status.value)
    if status == S.SUCCEEDED:
        print(target / "rapor.md", target / "manifest.json", sep="\n")
    else:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
