import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from mas.artifacts import ArtifactStore, IntegrityError
from mas.tasks import (Task, TaskGraph, TaskStatus as S, CycleError,
                       UnknownDependencyError, InvalidTransition)


class GraphTests(unittest.TestCase):
    def test_persisted_parameter_integrity(self):
        task = self.graph.add_task(Task("job", params={"limit": 1}))
        with closing(sqlite3.connect(self.store.db)) as db, db:
            db.execute("UPDATE tasks SET params='{}' WHERE id=?", (task.id,))
        with self.assertRaises(IntegrityError):
            self.graph.transition(task.id, S.RUNNING)

    def test_missing_edge_cannot_unblock_task(self):
        root = self.graph.add_task(Task("root"))
        child = self.graph.add_task(Task("child"), [root.id])
        with closing(sqlite3.connect(self.store.db)) as db, db:
            db.execute("DELETE FROM task_edges WHERE task_id=?", (child.id,))
        with self.assertRaises(IntegrityError):
            self.graph.ready_tasks()

    def test_streamed_input_policy(self):
        from mas.artifacts import SizeLimitError
        self.store.max_read_bytes = 2
        source = self.graph.import_input(b"abcd", kind="indexed_text")
        validator = self.graph.add_task(Task("validate", (source.id,)))
        consumer = self.graph.add_task(Task("consume", (source.id,)))
        with self.assertRaises(SizeLimitError):
            self.graph.read_input(validator.id, 0)
        with self.assertRaises(PermissionError):
            self.graph.open_input(consumer.id, 0)
        with self.assertRaises(KeyError):
            self.other.open_input(validator.id, 0)
        with self.graph.open_input(validator.id, 0) as stream:
            self.assertEqual(stream.read(2), b"ab")
        self.store.decide(source.id, "verified")
        with self.graph.open_input(consumer.id, 0) as stream:
            self.assertEqual(stream.read(2), b"ab")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = ArtifactStore(tmp.name)
        self.graph = TaskGraph(self.store, "alpha", "1")
        self.other = TaskGraph(self.store, "beta", "1")

    def finish(self, task):
        self.graph.transition(task.id, S.RUNNING)
        return self.graph.complete(task.id, "result", kind="summary_draft")

    def test_reopen_and_canonical_params(self):
        data = {"z": [1, {"ü": True}], "a": None}
        task = self.graph.add_task(Task("search", params=data))
        data.clear()
        graph = TaskGraph(ArtifactStore(self.store.db.parent.parent), "alpha", "1")
        self.assertEqual(graph.get(task.id).params, {"a": None, "z": [1, {"ü": True}]})
        again = graph.add_task(Task("search", params={"a": None, "z": [1, {"ü": True}]}))
        self.assertEqual(again.id, task.id)
        self.assertEqual(len(graph.ready_tasks()), 1)
        for bad in ({"x": float("nan")}, {1: "a"}):
            with self.assertRaises(ValueError):
                graph.add_task(Task("bad", params=bad))

    def test_scope_and_dependency_identity(self):
        a = self.graph.add_task(Task("a"))
        b = self.graph.add_task(Task("b"))
        x = Task("x")
        ids = {self.graph.add_task(x, deps).id for deps in ([], [a.id], [b.id], [a.id, b.id])}
        self.assertEqual(len(ids), 4)
        self.assertIn(self.graph.add_task(x, [b.id, a.id]).id, ids)
        for graph in (self.other, TaskGraph(self.store, "alpha", "2")):
            self.assertNotIn(graph.add_task(x).id, ids)
            with self.assertRaises(KeyError):
                graph.get(a.id)
            with self.assertRaises(UnknownDependencyError):
                graph.add_task(x, [a.id])

    def test_artifact_isolation(self):
        item = self.graph.import_input("text", kind="indexed_text")
        self.store.decide(item.id, "verified")
        with self.assertRaises(KeyError):
            self.other.add_task(Task("validate", (item.id,)))
        with self.assertRaises(KeyError):
            self.other.read_input(self.graph.add_task(Task("x", (item.id,))).id, 0)

    def test_cycle_path_and_unknown_dependency(self):
        with self.assertRaises(CycleError) as error:
            self.graph.add_batch({"a": (Task("a"), ["b"]), "b": (Task("b"), ["a"])})
        self.assertEqual(error.exception.path[0], error.exception.path[-1])
        self.assertEqual(set(error.exception.path), {"a", "b"})
        with self.assertRaises(UnknownDependencyError):
            self.graph.add_task(Task("z"), ["absent"])
        self.assertEqual(self.graph.topological_order(), [])

    def test_batch_rollback(self):
        with self.assertRaises(KeyError):
            self.graph.add_batch({"a": (Task("a"), []), "b": (Task("b", ("bad",)), ["a"])})
        self.assertEqual(self.graph.topological_order(), [])

    def test_topology_and_failure_propagation(self):
        nodes = self.graph.add_batch({
            "z": (Task("z"), ["y"]), "y": (Task("y"), ["b", "a"]),
            "b": (Task("b"), []), "a": (Task("a"), [])})
        a, b, y, z = [nodes[k] for k in "abyz"]
        roots = sorted([a.id, b.id])
        self.assertEqual(self.graph.topological_order(), roots + [y.id, z.id])
        self.assertEqual([r.id for r in self.graph.ready_tasks()], roots)
        self.finish(a)
        self.graph.transition(b.id, S.RUNNING)
        self.graph.transition(b.id, S.FAILED)
        self.assertEqual(self.graph.ready_tasks(), [])
        for node in (y, z):
            self.assertEqual(self.graph.get(node.id).status, S.BLOCKED)
            with self.assertRaises(InvalidTransition):
                self.graph.transition(node.id, S.RUNNING)
        self.graph.transition(b.id, S.PENDING)
        self.finish(b)
        self.assertEqual([r.id for r in self.graph.ready_tasks()], [y.id])

    def test_draft_verified_and_lineage(self):
        source = self.graph.import_input("text", kind="indexed_text")
        task = self.graph.add_task(Task("summarize", (source.id,)))
        self.assertEqual(task.status, S.BLOCKED)
        with self.assertRaises(PermissionError):
            self.graph.read_input(task.id, 0)
        self.store.decide(source.id, "verified")
        self.assertEqual(self.graph.read_input(task.id, 0), b"text")
        draft = self.finish(task)
        self.assertEqual(draft.inputs, (source.id,))
        validator = self.graph.add_task(Task("validate", (draft.id,)), [task.id])
        self.assertEqual(validator.status, S.PENDING)
        self.assertEqual(self.graph.read_input(validator.id, 0), b"result")
        self.store.decide(draft.id, "rejected")
        self.assertEqual(self.graph.get(validator.id).status, S.BLOCKED)
        with self.assertRaises(PermissionError):
            self.graph.read_input(validator.id, 0)

    def test_approval_and_interruption(self):
        task = self.graph.add_task(Task("scout.fetch"))
        with self.assertRaises(InvalidTransition):
            self.graph.transition(task.id, S.RUNNING, approved=True)
        self.graph.transition(task.id, S.AWAITING_APPROVAL)
        with self.assertRaises(InvalidTransition):
            self.graph.transition(task.id, S.RUNNING)
        self.graph.transition(task.id, S.RUNNING, approved=True)
        self.graph.transition(task.id, S.INTERRUPTED)
        self.assertEqual(self.graph.ready_tasks(), [])
        with self.assertRaises(InvalidTransition):
            self.graph.transition(task.id, S.PENDING)

    def test_retry_and_terminal_states(self):
        task = self.graph.add_task(Task("job", max_retries=1))
        for i in range(2):
            self.graph.transition(task.id, S.RUNNING)
            failed = self.graph.transition(task.id, S.FAILED)
            self.assertEqual(failed.retries, i)
            if not i:
                self.graph.transition(task.id, S.PENDING)
        with self.assertRaises(InvalidTransition):
            self.graph.transition(task.id, S.PENDING)
        c = self.graph.add_task(Task("cancel"))
        self.graph.transition(c.id, S.CANCELLED)
        with self.assertRaises(InvalidTransition):
            self.graph.transition(c.id, S.RUNNING)

    def test_racing_starts(self):
        task = self.graph.add_task(Task("x"))

        def start(_):
            try:
                self.graph.transition(task.id, S.RUNNING)
                return True
            except InvalidTransition:
                return False

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(start, range(4))), 1)

    def test_reuse_and_corruption(self):
        task = self.graph.add_task(Task("job"))
        item = self.finish(task)
        reused = self.graph.add_task(Task("job"))
        self.assertTrue(reused.reused)
        self.assertEqual(reused.output_id, item.id)
        self.assertFalse(self.graph.ready_tasks())
        with self.assertRaises(InvalidTransition):
            self.finish(task)
        item.path.unlink()
        with self.assertRaises(IntegrityError):
            self.graph.add_task(Task("job"))

    def test_atomic_output_and_success(self):
        task = self.graph.add_task(Task("job"))
        self.graph.transition(task.id, S.RUNNING)
        with closing(sqlite3.connect(self.store.db)) as db:
            db.execute("""CREATE TRIGGER fail_update BEFORE UPDATE ON tasks
                          BEGIN SELECT RAISE(ABORT,'failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.graph.complete(task.id, "a", kind="summary_draft")
        self.assertEqual(self.graph.get(task.id).status, S.RUNNING)
        self.assertFalse(self.store.versions("summary_draft", task.id))
        self.assertEqual(len(self.store.recover()["quarantined"]), 1)
