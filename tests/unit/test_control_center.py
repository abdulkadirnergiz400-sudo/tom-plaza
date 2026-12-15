import io
import os
from pathlib import Path
import queue
import shutil
import sqlite3
import stat
import sys
import tempfile
from contextlib import closing
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from mas.tasks import control_center as ui, first_review
from unit.test_executor import terminal
from tom_plaza import Plaza


class ControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.source = Path(tmp.name) / "source"
        with patch.object(ui.doctor, "ROOT", cls.source), patch.object(Path, "cwd", return_value=cls.source), \
                patch.object(sys, "argv", ["tom-review"]), patch.object(sys, "stdout", io.StringIO()), terminal():
            cls.source.mkdir()
            (cls.source / "requirements.txt").touch()
            if first_review.main():
                raise RuntimeError("First-use fixture failed")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "İlk iş"
        shutil.copytree(self.source, self.base)
        self.root = self.base / ui.doctor.WORK
        self.db = self.root / "data/tom_core.db"
        self.report, = self.root.rglob("rapor.md")
        self.manifest = self.report.with_name("manifest.json")
        for target, key in ((ui.doctor, "ROOT"), (Path, "cwd")):
            p = patch.object(target, key, self.base if key == "ROOT" else lambda: self.base)
            p.start()
            self.addCleanup(p.stop)

    def mutate(self, sql):
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute(sql)

    def blocked(self):
        pages = ui.load()
        self.assertIn(pages["Raporlar"], (ui.BLOCKED, ui.ERROR))
        self.assertNotIn("Proje değerlendirmesi", str(pages))
        self.assertNotIn(str(self.base), str(pages))

    def test_six_pages_without_writes(self):
        def files():
            return {p: (p.stat().st_mtime_ns, ui.sha(p.read_bytes()))
                    for p in self.root.rglob("*") if p.is_file()}
        before = files()
        with patch("socket.socket.connect", side_effect=AssertionError), \
                patch("tom_plaza.Desk", side_effect=AssertionError):
            pages = ui.load()
        self.assertEqual(files(), before)
        self.assertEqual(tuple(pages), ui.PAGES)
        self.assertIn("doğrulandı", pages["Genel Durum"])
        self.assertIn("Metin içinde arama", pages["Raporlar"])
        self.assertIn(ui.REPORT, pages["Raporlar"])
        self.assertIn("Onaylandı", pages["Onaylar ve Denetim"])
        self.assertIn("Dizin", pages["Academy"])
        self.assertIn("çalıştırılmadı", pages["Scout/Forge"])
        self.assertEqual(len(pages["Görevler"].splitlines()), 11)

    def test_empty(self):
        self.db.unlink()
        self.assertEqual(ui.load()["Görevler"], ui.EMPTY)
        self.assertFalse(self.db.exists())

    def test_other_project(self):
        self.mutate("UPDATE tasks SET project='private'")
        self.assertEqual(ui.load()["Raporlar"], ui.EMPTY)

    def test_wrong_version(self):
        self.mutate("UPDATE tasks SET version='private' WHERE kind='review.summary'")
        self.blocked()

    def test_missing_decision(self):
        self.mutate("DELETE FROM operator_decisions")
        self.blocked()

    def test_bad_database(self):
        self.db.write_bytes(b"bad")
        self.blocked()

    def test_busy(self):
        self.db.with_name("tom_core.db-wal").write_bytes(b"busy")
        self.blocked()

    def test_permission(self):
        with patch.object(ui.sqlite3, "connect", side_effect=PermissionError(str(self.base))):
            self.blocked()

    def test_missing_report(self):
        self.report.unlink()
        self.blocked()

    def test_private_text(self):
        self.report.write_bytes(b"<script>private</script>")
        self.blocked()
        self.assertNotIn("private", str(ui.load()))

    def test_large(self):
        self.manifest.write_bytes(b" " * 65537)
        self.blocked()

    def test_invalid_manifest(self):
        self.manifest.write_bytes(b"{")
        self.blocked()

    def test_traversal_even_with_matching_digest(self):
        import json
        doc = json.loads(self.manifest.read_bytes())
        doc["report_path"] = "../private"
        raw = ui.pack(doc)
        self.manifest.write_bytes(raw)
        with patch.object(ui, "artifact", return_value=("id", ui.sha(raw), doc["inputs"], raw)):
            self.blocked()

    def test_linked_report(self):
        self.report.unlink()
        try:
            self.report.symlink_to(self.source / self.report.relative_to(self.base))
        except OSError as exc:
            if os.name == "nt" and exc.winerror == 1314:
                self.skipTest("Windows symlink privilege unavailable")
            raise
        self.blocked()

    def test_junction(self):
        original = Path.lstat
        def linked(path):
            if path == self.report.parent:
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return original(path)
        with patch.object(Path, "lstat", linked):
            self.blocked()

    def test_launcher(self):
        cmd = (Path(__file__).resolve().parents[2] / "tom-control.cmd").read_text()
        self.assertIn("-E -s -B -X utf8 tom_plaza.py", cmd)
        for token in ("%*", "%1", "powershell", "pip ", "start ", "ollama", "http", "cmd /c"):
            self.assertNotIn(token, cmd.lower())

    def test_headless_navigation(self):
        view = Plaza.__new__(Plaza)
        view.root = Mock()
        view.links = {}
        view.heading = Mock()
        view.text = Mock()
        view.reload = Mock()
        view.page = "Raporlar"
        view.result = queue.Queue()
        view.result.put(ui.load())
        view.poll()
        self.assertIn(ui.REPORT, view.text.insert.call_args.args[1])
        view.text.configure.assert_called_with(state="disabled")
        view.pending = "timer"
        view.close()
        view.root.after_cancel.assert_called_once_with("timer")
        view.root.destroy.assert_called_once()
