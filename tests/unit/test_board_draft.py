"""Academy validation must remain visible while its input is still a draft."""
from contextlib import closing
import io
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from mas.tasks import board, directorate, submission as sub
from mas.tasks.models import TaskStatus
from unit.test_executor import terminal


class DraftBoardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.base = Path(tmp.name)
        (cls.base / "requirements.txt").touch()
        doc = cls.base / ".tom-review/inbox/Test/a.md"
        doc.parent.mkdir(parents=True)
        doc.write_text("Lisans: MIT", encoding="utf8")
        fields = ("Plan", directorate.LOCAL, "Test", "Belge kontrolü")

        def observe(*args):
            cls.running = directorate.status(cls.plan)
            raise OSError("stop before validation commits")

        with patch.object(sub.doctor, "ROOT", cls.base), patch.object(Path, "cwd", return_value=cls.base), \
                patch("sys.stdout", io.StringIO()), terminal(), patch.object(sub.Evidence, "rebuild", observe):
            cls.plan = directorate.save(fields, directorate.propose(fields)[0])
            try:
                sub.run(cls.plan.child)
            except RuntimeError as exc:
                if "validate: failed" not in str(exc):
                    raise
            else:
                raise AssertionError("Expected validation failure")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        location = Path(tmp.name) / "copy"
        shutil.copytree(self.base, location)
        self.root = location / ".tom-review"
        self.path = self.root / "data/tom_core.db"
        for ctx in (patch.object(sub.doctor, "ROOT", location), patch.object(Path, "cwd", return_value=location)):
            ctx.start()
            self.addCleanup(ctx.stop)
        with sub.reader(self.root) as db:
            self.scope, _ = sub.stored(db, self.plan.child)
            self.summary, self.digest = db.execute(
                "SELECT producer,digest FROM artifacts WHERE kind='summary_draft' AND status='draft'").fetchone()
            self.validation, = db.execute("SELECT id FROM tasks WHERE kind='validate'").fetchone()

    def check_stage(self, entry, state):
        self.assertEqual(entry.state, state)
        self.assertEqual(entry.stages[-1][1:], ("Doğrulama", state))
        self.assertEqual(len(entry.stages), 5)
        self.assertFalse(entry.receipt or entry.delivery_ready or entry.pending)
        self.assertNotIn("Doğrulandı", entry.detail())

    def test_running_inside_validator(self):
        self.check_stage(self.running, "Çalışıyor")

    def test_failed_validator(self):
        self.check_stage(directorate.status(self.plan), "Hata")
        self.check_stage(board.page(state="Hata")[0][0], "Hata")

    def test_interrupted_validator(self):
        graph = directorate.TaskGraph(directorate.ArtifactStore(self.root), *self.scope)
        graph.transition(self.validation, TaskStatus.PENDING)
        self.check_stage(directorate.status(self.plan), "Bekliyor")
        graph.transition(self.validation, TaskStatus.RUNNING)
        graph.transition(self.validation, TaskStatus.INTERRUPTED)
        self.check_stage(directorate.status(self.plan), "Kesildi")

    def test_draft_not_readable_as_verified(self):
        with sub.reader(self.root) as db, self.assertRaises(ValueError):
            sub.center.artifact(db, self.root, self.summary, "summary_draft", self.scope)

    def test_changed_bytes_stop_at_summary(self):
        (self.root / "artifacts" / self.digest[:2] / self.digest).write_bytes(b"changed")
        self.assert_invalid()

    def test_foreign_producer_stop_at_summary(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE artifacts SET producer='foreign' WHERE producer=?", (self.summary,))
        self.assert_invalid()

    def test_successful_validation_cannot_keep_draft(self):
        graph = directorate.TaskGraph(directorate.ArtifactStore(self.root), *self.scope)
        graph.transition(self.validation, TaskStatus.PENDING)
        graph.transition(self.validation, TaskStatus.RUNNING)
        graph.complete(self.validation, b"{}", kind="validation_report")
        self.assert_invalid()

    def assert_invalid(self):
        entry = directorate.status(self.plan)
        self.assertEqual(entry.state, "Hata")
        self.assertEqual(entry.stages[-1][1], "Çıktı doğrulanamadı")
        self.assertFalse(entry.receipt)
