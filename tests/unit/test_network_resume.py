"""No real network. Resume exactly one undecided Scout prompt."""
from unittest import TestCase
from unittest.mock import Mock, patch

from mas.tasks import approval, board, directorate as d, scout_ui as scout
from mas.tasks.models import TaskStatus as S
from mas.tasks.recovery import exclusive, ExecutorBusy
from unit import test_scout_ui as fixtures
from unit.test_executor import terminal
from unit.test_github_review import URL, Fake
from tom_plaza import DirectorateForm


class NetworkResume(TestCase):
    def setUp(self):
        fixtures.ScoutUI.setUp(self)
        self.fake.data = Fake(b"Count words in UTF-8 text files.").data
    sql = fixtures.ScoutUI.sql
    item = fixtures.ScoutUI.item

    def pause(self, second=False, template=d.CROSS):
        fields = ("Plan", template, URL, "private")
        self.plan = d.save(fields, d.propose(fields)[0])

        def close(prompt):
            if second and " scout.resolve " in prompt:
                return "APPROVE " + prompt.split()[-1][:-1]
            raise EOFError

        with terminal(), patch("builtins.input", side_effect=close):
            self.assertEqual(scout.run(self.plan.child)[0], S.AWAITING_APPROVAL)
        self.task = self.item().network_task
        self.assertTrue(self.task)

    def test_first_prompt_then_full_flow(self):
        self.pause()
        self.assertFalse(self.fake.calls)
        self.assertFalse(self.item().pending)
        with terminal():
            self.assertEqual(scout.resume_network(self.task)[0], S.SUCCEEDED)
        self.assertEqual(d.status(self.plan).state, "Tamamlandı")
        self.assertEqual(len(self.sql("SELECT * FROM operator_decisions")), 3)
        self.assertEqual(sum(op == "ref" for op, _ in self.fake.calls), 1)
        with terminal(), self.assertRaises(ValueError):
            scout.resume_network(self.task)

    def test_second_prompt_keeps_original_pin(self):
        self.pause(second=True)
        self.assertNotEqual(self.task, self.plan.child)
        self.fake.calls.clear()
        with terminal(), patch("mas.tasks.github_source.resolve", side_effect=AssertionError) as resolve:
            self.assertEqual(scout.resume_network(self.task)[0], S.SUCCEEDED)
        resolve.assert_not_called()
        self.assertNotIn("ref", [call for call, _ in self.fake.calls])
        self.assertIn("Doğrulandı", self.item().receipt)

    def test_rejection_final(self):
        self.pause(template=d.PUBLIC)
        with terminal("REJECT"):
            self.assertEqual(scout.resume_network(self.task)[0], S.CANCELLED)
        self.assertFalse(self.fake.calls)
        self.assertEqual(self.item().state, "Reddedildi")
        with self.assertRaises(ValueError):
            scout.network_review(self.root, self.task)

    def test_no_decision_on_three_bad_codes(self):
        self.pause()
        with terminal(), patch("builtins.input", return_value="APPROVE bad ") as answers:
            self.assertEqual(scout.resume_network(self.task)[0], S.AWAITING_APPROVAL)
        self.assertEqual(answers.call_count, 3)
        self.assertIn("boşluk", self.out.getvalue())
        self.assertTrue(self.item().network_task)
        self.assertFalse(self.fake.calls)
        self.assertFalse(self.sql("SELECT * FROM operator_decisions"))

    def test_retry_fresh_nonce(self):
        self.pause()
        codes = []
        def answer(prompt):
            codes.append(prompt.split()[-1][:-1])
            if len(codes) < 3:
                return "bad" if len(codes) == 1 else "APPROVE " + codes[0]
            return "REJECT " + codes[-1]
        with terminal(), patch("builtins.input", side_effect=answer):
            self.assertEqual(scout.resume_network(self.task)[0], S.CANCELLED)
        self.assertEqual(len(set(codes)), 3)
        self.assertFalse(self.fake.calls)

    def test_changed_while_typing(self):
        self.pause()
        def change(prompt):
            self.sql("UPDATE department_plans SET name='changed'")
            return "APPROVE " + prompt.split()[-1][:-1]
        with terminal(), patch("builtins.input", side_effect=change), self.assertRaises(ValueError):
            scout.resume_network(self.task)
        self.assertFalse(self.fake.calls)
        self.assertFalse(self.sql("SELECT * FROM operator_decisions"))

    def test_ambiguous_history_blocked(self):
        self.pause()
        self.sql("INSERT INTO execution_events(task_id,attempt,event) SELECT id,1,'external_intent' FROM tasks")
        with terminal(), self.assertRaises(PermissionError):
            scout.resume_network(self.task)
        self.assertFalse(self.item().network_task)
        self.assertFalse(self.fake.calls)

    def test_active_lock_blocked(self):
        self.pause()
        with exclusive(d.ArtifactStore(self.root)):
            self.assertFalse(self.item().network_task)
            with terminal(), self.assertRaises(ExecutorBusy):
                scout.resume_network(self.task)
        self.assertFalse(self.fake.calls)

    def test_invalid_pin(self):
        self.pause(second=True)
        self.fake.calls.clear()
        self.sql("UPDATE artifact_blobs SET available=0")
        with terminal(), self.assertRaises(ValueError):
            scout.resume_network(self.task)
        self.assertFalse(self.fake.calls)

    def test_scope_and_terminal(self):
        self.pause()
        with patch.object(d.submission, "principal", return_value="foreign"), self.assertRaises(ValueError):
            scout.network_review(self.root, self.task)
        with patch("sys.stdin.isatty", return_value=False), self.assertRaises(PermissionError):
            scout.resume_network(self.task)
        self.assertFalse(self.fake.calls)

    def test_both_panels_only_prompt(self):
        self.pause()
        row = d.dashboard()[0][0]
        panel = DirectorateForm.__new__(DirectorateForm)
        panel.view = panel.monitor = panel.table = panel.rank = Mock()
        panel.timer = None
        panel.summary = ""
        panel.buttons = {key: Mock() for key in ("recover", "launch", "priority")}
        panel.table.selection.return_value = (self.plan.ident,)
        panel.lines = {self.plan.ident: row}
        panel.choose()
        panel.buttons["recover"].configure.assert_called_with(state="normal")
        window = d.submission.Terminal()
        with patch.object(d.submission, "_spawn") as launch:
            launch.return_value.poll.return_value = None
            d.resume_network(row, window)
            with self.assertRaises(RuntimeError):
                board.resume(window, self.item())
            launch.assert_called_once_with(self.task, scout=True, network=True)
        self.assertFalse(self.fake.calls)

    def test_terminal_keeps_result_visible(self):
        with terminal(), patch("builtins.input", return_value="") as wait, self.assertRaises(SystemExit):
            approval.finish_terminal(S.AWAITING_APPROVAL)
        wait.assert_called_once()
        self.assertIn("onay bekliyor", self.out.getvalue())

    def test_recovered_flow_still_stops_at_forge(self):
        self.fake.data = Fake().data
        self.pause()
        with terminal():
            self.assertEqual(scout.resume_network(self.task)[0], S.BLOCKED)
        self.assertEqual(self.item().state, "Engelli")

    def test_decision_or_claim_blocks_prompt(self):
        self.pause()
        self.sql("INSERT INTO execution_claims(task_id,owner,attempt,replayable) SELECT id,'other',1,0 FROM tasks")
        with terminal(), patch("builtins.input", side_effect=AssertionError), self.assertRaises(PermissionError):
            scout.resume_network(self.task)
        self.assertFalse(self.fake.calls)

    def test_approved_before_close_cannot_prompt_again(self):
        self.pause()
        self.sql("INSERT INTO operator_decisions(project,version,task_id,attempt,operator_hash,decision) "
                 "SELECT project,version,id,1,'prior','approved' FROM tasks")
        with terminal(), patch("builtins.input", side_effect=AssertionError), self.assertRaises(ValueError):
            scout.resume_network(self.task)
        self.assertFalse(self.fake.calls)

    def test_network_module_entry_point(self):
        # Exercise the GUI's python -m path, not just the imported function.
        import runpy
        import warnings
        self.pause()
        with terminal("REJECT"), patch("sys.argv", ["scout_ui", "--network", self.task]), \
                warnings.catch_warnings(), self.assertRaises(SystemExit):
            warnings.filterwarnings("ignore", message=".*scout_ui.*found in sys.modules", category=RuntimeWarning)
            runpy.run_module("mas.tasks.scout_ui", run_name="__main__", alter_sys=True)
        self.assertFalse(self.fake.calls)
        self.assertEqual(self.item().state, "Reddedildi")
        self.assertEqual(self.sql("SELECT decision FROM operator_decisions"), [("rejected",)])
