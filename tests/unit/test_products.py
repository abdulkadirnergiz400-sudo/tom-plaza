"""Offline integration using a private temporary store and real graph/executor."""
from dataclasses import replace
from pathlib import Path
from queue import Queue
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

from mas.tasks import board, directorate as d, products as p, submission as sub
from tom_plaza import directorate_worker


class Products(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = Path(folder.name)
        (base / "requirements.txt").touch()
        self.root = base / ".tom-review"
        self.db = self.root / "data/tom_core.db"
        self.fields = ("Bütçe planı", p.TEAM, "Bütçe yönetimi", "Öğrenciler", p.CHOICES[1])
        for guard in (patch.object(sub.doctor, "ROOT", base), patch.object(Path, "cwd", return_value=base),
                      patch("socket.socket.connect", side_effect=AssertionError),
                      patch.object(sub, "_spawn", side_effect=AssertionError)):
            guard.start()
            self.addCleanup(guard.stop)

    def sql(self, query, args=()):
        db = sqlite3.connect(self.db)
        try:
            with db:
                return db.execute(query, args).fetchall()
        finally:
            db.close()

    def save(self, name=None):
        fields = (name or self.fields[0], *self.fields[1:])
        return d.save(fields, d.propose(fields)[0])

    def complete(self):
        plan = self.save()
        self.assertEqual(d.launch(plan, None).state, "Tamamlandı")
        return plan

    def test_preview_is_offline_and_not_persisted(self):
        plan, text = d.propose(self.fields)
        self.assertEqual(plan, d.propose(self.fields)[0])
        self.assertIn("varsayımdır", text)
        for title in (*p.CHOICES, "Hedef kitle", "Problem", "Üretim zorluğu", "Tahmini süre",
                      "Rekabet riski", "Farklılaşma"):
            self.assertIn(title, text)
        self.assertFalse(self.db.exists())

    def test_examples_change_with_topic(self):
        self.assertIn("harcama", p.ideas("Bütçe", "Öğrenciler"))
        self.assertIn("tekrar günleri", p.ideas("Sınav", "Adaylar"))
        self.assertIn("Fotoğraf", p.ideas("Fotoğraf", "Yeni başlayanlar"))

    def test_status_rollback_is_not_replayable(self):
        plan = self.complete()
        self.sql("UPDATE tasks SET status='pending',output_id=NULL WHERE id=?", (plan.child,))
        with self.assertRaises(ValueError):
            d.launch(plan, None)
        self.assertFalse(board.page()[0])

    def test_input_bounds(self):
        for bad in ("", " ", "x\ny", "a" * 81, "a\u202ex"):
            for pos in (2, 3, 4):
                fields = list(self.fields)
                fields[pos] = bad
                with self.assertRaises(ValueError):
                    d.propose(fields)

    def test_selection_bound_to_plan(self):
        old, _ = d.propose(self.fields)
        for choice in (p.CHOICES[0], p.CHOICES[2]):
            fields = (*self.fields[:-1], choice)
            with self.assertRaises(ValueError):
                d.save(fields, old)
            self.assertNotEqual(d.propose(fields)[0].child, old.child)

    def test_no_sale_or_delivery(self):
        plan = self.complete()
        entry, = board.page(p.TEAM, "Tamamlandı")[0]
        self.assertEqual(entry, d.status(plan))
        for title in ("Bütçe yönetimi / Karar tablosu", "Hedef kullanıcı", "Özellikler",
                      "MVP", "Üretim kontrol listesi", "Yayın yok"):
            self.assertIn(title, entry.receipt)
        self.assertIn("0 doğrulanmış teslim", board.page()[2])
        self.assertFalse(entry.delivery_ready)
        self.assertFalse(entry.network_task)
        self.assertFalse(self.sql("SELECT * FROM operator_decisions"))
        self.assertFalse((self.root / "deliveries").exists())
        self.assertEqual(self.sql("SELECT kind,status FROM artifacts ORDER BY rowid"),
                         [("summary_draft", "verified"), ("validation_report", "verified")])

    def test_duplicate_execution(self):
        plan = self.complete()
        self.assertEqual(self.save(), plan)
        with self.assertRaises(PermissionError):
            d.launch(plan, None)
        self.assertEqual(self.sql("SELECT count(*) FROM artifacts"), [(2,)])

    def test_owner(self):
        plan = self.save()
        with patch.object(sub, "principal", return_value="other-owner"):
            self.assertFalse(d.dashboard()[0])
            self.assertFalse(board.page()[0])
            with self.assertRaises(ValueError):
                d.launch(plan, None)
        self.assertTrue(d.status(plan).pending)

    def test_forged_plan(self):
        plan = self.save()
        other = self.save("Başka plan")
        with self.assertRaises(ValueError):
            d.launch(replace(plan, child=other.child), None)
        self.assertTrue(d.status(other).pending)

    def test_isolation_and_filters(self):
        first = self.save()
        second = self.save("İkinci")
        d.launch(first, None)
        self.assertNotEqual(first.child, second.child)
        self.assertTrue(d.status(second).pending)
        self.assertFalse(d.dashboard("Forge")[0])
        self.assertFalse(d.dashboard("Scout")[0])
        self.assertFalse(board.page("Academy")[0])
        self.assertEqual(len(d.dashboard(p.TEAM)[0]), 2)
        self.assertEqual(len(board.page(p.TEAM, "Tamamlandı")[0]), 1)

    def test_cancel_before_execution(self):
        plan = self.save()
        line, = d.dashboard()[0]
        d.manage(line, "cancel")
        self.assertEqual(d.status(plan).state, "İptal edildi")
        with self.assertRaises(PermissionError):
            d.launch(plan, None)

    def test_no_terminal_resume(self):
        plan = self.save()
        with self.assertRaises(PermissionError):
            board.resume(Mock(), d.status(plan))

    def test_tampered_parameters(self):
        self.save()
        self.sql("UPDATE tasks SET params='{}'")
        self.assertFalse(board.page()[0])
        self.assertEqual(d.dashboard(), ([], False, 1))

    def test_tampered_bytes(self):
        self.complete()
        digest, = self.sql("SELECT digest FROM artifacts WHERE kind='summary_draft'")[0]
        (self.root / "artifacts" / digest[:2] / digest).write_bytes(b"replaced")
        self.assertFalse(board.page()[0])
        self.assertEqual(d.dashboard(), ([], False, 1))

    def test_draft_never_passes_as_verified(self):
        self.complete()
        self.sql("UPDATE artifacts SET status='draft' WHERE kind='summary_draft'")
        self.assertFalse(board.page()[0])

    def test_missing_link(self):
        self.complete()
        self.sql("DELETE FROM task_edges")
        self.assertFalse(board.page()[0])

    def test_missing_proof(self):
        self.complete()
        self.sql("DELETE FROM execution_events WHERE event='verified'")
        self.assertFalse(board.page()[0])

    def test_ui_worker(self):
        plan = self.save()
        line, = d.dashboard()[0]
        out = Queue()
        directorate_worker(out, "launch", (), plan, (p.TEAM, "Tümü", 0), None, line, "Normal")
        message, selected, page, _ = out.get_nowait()
        self.assertEqual(selected, plan)
        self.assertIn("Yerel taslak hazır", message)
        self.assertIn("MVP", page[0][0].detail())
