import io
from contextlib import closing
from pathlib import Path
import queue
import shutil
import sqlite3
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from mas.tasks import board
from mas.tasks import submission as sub
from tom_plaza import TaskBoard
from unit.test_executor import terminal


class BoardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.base = Path(tmp.name)
        cls.name = "Tom Test"
        cls.goal = "Private ' OR 1=1 --"
        (cls.base / "requirements.txt").touch()
        cls.original = cls.base / ".tom-review"
        doc = cls.original / "inbox" / cls.name / "private.md"
        doc.parent.mkdir(parents=True)
        doc.write_text("Lisans: MIT\nÖzel metin", encoding="utf8")
        with patch.object(sub.doctor, "ROOT", cls.base), patch.object(Path, "cwd", return_value=cls.base), \
                patch.object(sys, "stdout", io.StringIO()):
            cls.done = sub.save(cls.name, cls.goal)
            with terminal():
                sub.run(cls.done)
            cls.rejected = sub.save(cls.name, "ikinci")
            with terminal("REJECT"):
                sub.run(cls.rejected)
            cls.wait = sub.save(cls.name, "üçüncü")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        location = Path(tmp.name)
        (location / "requirements.txt").touch()
        self.root = location / ".tom-review"
        shutil.copytree(self.original, self.root)
        self.db = self.root / "data/tom_core.db"
        self.report, = self.root.rglob("rapor.md")
        self.manifest = self.report.with_name("manifest.json")
        for p in (patch.object(sub.doctor, "ROOT", location), patch.object(Path, "cwd", return_value=location),
                  patch("socket.socket.connect", side_effect=AssertionError)):
            p.start()
            self.addCleanup(p.stop)

    def sql(self, query, args=()):
        with closing(sqlite3.connect(self.db)) as db, db:
            return db.execute(query, args).fetchall()

    def entries(self):
        return {row.ident: row for row in board.page()[0]}

    def blocked(self):
        result = self.entries()
        if self.done in result:
            self.assertEqual(result[self.done].state, "Hata")
            self.assertNotIn("deliveries/", result[self.done].detail())

    def test_summary_private(self):
        content = self.db.read_bytes()
        rows = self.entries()
        self.assertEqual(set(rows), {self.done, self.rejected, self.wait})
        self.assertEqual(rows[self.done].project, "Tom Test")
        self.assertIn("Doğrulandı", rows[self.done].detail())
        self.assertEqual(len(rows[self.done].stages), 6)
        self.assertIn("Forge", rows[self.done].detail())
        for text in (self.goal, "Özel metin", "private.md", str(self.root), "Scout"):
            self.assertNotIn(text, str(rows))
        self.assertEqual(self.entries(), rows)
        self.assertEqual(self.db.read_bytes(), content)

    def test_filters(self):
        self.assertEqual(len(board.page("Forge")[0]), 2)
        self.assertEqual(board.page(state="Reddedildi")[0][0].ident, self.rejected)
        self.assertEqual(board.page(state="Bekliyor")[0][0].ident, self.wait)
        self.assertFalse(board.page("Forge", "Bekliyor")[0])
        with self.assertRaises(ValueError):
            board.page("Academy' OR 1=1 --")

    def test_latest_and_pages(self):
        self.sql("UPDATE tasks SET updated_at='2030-01-02 10:00:00' WHERE id=?", (self.wait,))
        with patch.object(board, "LIMIT", 1):
            first, more, _ = board.page()
            self.assertTrue(more)
            self.assertEqual(first[0].ident, self.wait)
            self.assertNotEqual(board.page(offset=1)[0][0].ident, self.wait)
            self.assertFalse(board.page(offset=2)[1])

    def test_same_project_name_other_account(self):
        mine = self.entries()
        with patch.object(sub, "principal", return_value="other account"):
            self.assertFalse(self.entries())
            other = sub.save(self.name, self.goal)
            self.assertEqual(list(self.entries()), [other])
        self.assertEqual(self.entries(), mine)

    def test_forged_scope(self):
        self.sql("UPDATE tasks SET version='fake' WHERE id=?", (self.done,))
        self.assertNotIn(self.done, self.entries())

    def test_forged_stage(self):
        self.sql("UPDATE tasks SET kind='scout.fetch' WHERE kind='forge.scan'")
        self.assertEqual(list(self.entries()), [self.wait])

    def test_fake_approval(self):
        self.sql("UPDATE operator_decisions SET operator_hash='bad'")
        self.assertNotIn(self.done, self.entries())
        self.assertNotIn(self.rejected, self.entries())

    def test_modified_manifest(self):
        self.manifest.write_bytes(b"{}")
        self.blocked()

    def test_missing_report(self):
        self.report.unlink()
        self.blocked()

    def test_oversized_report(self):
        self.report.write_bytes(b"X" * 65537)
        self.blocked()

    def test_hash(self):
        self.report.write_bytes(b"secret")
        self.blocked()

    def test_linked_database(self):
        original = Path.lstat
        def linked(path):
            if path == self.db:
                return SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0)
            return original(path)
        with patch.object(Path, "lstat", linked), self.assertRaises(OSError):
            board.page()

    def test_active_journal(self):
        for suffix in ("-wal", "-journal"):
            path = self.db.with_name(self.db.name + suffix)
            path.write_bytes(b"busy")
            with self.assertRaises(ValueError):
                board.page()
            path.unlink()

    def test_corrupt_database(self):
        self.db.write_bytes(b"secret")
        events = queue.Queue()
        board.work(events, ("Tümü", "Tümü", 0), None)
        self.assertEqual(events.get_nowait(), ([], False, board.ERROR))

    def test_resume_no_new_record(self):
        item = self.entries()[self.wait]
        count = self.sql("SELECT count(*) FROM tasks")
        with patch.object(sub, "save", side_effect=AssertionError), patch.object(sub, "_spawn") as launch:
            board.resume(sub.Terminal(), item)
            launch.assert_called_once_with(self.wait)
        self.assertEqual(self.sql("SELECT count(*) FROM tasks"), count)
        with patch.object(sys, "stdout", io.StringIO()), terminal():
            sub.run(self.wait)
        self.assertIn("Doğrulandı", self.entries()[self.wait].detail())

    def test_changed_documents(self):
        item = self.entries()[self.wait]
        (self.root / "inbox" / self.name / "private.md").write_bytes(b"changed")
        with patch.object(sub, "_spawn", side_effect=AssertionError), self.assertRaises(ValueError):
            board.resume(sub.Terminal(), item)

    def test_modified_goal(self):
        item = self.entries()[self.wait]
        self.sql("UPDATE tasks SET params='{}' WHERE id=?", (self.wait,))
        with self.assertRaises((KeyError, ValueError)):
            board.resume(sub.Terminal(), item)

    def test_final_and_interrupted(self):
        rows = self.entries()
        self.sql("UPDATE tasks SET status='interrupted' WHERE id=?", (self.wait,))
        self.assertEqual(self.entries()[self.wait].state, "Kesildi")
        for item in rows.values():
            with self.assertRaises(ValueError):
                board.resume(Mock(), item)

    def test_headless_select(self):
        view = TaskBoard.__new__(TaskBoard)
        view.table = Mock()
        view.view = Mock()
        view.resume = Mock()
        view.entries = self.entries()
        for ident, state in ((self.wait, "normal"), (self.rejected, "disabled"), (self.done, "disabled")):
            view.table.selection.return_value = (ident,)
            view.select()
            view.resume.configure.assert_called_with(state=state)
            self.assertNotIn(self.goal, view.message)
