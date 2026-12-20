"""Offline multi-plan tests using the same isolated fixtures as Sprint 13."""
from dataclasses import replace
import queue
import unittest
from unittest.mock import patch

from mas.tasks import directorate as d, submission as sub, scout_ui, delivery_recovery
from mas.tasks.executor import TaskExecutor, Handler
from mas.tasks.recovery import exclusive, ExecutorBusy
from unit import test_directorate_flow as fixtures
from unit.test_executor import terminal
from unit.test_github_review import gh, Fake, COMMIT
from tom_plaza import directorate_worker


class MultiPlan(unittest.TestCase):
    setUp = fixtures.Plans.setUp
    record = fixtures.Plans.record
    sql = fixtures.Plans.sql

    def local_line(self):
        self.record(self.local)
        return d.dashboard("Academy")[0][0]

    def fail_local(self):
        line = self.local_line()
        with sub.reader(self.root) as db:
            scope, _ = sub.stored(db, line.plan.child)
        graph = d.TaskGraph(d.ArtifactStore(self.root), *scope)

        def fail(*args):
            raise OSError

        TaskExecutor(graph, {sub.KIND: Handler(fail, "search_results", pure=True)}).run(only=line.plan.child)
        return d.dashboard("Academy", "Hata")[0][0]

    def test_sprint13_read_only_default_and_upgrade(self):
        self.record(self.local)
        before = self.db.read_bytes()
        line = self.local_line()
        self.assertEqual(line.priority, "Normal")
        self.assertEqual(self.db.read_bytes(), before)
        d.manage(line, "priority", "Yüksek")
        self.record(self.remote)
        rows, more, hidden = d.dashboard()
        self.assertEqual([x.priority for x in rows], ["Yüksek", "Normal"])
        self.assertFalse(more or hidden)
        self.assertEqual(self.sql("SELECT count(*) FROM execution_events"), [(0,)])

    def test_stale_priority_and_invalid_rank(self):
        line = self.local_line()
        with self.assertRaises(ValueError):
            d.manage(line, "priority", "urgent")
        d.manage(line, "priority", "Düşük")
        with self.assertRaises(PermissionError):
            d.manage(line, "priority", "Yüksek")

    def test_foreign_user(self):
        line = self.local_line()
        with patch.object(sub, "principal", return_value="other"):
            self.assertEqual(d.dashboard(), ([], False, 0))
            with self.assertRaises(ValueError):
                d.manage(line, "cancel")

    def test_spoofed_child_isolated(self):
        line = self.local_line()
        scout = self.record(self.remote)
        with self.assertRaises(PermissionError):
            d.manage(replace(line, plan=replace(line.plan, child=scout.child)), "cancel")
        self.sql("UPDATE department_plans SET child=lower(hex(randomblob(32))) WHERE name='Depo'")
        self.assertEqual(d.dashboard(), ([line], False, 1))

    def test_filters_and_cancellation(self):
        local = self.local_line()
        self.record(self.remote)
        scout = d.dashboard("Scout")[0][0]
        self.assertFalse(d.dashboard("Forge")[0])
        for line in (local, scout):
            d.manage(line, "cancel")
            self.assertEqual(d.status(line.plan).state, "İptal edildi")
            with self.assertRaises(PermissionError):
                d.launch(line.plan, self.term)
            with self.assertRaises(PermissionError):
                d.manage(line, "cancel")
        self.assertEqual(len(d.dashboard(state="İptal edildi")[0]), 2)
        self.assertFalse(self.sql("SELECT * FROM operator_decisions"))

    def test_executor_owns_lock(self):
        line = self.local_line()
        with exclusive(d.ArtifactStore(self.root)):
            with self.assertRaises(ExecutorBusy):
                d.manage(line, "cancel")
        self.assertTrue(d.status(line.plan).pending)

    def test_unapproved_network_denied(self):
        plan = self.record(self.remote)
        with terminal("REJECT"), patch.object(gh.GitHub, "get", side_effect=AssertionError) as get:
            scout_ui.run(plan.child)
        get.assert_not_called()
        line = d.dashboard(state="Reddedildi")[0][0]
        self.assertFalse(line.retry)
        with self.assertRaises(PermissionError):
            d.manage(line, "retry")

    def test_verified_forge_dependency(self):
        line = self.local_line()
        self.record(self.remote)
        with terminal():
            sub.run(line.plan.child)
        done = d.dashboard("Forge", "Tamamlandı")[0]
        self.assertEqual([x.plan for x in done], [line.plan])
        self.assertIn("Manifest SHA-256", done[0].detail())
        self.assertEqual(len(d.dashboard(state="Bekliyor")[0]), 1)
        self.sql("DELETE FROM artifact_inputs WHERE child IN (SELECT output_id FROM tasks WHERE kind='academy.index')")
        self.assertFalse(d.dashboard(state="Tamamlandı")[0])
        self.assertEqual(d.dashboard()[2], 1)

    def test_missing_blob_no_success(self):
        plan = self.record(self.local)
        with terminal():
            sub.run(plan.child)
        self.sql("UPDATE artifact_blobs SET available=0")
        line = d.dashboard(state="Hata")[0][0]
        self.assertFalse(line.retry)
        self.assertNotIn("deliveries/", line.detail())

    def test_retry_local_only_after_explicit_start(self):
        failed = self.fail_local()
        self.assertTrue(failed.retry)
        d.manage(failed, "retry")
        self.assertTrue(d.status(failed.plan).pending)
        self.assertFalse(self.sql("SELECT * FROM artifacts"))
        with self.assertRaises(PermissionError):
            d.manage(failed, "retry")
        with terminal():
            sub.run(failed.plan.child)
        self.assertEqual(d.status(failed.plan).state, "Tamamlandı")

    def test_retry_limit(self):
        for _ in range(2):
            d.manage(self.fail_local(), "retry")
        self.assertFalse(self.fail_local().retry)

    def test_changed_source_no_retry(self):
        failed = self.fail_local()
        self.doc.write_text("changed", encoding="utf8")
        with self.assertRaises(PermissionError):
            d.manage(failed, "retry")

    def test_scout_delivery_recovery(self):
        plan = self.record(self.remote)

        def answer(prompt):
            if " deliver " in prompt:
                raise EOFError
            return "APPROVE " + prompt.split()[-1][:-1]

        with terminal(), patch.object(gh.GitHub, "get", Fake().get), patch("builtins.input", side_effect=answer):
            scout_ui.run(plan.child)
        line = d.dashboard("Scout", "Onay bekliyor")[0][0]
        self.assertIn("Teslim onayına dön", line.detail())
        with self.assertRaises(PermissionError):
            d.manage(line, "cancel")
        with terminal(), patch.object(gh.GitHub, "get", side_effect=AssertionError):
            delivery_recovery.run(plan.child)
        self.assertIn(COMMIT, d.dashboard("Forge", "Tamamlandı")[0][0].detail())

    def test_worker_list_private_and_separate(self):
        self.local_line()
        self.record(self.remote)
        result = queue.Queue()
        with patch.object(sub, "_spawn") as spawn:
            directorate_worker(result, "list", (), None, ("Scout", "Tümü", 0), self.term, None, "Normal")
            rows, _, _ = result.get_nowait()[2]
            self.assertEqual(len(rows), 1)
            self.assertNotIn(self.remote[2], rows[0].detail())
            self.assertNotIn(self.remote[3], rows[0].detail())
            spawn.assert_not_called()

    def test_filters_and_paging(self):
        for i in range(3):
            self.record((f"Plan {i}", *self.local[1:3], str(i)))
        with patch.object(d, "LIMIT", 2):
            rows, more, _ = d.dashboard()
            self.assertTrue(more)
            self.assertEqual(len(rows), 2)
            self.assertEqual(d.dashboard(offset=2)[0][0].plan.name, "Plan 0")
        with self.assertRaises(ValueError):
            d.dashboard("none")

    def test_forged_approval_wait_is_hidden(self):
        self.record(self.remote)
        self.sql("UPDATE tasks SET status='awaiting_approval'")
        self.assertEqual(d.dashboard(), ([], False, 1))

    def test_permission_prompt_is_not_a_grant(self):
        plan = self.record(self.remote)
        with terminal(), patch("builtins.input", side_effect=EOFError), \
                patch.object(gh.GitHub, "get", side_effect=AssertionError) as network:
            scout_ui.run(plan.child)
        network.assert_not_called()
        item = d.dashboard(state="Onay bekliyor")[0][0]
        self.assertFalse(item.entry.delivery_ready)
        self.assertFalse(item.entry.pending)
        self.assertFalse(self.sql("SELECT * FROM operator_decisions"))

    def test_no_double_launch_during_active_terminal(self):
        item = self.local_line()
        with patch.object(sub, "_spawn") as spawn:
            spawn.return_value.poll.return_value = None
            d.launch(item.plan, self.term)
            with self.assertRaises(RuntimeError):
                d.launch(item.plan, self.term)
            spawn.assert_called_once_with(item.plan.child)
