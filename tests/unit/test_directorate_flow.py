from contextlib import closing
from dataclasses import replace
import io
from pathlib import Path
import queue
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

from mas.tasks import directorate as d, submission as sub, scout_ui, delivery_recovery
from unit.test_executor import terminal
from unit.test_github_review import Fake, gh, URL, COMMIT
from tom_plaza import directorate_worker


class Plans(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        (base / "requirements.txt").touch()
        self.root = base / ".tom-review"
        self.db = self.root / "data/tom_core.db"
        self.doc = self.root / "inbox/Kitap/a.md"
        self.doc.parent.mkdir(parents=True)
        self.doc.write_text("Yetenek: Metin arama", encoding="utf8")
        self.local = ("Araştırma", d.LOCAL, "Kitap", "özel amaç")
        self.remote = ("Depo", d.PUBLIC, URL, "özel amaç")
        self.term = sub.Terminal()
        for ctx in (patch.object(sub.doctor, "ROOT", base), patch.object(Path, "cwd", return_value=base),
                    patch("sys.stdout", io.StringIO()), patch("socket.socket.connect", side_effect=AssertionError),
                    patch("socket.getaddrinfo", side_effect=AssertionError)):
            ctx.start()
            self.addCleanup(ctx.stop)

    def record(self, fields):
        return d.save(fields, d.propose(fields)[0])

    def sql(self, statement):
        with closing(sqlite3.connect(self.db)) as db, db:
            return db.execute(statement).fetchall()

    def test_preview_without_db(self):
        for fields in (self.local, self.remote):
            _, text = d.propose(fields)
            self.assertIn("Forge", text)
            self.assertNotIn(fields[2], text)
            self.assertNotIn(fields[3], text)
        self.assertFalse(self.db.exists())

    def test_duplicate_and_filters(self):
        a = self.record(self.local)
        b = self.record(self.remote)
        self.assertEqual(a, self.record(self.local))
        self.assertEqual(d.catalog(), ([b, a], False))
        self.assertEqual(d.catalog(d.LOCAL), ([a], False))
        self.assertEqual(len(self.sql("SELECT id FROM tasks")), 2)

    def test_duplicate_name_rolls_back_child(self):
        self.record(self.local)
        with self.assertRaises(sqlite3.IntegrityError):
            self.record((*self.local[:3], "ikinci amaç"))
        self.assertEqual(len(self.sql("SELECT id FROM tasks")), 1)

    def test_unowned_child_never_adopted(self):
        scout_ui.save(*self.remote[2:])
        with self.assertRaises(ValueError):
            self.record(self.remote)
        self.assertEqual(d.catalog(), ([], False))

    def test_stale_source(self):
        draft = d.propose(self.local)[0]
        self.doc.write_text("changed", encoding="utf8")
        with self.assertRaises(ValueError):
            d.save(self.local, draft)
        self.assertFalse(self.db.exists())

    def test_stale_goal_and_url(self):
        draft = d.propose(self.remote)[0]
        for fields in ((*self.remote[:3], "new"), ("Depo", d.PUBLIC, "https://github.com/a/b", "özel amaç")):
            with self.assertRaises(ValueError):
                d.save(fields, draft)

    def test_principal(self):
        plan = self.record(self.local)
        with patch.object(sub, "principal", return_value="other"):
            self.assertEqual(d.catalog(), ([], False))
            with self.assertRaises(ValueError):
                d.launch(plan, self.term)

    def test_forged_child(self):
        plan = self.record(self.remote)
        with self.assertRaises(ValueError):
            d.launch(replace(plan, child="0"*64), self.term)
        self.sql("UPDATE department_plans SET version='fake'")
        with self.assertRaises(ValueError):
            d.status(plan)

    def test_corrupt_hash(self):
        plan = self.record(self.remote)
        self.sql("UPDATE tasks SET params_hash='bad'")
        with self.assertRaises(ValueError):
            d.status(plan)

    def test_sidecars(self):
        plan = self.record(self.local)
        for suffix in ("-wal", "-journal"):
            path = Path(str(self.db)+suffix)
            path.write_bytes(b"unknown")
            with self.assertRaises(ValueError):
                d.status(plan)
            path.unlink()

    def test_academy_receipt_and_tamper(self):
        plan = self.record(self.local)
        with terminal():
            sub.run(plan.child)
        entry = d.status(plan)
        self.assertEqual(entry.state, "Tamamlandı")
        self.assertIn("Manifest SHA-256", entry.receipt)
        next((self.root/"deliveries").glob("*/manifest.json")).write_bytes(b"{}")
        self.assertEqual(d.status(plan).state, "Hata")
        with self.assertRaises(PermissionError):
            d.launch(plan, self.term)


    def test_scout_three_decisions(self):
        plan = self.record(self.remote)
        with terminal(), patch.object(gh.GitHub, "get", Fake().get):
            scout_ui.run(plan.child)
        entry = d.status(plan)
        self.assertIn(COMMIT, entry.receipt)
        self.assertEqual(len(self.sql("SELECT decision FROM operator_decisions")), 3)
        self.assertEqual(len(entry.stages), 7)
        with self.assertRaises(PermissionError):
            d.launch(plan, self.term)

    def test_deny_no_network(self):
        plan = self.record(self.remote)
        with terminal("REJECT"), patch.object(gh.GitHub, "get", side_effect=AssertionError) as get:
            scout_ui.run(plan.child)
        get.assert_not_called()
        self.assertEqual(d.status(plan).state, "Reddedildi")
        with self.assertRaises(PermissionError):
            d.launch(plan, self.term)

    def test_recovery_offline(self):
        plan = self.record(self.remote)
        def answer(prompt):
            if " deliver " in prompt:
                raise EOFError
            return "APPROVE " + prompt.split()[-1][:-1]
        with terminal(), patch.object(gh.GitHub, "get", Fake().get), patch("builtins.input", side_effect=answer):
            scout_ui.run(plan.child)
        self.assertTrue(d.status(plan).delivery_ready)
        with terminal(), patch.object(gh.GitHub, "get", side_effect=AssertionError):
            delivery_recovery.run(plan.child)
        self.assertIn(COMMIT, d.status(plan).receipt)

    def test_worker_and_double_click(self):
        result = queue.Queue()
        with patch.object(sub, "_spawn", return_value=Mock()) as spawn:
            spawn.return_value.poll.return_value = None
            plan = None
            for action in ("preview", "record", "status", "launch", "launch"):
                directorate_worker(result, action, self.remote, plan, (None, 0), self.term)
                text, plan, _, ready = result.get_nowait()
                self.assertNotIn(URL, text)
                self.assertNotIn(self.remote[3], text)
                if action != "launch":
                    spawn.assert_not_called()
            spawn.assert_called_once_with(d.catalog()[0][0].child, scout=True)
            self.assertIsNone(plan)
            self.assertFalse(ready)

    def test_changed_documents_block_launch(self):
        plan = self.record(self.local)
        self.doc.write_text("changed", encoding="utf8")
        with self.assertRaises(ValueError):
            d.launch(plan, self.term)

    def test_pending_with_old_event_is_not_launchable(self):
        plan = self.record(self.local)
        self.sql("INSERT INTO execution_events(task_id,attempt,event) SELECT id,1,'interrupted' FROM tasks")
        with self.assertRaises(PermissionError):
            d.launch(plan, self.term)

    def test_academy_terminal_uses_exact_child(self):
        plan = self.record(self.local)
        with patch.object(sub, "_spawn") as spawn:
            d.launch(plan, self.term)
        spawn.assert_called_once_with(plan.child)

    def test_missing_verified_artifact(self):
        plan = self.record(self.local)
        with terminal():
            sub.run(plan.child)
        self.sql("UPDATE artifact_blobs SET available=0")
        self.assertNotEqual(d.status(plan).state, "Tamamlandı")
