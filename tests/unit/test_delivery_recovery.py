from contextlib import closing
import io
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from mas.tasks import board, submission as sub, scout_ui as scout, delivery_recovery as recovery
from mas.tasks.models import TaskStatus as S
from mas.tasks.recovery import exclusive, ExecutorBusy
from unit.test_executor import terminal
from unit.test_github_review import Fake, gh, URL, COMMIT
from tom_plaza import TaskBoard


class DeliveryRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.base = Path(tmp.name)
        (cls.base / "requirements.txt").touch()
        fake = Fake()
        def answer(prompt):
            if " deliver " in prompt:
                raise EOFError
            return "APPROVE " + prompt.split()[-1][:-1]
        with patch.object(sub.doctor, "ROOT", cls.base), patch.object(Path, "cwd", return_value=cls.base), \
                patch.object(sys, "stdout", io.StringIO()), terminal(), patch("builtins.input", side_effect=answer), \
                patch.object(gh.GitHub, "get", fake.get):
            cls.ident = scout.save(URL, "Özel amaç")
            if scout.run(cls.ident)[0] != S.AWAITING_APPROVAL:
                raise RuntimeError("Expected terminal EOF")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "İlk iş"
        shutil.copytree(self.base, self.path)
        self.root = self.path / ".tom-review"
        self.db = self.root / "data/tom_core.db"
        self.out = io.StringIO()
        for p in (patch.object(sub.doctor, "ROOT", self.path), patch.object(Path, "cwd", return_value=self.path),
                  patch.object(sys, "stdout", self.out)):
            p.start()
            self.addCleanup(p.stop)
        self.blocked = []
        for name in ("socket.socket.connect", "socket.getaddrinfo", "mas.tasks.github_source.resolve",
                     "mas.tasks.github_source.fetch", "mas.tasks.pipeline.github_review",
                     "mas.tasks.pipeline._review", "tom_forge.Forge.inspect_files",
                     "mas.tasks.review_source.index", "mas.tasks.review_source.render",
                     "mas.tasks.ollama.suggest"):
            p = patch(name, side_effect=AssertionError(name))
            self.blocked.append(p.start())
            self.addCleanup(p.stop)
        self.plan = recovery.review(self.root, self.ident)

    def tearDown(self):
        for mock in self.blocked:
            mock.assert_not_called()

    def sql(self, statement, args=()):
        with closing(sqlite3.connect(self.db)) as db, db:
            return db.execute(statement, args).fetchall()

    def item(self):
        item, = board.page("Scout")[0]
        return item

    def denied(self):
        with terminal(), patch("builtins.input", side_effect=AssertionError), self.assertRaises(
                (ValueError, OSError, sqlite3.Error, KeyError)):
            recovery.run(self.ident)

    def test_delivery_only(self):
        self.assertTrue(self.item().delivery_ready)
        previous = self.sql("SELECT * FROM tasks WHERE kind!='deliver' ORDER BY id")
        self.assertEqual(len(previous), 6)
        self.assertTrue(all(row[0] == "succeeded" for row in self.sql(
            "SELECT status FROM tasks WHERE kind!='deliver'")))
        decisions = "SELECT task_id,decision FROM operator_decisions ORDER BY rowid"
        initial = self.sql(decisions)
        self.assertEqual([x[1] for x in initial], ["approved", "approved"])
        with terminal():
            self.assertEqual(recovery.run(self.ident), S.SUCCEEDED)
        self.assertEqual(previous, self.sql("SELECT * FROM tasks WHERE kind!='deliver' ORDER BY id"))
        self.assertEqual(self.sql(decisions), initial + [(self.plan.task, "approved")])
        self.assertEqual((self.plan.target / "manifest.json").read_bytes(), self.plan.manifest)
        self.assertEqual((self.plan.target / "rapor.md").read_bytes(), self.plan.report)
        self.assertIn(COMMIT, self.out.getvalue())
        self.assertNotIn("Özel amaç", self.out.getvalue())
        self.assertIn("Manifest SHA-256", self.item().receipt)
        self.assertFalse(self.item().delivery_ready)
        self.denied()

    def test_reject(self):
        with terminal("REJECT"):
            self.assertEqual(recovery.run(self.ident), S.CANCELLED)
        self.assertFalse(self.plan.target.exists())
        self.assertEqual(self.item().state, "Reddedildi")
        self.denied()

    def test_expired_nonce(self):
        prompts = []
        def replay(prompt):
            prompts.append(prompt.split()[-1][:-1])
            return "APPROVE " + prompts[0] if len(prompts) > 1 else ""
        with terminal(), patch("builtins.input", side_effect=replay):
            for _ in range(2):
                self.assertEqual(recovery.run(self.ident), S.AWAITING_APPROVAL)
        self.assertNotEqual(*prompts)
        self.assertTrue(self.item().delivery_ready)
        self.assertEqual(len(self.sql("SELECT * FROM operator_decisions")), 2)

    def test_noninteractive(self):
        with patch.object(sys.stdin, "isatty", return_value=False), self.assertRaises(PermissionError):
            recovery.run(self.ident)

    def test_changed_operator(self):
        with patch.object(sub, "principal", return_value="other"):
            self.denied()

    def test_wrong_id_and_scope(self):
        with self.assertRaises(ValueError):
            recovery.review(self.root, self.ident[:16])
        self.sql("UPDATE tasks SET version='fake' WHERE kind='deliver'")
        self.denied()

    def test_owner_conflict(self):
        with exclusive(Mock(db=self.db)):
            self.assertFalse(self.item().delivery_ready)
            with terminal(), self.assertRaises(ExecutorBusy):
                recovery.run(self.ident)

    def test_early_network_permission(self):
        from mas.tasks.executor import TaskExecutor, Handler
        from mas.tasks.graph import TaskGraph
        from mas.artifacts import ArtifactStore
        with terminal():
            other = scout.save(URL, "başka")
            scope, _ = scout.pending(self.root, other)
            graph = TaskGraph(ArtifactStore(self.root), *scope)
            TaskExecutor(graph, {scout.RESOLVE: Handler(Mock(), "search_results")}).run(only=other)
            self.assertEqual(graph.get(other).status, S.AWAITING_APPROVAL)
            with self.assertRaises(PermissionError):
                recovery.run(other)
        self.assertFalse(next(x for x in board.page()[0] if x.ident == other).delivery_ready)

    def test_non_waiting(self):
        for status in ("pending", "running", "failed", "interrupted", "cancelled", "succeeded"):
            self.sql("UPDATE tasks SET status=? WHERE kind='deliver'", (status,))
            self.denied()

    def test_existing_claim(self):
        self.sql("INSERT INTO execution_claims(task_id,owner,attempt,replayable) VALUES (?,'prior',1,0)",
                 (self.plan.task,))
        self.denied()

    def test_external_intent(self):
        self.sql("INSERT INTO execution_events(task_id,attempt,event) VALUES (?,1,'external_intent')",
                 (self.plan.task,))
        self.denied()

    def test_existing_directory(self):
        self.plan.target.mkdir(parents=True)
        manifest = self.plan.target / "manifest.json"
        manifest.write_bytes(b"broken")
        self.denied()
        self.assertEqual(manifest.read_bytes(), b"broken")
        self.assertFalse(self.item().delivery_ready)

    def test_changed_during_prompt(self):
        def change(prompt):
            self.plan.target.mkdir(parents=True)
            return "APPROVE " + prompt.split()[-1][:-1]
        with terminal(), patch("builtins.input", side_effect=change), self.assertRaises(FileExistsError):
            recovery.run(self.ident)
        self.assertEqual(len(self.sql("SELECT * FROM operator_decisions")), 2)

    def test_broken_blobs(self):
        for kind in ("validation_report", "summary_draft", "search_results", "repo_snapshot",
                     "security_report", "indexed_text"):
            digest, = self.sql("SELECT digest FROM artifacts WHERE kind=?", (kind,))[0]
            blob = self.root / "artifacts" / digest[:2] / digest
            original = blob.read_bytes()
            blob.write_bytes(b"corrupt")
            self.denied()
            blob.write_bytes(original)

    def test_bad_wal(self):
        for suffix in ("-wal", "-journal"):
            path = self.db.with_name(self.db.name + suffix)
            path.write_bytes(b"unsafe")
            self.denied()
            path.unlink()

    def test_link_destination(self):
        outside = self.path / "outside"
        outside.mkdir()
        self.plan.target.parent.mkdir(exist_ok=True)
        if os.name == "nt":
            import _winapi
            try:
                _winapi.CreateJunction(str(outside), str(self.plan.target))
            except PermissionError:
                self.skipTest("Windows junction privilege unavailable")
            self.addCleanup(self.plan.target.rmdir)
        else:
            self.plan.target.symlink_to(outside, target_is_directory=True)
        self.denied()
        self.assertFalse(list(outside.iterdir()))

    def test_windows_arguments_double_launch(self):
        window = sub.Terminal()
        exe = self.path / ".venv/Scripts/python.exe"
        exe.parent.mkdir(parents=True)
        exe.touch()
        with patch.object(sys, "platform", "win32"), patch.object(sys, "executable", str(exe)), \
                patch.object(sub.subprocess, "CREATE_NEW_CONSOLE", 16, create=True), \
                patch.object(sub.subprocess, "Popen") as launch:
            launch.return_value.poll.return_value = None
            window.delivery(self.ident)
            with self.assertRaises(RuntimeError):
                window.delivery(self.ident)
            launch.assert_called_once_with([str(exe), "-E", "-s", "-B", "-X", "utf8", "-m",
                                            "mas.tasks.delivery_recovery", "--delivery", self.ident],
                                           shell=False, creationflags=16, close_fds=True, cwd=self.path)

    def test_button(self):
        panel = TaskBoard.__new__(TaskBoard)
        panel.view = Mock()
        panel.table = Mock()
        panel.table.selection.return_value = (self.ident,)
        panel.entries = {self.ident: self.item()}
        panel.delivery = Mock()
        panel.resume = Mock()
        panel.select()
        panel.delivery.configure.assert_called_once_with(state="normal")
        panel.resume.configure.assert_called_once_with(state="disabled")
