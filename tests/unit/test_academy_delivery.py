"""Offline recovery of an Academy plan stopped at its final terminal prompt."""
from contextlib import closing
from dataclasses import replace
import io
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from mas.tasks import directorate as d, submission as sub, delivery_recovery as recovery
from mas.tasks.models import TaskStatus as S
from mas.tasks.recovery import exclusive, ExecutorBusy
from tom_plaza import DirectorateForm, DIRECTORATE
from unit.test_executor import terminal


class AcademyDelivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        base = cls.base = Path(tmp.name)
        (base / "requirements.txt").touch()
        doc = base / ".tom-review/inbox/Proje/a.md"
        doc.parent.mkdir(parents=True)
        doc.write_text("Lisans: MIT", encoding="utf8")
        fields = ("Plan", d.LOCAL, "Proje", "Özel amaç")

        def close(prompt):
            cls.old = prompt.split()[-1][:-1]
            raise EOFError

        with patch.object(sub.doctor, "ROOT", base), patch.object(Path, "cwd", return_value=base), \
                patch("sys.stdout", io.StringIO()), terminal(), patch("builtins.input", side_effect=close):
            cls.parent = d.save(fields, d.propose(fields)[0])
            if sub.run(cls.parent.child)[0] != S.AWAITING_APPROVAL:
                raise RuntimeError("Expected a pending delivery")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.location = Path(tmp.name) / "copy"
        shutil.copytree(self.base, self.location)
        self.root = self.location / ".tom-review"
        self.db = self.root / "data/tom_core.db"
        self.out = io.StringIO()
        for ctx in (patch.object(sub.doctor, "ROOT", self.location),
                    patch.object(Path, "cwd", return_value=self.location), patch("sys.stdout", self.out)):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.ident = self.parent.ident
        self.plan = recovery.academy_review(self.root, self.ident)
        for target in ("mas.tasks.academy_review.assess", "mas.tasks.academy_review.Evidence.stages",
                       "mas.tasks.academy_review.Evidence._scan", "mas.tasks.academy_review.Evidence._index",
                       "mas.tasks.academy_review.Evidence.render", "mas.tasks.academy_review.Evidence.rebuild",
                       "mas.tasks.pipeline._review", "mas.tasks.executor.TaskExecutor.run",
                       "tom_forge.Forge.inspect_files", "socket.socket.connect", "socket.getaddrinfo"):
            ctx = patch(target, side_effect=AssertionError(target))
            mock = ctx.start()
            self.addCleanup(ctx.stop)
            self.addCleanup(mock.assert_not_called)

    def sql(self, query, args=()):
        with closing(sqlite3.connect(self.db)) as db, db:
            return db.execute(query, args).fetchall()

    def recover(self):
        return recovery.run(self.ident, academy=True)

    def denied(self):
        with terminal(), patch("builtins.input", side_effect=AssertionError), self.assertRaises(
                (ValueError, PermissionError, FileExistsError, ExecutorBusy, RuntimeError)):
            self.recover()
        self.assertFalse(any(row.entry.delivery_ready for row in d.dashboard()[0]))

    def test_delivery_only(self):
        previous = "SELECT * FROM tasks WHERE kind!='deliver' ORDER BY id"
        history = "SELECT * FROM execution_events ORDER BY seq"
        initial, events = self.sql(previous), self.sql(history)
        self.assertEqual(len(initial), 5)
        self.assertTrue(d.status(self.parent).delivery_ready)
        with terminal():
            self.assertEqual(self.recover(), S.SUCCEEDED)
        self.assertEqual(self.sql(previous), initial)
        self.assertEqual(self.sql(history)[:len(events)], events)
        self.assertEqual(self.sql("SELECT task_id,decision FROM operator_decisions"),
                         [(self.plan.task, "approved")])
        self.assertEqual((self.plan.target / "rapor.md").read_bytes(), self.plan.report)
        self.assertEqual((self.plan.target / "manifest.json").read_bytes(), self.plan.manifest)
        self.assertIn("Doğrulandı", d.status(self.parent).receipt)
        self.assertNotIn("Özel amaç", self.out.getvalue())
        self.denied()

    def test_old_nonce_then_fresh_prompt(self):
        prompts = []

        def replay(prompt):
            prompts.append(prompt.split()[-1][:-1])
            return "APPROVE " + self.old

        with terminal(), patch("builtins.input", side_effect=replay):
            self.assertEqual(self.recover(), S.AWAITING_APPROVAL)
        self.assertNotEqual(prompts[0], self.old)
        self.assertFalse(self.sql("SELECT * FROM operator_decisions"))
        with terminal():
            self.assertEqual(self.recover(), S.SUCCEEDED)

    def test_reject_final(self):
        with terminal("REJECT"):
            self.assertEqual(self.recover(), S.CANCELLED)
        self.assertEqual(d.status(self.parent).state, "Reddedildi")
        self.assertFalse(self.plan.target.exists())
        self.denied()

    def test_previous_decision(self):
        self.sql("INSERT INTO operator_decisions(project,version,task_id,attempt,operator_hash,decision) "
                 "VALUES(?,?,?,1,'prior','approved')", (*self.plan.scope, self.plan.task))
        self.denied()

    def test_wrong_operator(self):
        with patch.object(sub, "principal", return_value="other"):
            self.denied()

    def test_wrong_scope(self):
        self.sql("UPDATE department_plans SET version='foreign'")
        self.denied()

    def test_child_or_partial_identifier_not_parent(self):
        for ident in (self.parent.child, self.ident[:12], "a"*64):
            with self.assertRaises(ValueError):
                recovery.academy_review(self.root, ident)

    def blob(self, kind):
        digest, = self.sql("SELECT digest FROM artifacts WHERE kind=?", (kind,))[0]
        return self.root / "artifacts" / digest[:2] / digest

    def test_missing_report(self):
        self.blob("summary_draft").unlink()
        self.denied()

    def test_changed_report(self):
        self.blob("summary_draft").write_bytes(b"changed")
        self.denied()

    def test_changed_validation(self):
        self.blob("validation_report").write_bytes(b"changed")
        self.denied()

    def test_changed_source(self):
        (self.root / "inbox/Proje/a.md").write_bytes(b"changed")
        self.denied()

    def test_forged_links(self):
        self.sql("DELETE FROM artifact_inputs")
        self.denied()

    def test_partial_or_existing_directory(self):
        self.plan.target.mkdir(parents=True)
        self.denied()
        report = self.plan.target / "rapor.md"
        report.write_bytes(b"partial")
        self.denied()
        self.assertEqual(report.read_bytes(), b"partial")

    def test_active_executor(self):
        with exclusive(d.ArtifactStore(self.root)):
            self.denied()

    def test_abandoned_claim(self):
        self.sql("INSERT INTO execution_claims(task_id,owner,attempt,replayable) VALUES(?, 'other', 1, 0)",
                 (self.plan.task,))
        self.denied()

    def test_ambiguous_history(self):
        self.sql("INSERT INTO execution_events(task_id,attempt,event) VALUES(?,1,'external_intent')",
                 (self.plan.task,))
        self.denied()

    def test_changed_during_prompt(self):
        def answer(prompt):
            self.plan.target.mkdir(parents=True)
            return "APPROVE " + prompt.split()[-1][:-1]
        with terminal(), patch("builtins.input", side_effect=answer), self.assertRaises(FileExistsError):
            self.recover()
        self.assertFalse(self.sql("SELECT * FROM operator_decisions"))

    def test_launch_guard(self):
        window = sub.Terminal()
        item = d.dashboard()[0][0]
        with patch.object(sub, "_spawn") as spawn:
            spawn.return_value.poll.return_value = None
            d.resume_academy(item, window)
            with self.assertRaises(RuntimeError):
                d.resume_academy(item, window)
            with self.assertRaises(PermissionError):
                d.resume_academy(replace(item, plan=replace(self.parent, child="0"*64)), window)
            spawn.assert_called_once_with(self.ident, delivery=True, academy=True)

    def test_gui_selection(self):
        panel = DirectorateForm.__new__(DirectorateForm)
        panel.view = Mock(page=DIRECTORATE)
        panel.timer = None
        panel.summary = ""
        panel.monitor = panel.rank = panel.table = Mock()
        panel.table.selection.return_value = (self.ident,)
        panel.buttons = {key: Mock() for key in ("recover", "launch", "priority", "cancel", "retry")}
        panel.lines = {self.ident: d.dashboard()[0][0]}
        panel.choose()
        panel.buttons["recover"].configure.assert_called_with(state="normal")
        panel.buttons["launch"].configure.assert_called_with(state="disabled")
        self.plan.target.mkdir(parents=True)
        panel.lines = {self.ident: d.dashboard()[0][0]}
        panel.choose()
        panel.buttons["recover"].configure.assert_called_with(state="disabled")

    def test_interrupted_after_approval_is_not_replayable(self):
        with terminal(), patch.object(recovery, "_publish_directory", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            self.recover()
        self.assertEqual(self.sql("SELECT decision FROM operator_decisions"), [("approved",)])
        self.assertEqual(self.sql("SELECT status FROM tasks WHERE kind='deliver'"), [("running",)])
        self.denied()

    def test_another_recovery_cannot_prompt_while_waiting(self):
        attempts = []

        def answer(prompt):
            attempts.append(prompt)
            with self.assertRaises(ExecutorBusy):
                self.recover()
            return "REJECT " + prompt.split()[-1][:-1]

        with terminal(), patch("builtins.input", side_effect=answer):
            self.assertEqual(self.recover(), S.CANCELLED)
        self.assertEqual(len(attempts), 1)

    def test_windows_command(self):
        exe = self.location / ".venv/Scripts/python.exe"
        exe.parent.mkdir(parents=True)
        exe.touch()
        with patch.object(sys, "platform", "win32"), patch.object(sys, "executable", str(exe)), \
                patch.object(sub.subprocess, "CREATE_NEW_CONSOLE", 16, create=True), \
                patch.object(sub.subprocess, "Popen") as launch:
            sub.Terminal().delivery(self.ident, academy=True)
            launch.assert_called_once_with([str(exe), "-E", "-s", "-B", "-X", "utf8", "-m",
                                            "mas.tasks.delivery_recovery", "--academy-delivery", self.ident],
                                           shell=False, creationflags=16, close_fds=True, cwd=self.location)

    def test_pending_bundle_blocks_recovery(self):
        (self.plan.target.parent / ".pending-unknown").mkdir(parents=True)
        self.denied()

    def test_invalid_first_stage_history(self):
        self.sql("DELETE FROM execution_events WHERE task_id=?", (self.parent.child,))
        self.denied()

    def test_noninteractive(self):
        with patch("sys.stdin.isatty", return_value=False), self.assertRaises(PermissionError):
            self.recover()
