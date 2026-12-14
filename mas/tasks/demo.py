"""Offline demo. Run in an operator-owned directory using python -m mas.tasks.demo."""
from pathlib import Path

from mas.artifacts import ArtifactStore, ArtifactStatus as A
from mas.artifacts.store import _check_path
from .approval import ApprovalGate, principal
from .executor import Handler, Result, TaskExecutor
from .graph import TaskGraph
from .models import Task

SOURCE = b"tom plaza offline"


def demo(root):
    root = Path(root).absolute()
    store = ArtifactStore(root, max_read_bytes=4096, max_artifact_bytes=4096)
    graph = TaskGraph(store, "offline", "1")
    source = graph.import_input(SOURCE, kind="indexed_text")
    store.decide(source.id, A.VERIFIED)
    work = graph.add_task(Task("uppercase", (source.id,)))

    def validate(inputs, params):
        valid = inputs == (SOURCE.upper(),)
        return Result(b"valid" if valid else b"invalid", A.VERIFIED if valid else A.REJECTED)

    destination = root / "delivery.txt"

    def deliver(inputs, params):
        if inputs != (SOURCE.upper(),):
            raise ValueError("Unexpected payload")
        with _check_path(destination).open("xb") as out:
            out.write(inputs[0])
        return Result(b"delivery.txt")

    gate = ApprovalGate({(*graph.scope, "deliver"): {principal()}})
    executor = TaskExecutor(graph, {
        "uppercase": Handler(lambda inputs, _: Result(inputs[0].upper()), "summary_draft", True),
        "validate": Handler(validate, "validation_report", True),
        "deliver": Handler(deliver, "delivery_manifest"),
    }, gate)
    executor.run()
    draft = graph.get(work.id).output_id
    graph.add_task(Task("validate", (draft,)), [work.id])
    executor.run()
    delivery = graph.add_task(Task("deliver", (draft,)), [work.id])
    print("Destination", ascii(str(destination)))
    executor.run()
    return graph.get(delivery.id).status


if __name__ == "__main__":
    import tempfile
    print(demo(tempfile.mkdtemp(prefix="plaza-offline-")).value)
