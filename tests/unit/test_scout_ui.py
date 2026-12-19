"""Offline only. Terminal and GitHub responses are test doubles."""
from contextlib import closing
import io
import json
import os
from pathlib import Path
import queue
import sqlite3
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

from mas.tasks import board, scout_ui as scout, submission as sub
from mas.tasks.models import TaskStatus as S
from unit.test_github_review import URL, Fake, gh, COMMIT
from unit.test_executor import terminal
from tom_plaza import scout_worker


class ScoutUI(unittest.TestCase):
    goal = "Gizli amaç & echo command"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "İlk iş"
        self.base.mkdir()
        (self.base / "requirements.txt").touch()
        self.root = self.base / ".tom-review"
        self.db = self.root / "data/tom_core.db"
        self.out = io.StringIO()
        self.fake = Fake()
        for p in (patch.object(sub.doctor, "ROOT", self.base), patch.object(Path, "cwd", return_value=self.base),
                  patch.object(sys, "stdout", self.out), patch.object(gh.GitHub, "get", self.fake.get),
                  patch("socket.socket.connect", side_effect=AssertionError)):
            p.start()
            self.addCleanup(p.stop)

    def sql(self, statement):
        with closing(sqlite3.connect(self.db)) as db, db:
            return db.execute(statement).fetchall()

    def save(self):
        return scout.save(URL, self.goal)

    def item(self):
        item, = board.page("Scout")[0]
        return item

    def deliver(self):
        task = self.save()
        with terminal():
            status, folder = scout.run(task)
        self.assertEqual(status, S.SUCCEEDED)
        return folder

    def test_no_access_before_approval(self):
        task = self.save()
        self.assertEqual(task, self.save())
        self.assertTrue(self.item().pending)
        self.assertNotEqual(task, scout.save(URL, self.goal + "!"))
        self.assertNotEqual(task, scout.save(URL + "2", self.goal))
        self.assertNotIn(self.goal, str(self.sql("SELECT params FROM tasks")))
        with patch.object(sys.stdin, "isatty", return_value=False), self.assertRaises(PermissionError):
            scout.run(task)
        self.assertFalse(self.fake.calls)

    def test_invalid_sources(self):
        for url in ("http://github.com/a/b", "https://user:pass@github.com/x/y",
                    "https://127.0.0.1/x/y", URL + "?token=x", URL + "#a", URL + "/..",
                    URL + " & echo", URL + ".git", URL + "\n"):
            with self.assertRaises(ValueError):
                scout.save(url)
        self.assertFalse(self.db.exists())
        self.assertFalse(self.fake.calls)

    def test_three_distinct_permissions(self):
        task = self.save()
        challenges = []
        counts = []
        def answer(prompt):
            challenges.append(prompt.split()[-1].rstrip(":"))
            counts.append(len(self.fake.calls))
            return "APPROVE " + challenges[-1]
        with terminal(), patch("builtins.input", side_effect=answer):
            state, folder = scout.run(task)
        self.assertEqual(state, S.SUCCEEDED)
        self.assertEqual(counts, [0, 2, 6])
        self.assertEqual(len(set(challenges)), 3)
        self.assertEqual(len(self.sql("SELECT task_id FROM operator_decisions")), 3)
        item = self.item()
        self.assertIn(COMMIT, item.receipt)
        self.assertIn("Doğrulandı", item.receipt)
        self.assertIn("Forge", item.detail())
        self.assertNotIn(URL, str(item))
        self.assertNotIn(self.goal, str(self.fake.calls) + self.out.getvalue() + str(item))
        self.assertFalse(board.page("Academy")[0])
        self.assertEqual(board.page("Forge")[0], [item])
        manifest = json.loads((folder / "manifest.json").read_bytes())
        self.assertEqual(manifest["source"]["commit"], COMMIT)
        self.assertEqual(manifest["artifacts"][0]["producer"], task)
        self.assertEqual(manifest["report_sha256"], gh.sha((folder / "rapor.md").read_bytes()))
        self.assertEqual(task, self.save())
        with terminal(), self.assertRaises(PermissionError):
            scout.run(task)
        self.assertEqual(len(self.fake.calls), 6)

    def test_reject_metadata(self):
        task = self.save()
        with terminal("REJECT"):
            self.assertEqual(scout.run(task)[0], S.CANCELLED)
        self.assertFalse(self.fake.calls)
        self.assertEqual(self.item().state, "Reddedildi")
        with self.assertRaises(ValueError):
            board.resume(Mock(), self.item())

    def test_nonce_cannot_be_reused(self):
        task = self.save()
        answers = []
        def replay(prompt):
            answers.append("APPROVE " + prompt.split()[-1].rstrip(":"))
            return answers[0]
        with terminal(), patch("builtins.input", side_effect=replay):
            self.assertEqual(scout.run(task)[0], S.AWAITING_APPROVAL)
        self.assertEqual(len(self.fake.calls), 2)
        self.assertFalse(self.item().pending)
        with terminal(), self.assertRaises(PermissionError):
            scout.run(task)

    def test_reject_delivery(self):
        task = self.save()
        choices = iter(["APPROVE", "APPROVE", "REJECT"])
        with terminal(), patch("builtins.input", side_effect=lambda p: next(choices)+" "+p.split()[-1][:-1]):
            self.assertEqual(scout.run(task)[0], S.CANCELLED)
        self.assertFalse(list(self.root.rglob("rapor.md")))
        self.assertEqual(self.item().state, "Reddedildi")

    def test_principal(self):
        task = self.save()
        with terminal(), patch.object(sub, "principal", return_value="other"), self.assertRaises(ValueError):
            self.assertFalse(board.page()[0])
            scout.run(task)
        self.assertFalse(self.fake.calls)

    def test_plan_tamper(self):
        task = self.save()
        self.sql("UPDATE tasks SET params=replace(params,'GET','POST')")
        with terminal(), self.assertRaises(ValueError):
            scout.run(task)
        self.assertFalse(board.page()[0])
        self.assertFalse(self.fake.calls)

    def test_private(self):
        self.fake.data["metadata"]["private"] = True
        with terminal():
            self.assertEqual(scout.run(self.save())[0], S.INTERRUPTED)
        self.assertEqual(self.item().state, "Kesildi")
        self.assertEqual(len(self.fake.calls), 1)

    def test_wrong_pin(self):
        self.fake.data["commits"]["sha"] = "b"*40
        with terminal():
            self.assertEqual(scout.run(self.save())[0], S.INTERRUPTED)
        self.assertFalse(self.item().receipt)

    def test_large_tree(self):
        self.fake.data["trees"]["tree"][0]["size"] = 99999999
        with terminal():
            self.assertEqual(scout.run(self.save())[0], S.INTERRUPTED)
        self.assertNotIn("blobs", str(self.fake.calls))

    def test_failed_call_no_replay(self):
        task = self.save()
        with patch.object(gh.GitHub, "get", side_effect=TimeoutError) as get, terminal():
            self.assertEqual(scout.run(task)[0], S.INTERRUPTED)
            with self.assertRaises(PermissionError):
                scout.run(task)
            self.assertEqual(get.call_count, 1)

    def test_abandoned_claim(self):
        task = self.save()
        self.sql("UPDATE tasks SET status='running'")
        self.sql("INSERT INTO execution_claims(task_id,owner,attempt,replayable) SELECT id,'old',1,0 FROM tasks")
        with terminal(), self.assertRaises(PermissionError):
            scout.run(task)
        self.assertFalse(self.fake.calls)
        self.assertFalse(self.item().pending)

    def test_report_and_badge_tamper(self):
        folder = self.deliver()
        report = folder / "rapor.md"
        original = report.read_bytes()
        report.write_bytes(b"Do not display")
        self.assertEqual(self.item().state, "Hata")
        report.write_bytes(original)
        self.sql("DELETE FROM operator_decisions")
        self.assertFalse(self.item().receipt)

    def test_wrong_lineage(self):
        self.deliver()
        self.sql("DELETE FROM artifact_inputs")
        self.assertEqual(self.item().state, "Hata")

    def test_reparse(self):
        self.save()
        original = Path.lstat
        def linked(path):
            if path == self.db:
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return original(path)
        with patch.object(Path, "lstat", linked), self.assertRaises(OSError):
            board.page()

    def test_form_and_windows_launch(self):
        results = queue.Queue()
        window = sub.Terminal()
        scout_worker(results, window, "save", URL, self.goal, None)
        message, task = results.get_nowait()
        self.assertNotIn(URL, message)
        self.assertTrue(task)
        exe = self.base / ".venv/Scripts/python.exe"
        exe.parent.mkdir(parents=True)
        exe.touch()
        with patch.object(sys, "platform", "win32"), patch.object(sys, "executable", str(exe)), \
                patch.object(sub.subprocess, "CREATE_NEW_CONSOLE", 16, create=True), \
                patch.object(sub.subprocess, "Popen") as launch:
            launch.return_value.poll.return_value = None
            with self.assertRaises(ValueError):
                window.scout(task, scout.plan(URL, "changed"))
            board.resume(window, self.item())
            with self.assertRaises(RuntimeError):
                window.scout(task)
            launch.assert_called_once_with([str(exe), "-E", "-s", "-B", "-X", "utf8", "-m",
                                            "mas.tasks.scout_ui", "--submission", task],
                                           cwd=self.base, shell=False, close_fds=True, creationflags=16)
        self.assertFalse(self.fake.calls)

    def test_redirect_no_proxy(self):
        with patch.object(gh.GitHub, "get", self.real_get), patch.object(gh, "_HTTPS") as conn, \
                patch.dict(os.environ, {"HTTPS_PROXY": "http://127.0.0.1:1"}), terminal():
            conn.return_value.getresponse.return_value.status = 302
            self.assertEqual(scout.run(self.save())[0], S.INTERRUPTED)
            self.assertEqual(conn.call_count, 1)
            self.assertEqual(conn.return_value.request.call_args.args, ("GET", "/repos/example/word-count"))

    real_get = staticmethod(gh.GitHub.get)
