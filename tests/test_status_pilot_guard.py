import unittest, tempfile
from pathlib import Path
from status_pilot_guard import PilotBudget, PilotStop
G = 'a' * 64
class TestPilot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'trial.db'
        self.guard = PilotBudget.initialize(self.path, '1', '1', [G])
    def test_overspend_is_denied_before_reservation(self):
        self.guard.reserve(G, 3_000_000)
        with self.assertRaises(PilotStop): self.guard.reserve(G, 1)
    def test_unconfirmed_reservation_survives_reopen(self):
        self.guard.reserve(G, 2_900_000)
        with self.assertRaises(PilotStop): PilotBudget(self.path,'1','1').reserve(G,100_001)
    def test_reconciled_usage_frees_only_known_difference(self):
        rid = self.guard.reserve(G, 2_900_000)
        self.guard.reconcile(rid, 100_000)
        with self.assertRaises(PilotStop): self.guard.reconcile(rid, 0)
        self.guard.reserve(G, 2_900_000)
    def test_missing_usage_closes_pilot(self):
        rid = self.guard.reserve(G, 500)
        with self.assertRaises(PilotStop): self.guard.reconcile(rid, None)
        with self.assertRaises(PilotStop): self.guard.reserve(G, 1)
    def test_attempt_replays_or_wrong_run_are_denied(self):
        with self.assertRaises(PilotStop): PilotBudget.initialize(self.path,'2','1',[G])
        with self.assertRaises(PilotStop): PilotBudget(self.path,'1','2')
        with self.assertRaises(PilotStop): PilotBudget(self.path,'2','1').reserve(G,1)
    def test_allowlist_and_max_count(self):
        with self.assertRaises(PilotStop): self.guard.reserve('b'*64,1)
        too_many=[f'{i:064x}' for i in range(101)]
        with self.assertRaises(PilotStop): PilotBudget.initialize(self.path.with_suffix('.other'),'1','1',too_many)
    def test_missing_ledger_never_creates_implicit_budget(self):
        with self.assertRaises(PilotStop): PilotBudget(self.path.with_suffix('.bogus'),'1','1').reserve(G,1)


class TestResponseHook(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        import os
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        prior = Path.cwd()
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir, prior)
        self.guard = PilotBudget.initialize('pilot.db', '123', '1', [G])
        env = patch.dict(os.environ, {'NEWS_NOW_PILOT_REQUIRED':'1', 'OPENAI_API_KEY':'fake-for-mock'})
        env.start()
        self.addCleanup(env.stop)

    def test_bound_request_settles_without_ordinary_ledger(self):
        import io, json
        from unittest.mock import patch
        from ai_cost_control import response
        reply = {'status':'completed','usage':{'input_tokens':100,'output_tokens':10},
                 'output':[{'content':[{'type':'output_text','text':'{}'}]}]}
        with patch('urllib.request.urlopen',return_value=io.StringIO(json.dumps(reply))) as send:
            self.assertEqual(response('test',pilot=self.guard,group_id=G), reply)
        self.assertEqual(send.call_count,1)
        self.assertFalse(Path('ai_budget.json').exists())

    def test_no_dispatch_on_block_or_missing_binding(self):
        from unittest.mock import patch
        from ai_cost_control import BudgetExceeded, response
        self.guard.reserve(G,3_000_000)
        with patch('urllib.request.urlopen') as send:
            with self.assertRaises(BudgetExceeded): response('test')
            with self.assertRaises(PilotStop): response('test',pilot=self.guard,group_id=G)
            send.assert_not_called()
