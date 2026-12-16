from contextlib import closing
import io
import json
from pathlib import Path
import queue
import sqlite3
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from mas.tasks import submission as sub, academy_review
from mas.tasks.models import TaskStatus
from unit.test_executor import terminal
from tom_plaza import AcademyForm, submission_worker


class SubmissionTests(unittest.TestCase):
    project = "İlk Proje"
    goal = "Gizli amaç & calc.exe https://example.invalid"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "Özel alan"
        self.root = self.base / ".tom-review"
        self.doc = self.root / "inbox" / self.project / "not.md"
        self.doc.parent.mkdir(parents=True)
        self.doc.write_text("Yetenek: Metin arama\nÖzel belge", encoding="utf8")
        (self.base / "requirements.txt").touch()
        self.db = self.root / "data/tom_core.db"
        self.out = io.StringIO()
        for p in (patch.object(sub.doctor, "ROOT", self.base), patch.object(Path, "cwd", return_value=self.base),
                  patch.object(sys, "stdout", self.out), patch("socket.socket.connect", side_effect=AssertionError)):
            p.start()
            self.addCleanup(p.stop)

    def save(self):
        return sub.save(self.project, self.goal)

    def query(self, sql):
        with closing(sqlite3.connect(self.db)) as db, db:
            return db.execute(sql).fetchall()

    def test_save_only_once(self):
        task = self.save()
        self.assertEqual(task, self.save())
        self.assertEqual(self.query("SELECT id,kind,status FROM tasks"), [(task, "academy.review", "pending")])
        self.assertFalse((self.root / "first-use").exists())
        self.assertIn("Bekliyor", sub.history(self.project))
        self.assertNotIn(self.goal, sub.history(self.project))
        self.assertEqual(sub.history("Diğer"), "Kayıt yok.")

    def test_cli_and_refresh(self):
        task = self.save()
        with terminal(), patch.object(sys, "argv", ["academy_review", "--submission", task]):
            with self.assertRaises(SystemExit) as exit_call:
                academy_review.main()
        self.assertEqual(exit_call.exception.code, 0)
        result = sub.history(self.project)
        self.assertIn("Doğrulandı", result)
        self.assertIn("Önizleme yok", result)
        self.assertEqual(self.query("SELECT decision FROM operator_decisions"), [("approved",)])
        report, = self.root.rglob("rapor.md")
        manifest = json.loads(report.with_name("manifest.json").read_bytes())
        self.assertEqual(manifest["artifacts"][0]["producer"], task)
        self.assertEqual(manifest["report_sha256"], sub.sha(report.read_bytes()))
        for secret in (self.goal, "Özel belge"):
            self.assertNotIn(secret, result + self.out.getvalue() + str(manifest))
        report.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            sub.history(self.project)

    def test_change_needs_new_approval(self):
        first = self.save()
        with terminal():
            sub.run(first)
        second = sub.save(self.project, self.goal + "!")
        self.assertNotEqual(first, second)
        with terminal("REJECT"):
            self.assertEqual(sub.run(second)[0], TaskStatus.CANCELLED)
        self.assertEqual(len(list(self.root.rglob("rapor.md"))), 1)
        self.assertIn("İptal", sub.history(self.project, second))
        self.assertNotIn("Doğrulandı", sub.history(self.project, second))

    def test_changed_documents(self):
        old = self.save()
        self.doc.write_bytes(b"changed")
        with terminal(), self.assertRaises(ValueError):
            sub.run(old)
        self.assertNotEqual(old, self.save())
        self.assertFalse((self.root / "deliveries").exists())

    def test_wrong_principal(self):
        task = self.save()
        with patch.object(sub, "principal", return_value="another"), terminal(), self.assertRaises(ValueError):
            sub.run(task)

    def test_invalid_names(self):
        for project in ("..", "A/B", "demo", "CON", "a.", "x&start", "a\\b", "a "):
            with self.assertRaises(ValueError):
                sub.project_key(project)

    def test_goal_limits(self):
        for goal in ("", " ", "a" * 1501, "\ud800", "😀" * 1200, "a\x00b"):
            with self.assertRaises(ValueError):
                sub.intent(self.project, goal, "a" * 64)

    def test_missing(self):
        self.doc.unlink()
        with self.assertRaises(ValueError):
            self.save()
        self.assertFalse(self.db.exists())

    def test_linked_input(self):
        original = Path.lstat
        def linked(path):
            if path == self.doc.parent:
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return original(path)
        with patch.object(Path, "lstat", linked), self.assertRaises(OSError):
            self.save()

    def test_stdin(self):
        task = self.save()
        with patch.object(sys.stdin, "isatty", return_value=False), self.assertRaises(PermissionError):
            sub.run(task)
        self.assertEqual(self.query("SELECT status FROM tasks"), [("pending",)])

    def test_corrupt_goal(self):
        task = self.save()
        self.query("UPDATE tasks SET params=replace(params,'calc','echo')")
        with terminal(), self.assertRaises(ValueError):
            sub.run(task)

    def test_bad_wal(self):
        self.save()
        self.db.with_name("tom_core.db-wal").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            sub.history(self.project)

    def test_shell_and_double_start(self):
        task = self.save()
        exe = self.base / ".venv/Scripts/python.exe"
        exe.parent.mkdir(parents=True)
        exe.touch()
        window = sub.Terminal()
        with patch.object(sys, "platform", "win32"), patch.object(sys, "executable", str(exe)), \
                patch.object(sub.subprocess, "CREATE_NEW_CONSOLE", 16, create=True), \
                patch.object(sub.subprocess, "Popen") as popen:
            popen.return_value.poll.return_value = None
            with self.assertRaises(ValueError):
                window.start(self.project, self.goal + "!", task)
            window.start(self.project, self.goal, task)
            with self.assertRaises(RuntimeError):
                window.start(self.project, self.goal, task)
            popen.assert_called_once_with([str(exe), "-E", "-s", "-B", "-X", "utf8", "-m",
                                           "mas.tasks.academy_review", "--submission", task],
                                          shell=False, cwd=self.base, close_fds=True, creationflags=16)
        self.assertIn("Bekliyor", sub.history(self.project))

    def test_form_failure_and_close(self):
        events = queue.Queue()
        process = Mock()
        process.start.side_effect = PermissionError(self.goal)
        submission_worker(events, process, "start", self.project, self.goal, "a" * 64)
        message, saved = events.get_nowait()
        self.assertIsNone(saved)
        self.assertNotIn(self.goal, message)
        form = AcademyForm.__new__(AcademyForm)
        form.panel = Mock()
        form.timer = 1
        form.terminal = process
        form.close()
        form.panel.after_cancel.assert_called_once_with(1)
        process.terminate.assert_not_called()
