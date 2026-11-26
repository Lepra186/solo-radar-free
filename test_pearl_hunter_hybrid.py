import tempfile
import unittest
from pathlib import Path
from pearl_hunter_hybrid import step, HALF, DAY

class HybridTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.path=Path(d.name)/'hybrid.db'
        self.now=10*DAY
        self.d=dict(live=False,signal='POOL',switching_allowed=False,local_pool_ok=True,blockers=[],estimated_daily_atoms=500000000)
    def call(self, now=None, draw=lambda n:0):
        now=self.now if now is None else now
        return step(self.path,dict(self.d,timestamp=now),now,draw)
    def test_two_windows_and_cost(self):
        a=self.call(); b=self.call(self.now+HALF)
        self.assertEqual(a['window_seconds'],4320)
        self.assertEqual(a['productive_seconds'],4140)
        self.assertEqual(b['modeled_used_atoms'],50000000)
        self.assertEqual(b['rolling_charged_seconds'],8640)
        self.assertFalse(b['switching_allowed'])
    def test_restart_no_repeat(self):
        self.assertTrue(self.call()['virtual_start'])
        self.assertEqual(self.call(self.now+1)['reason'],'virtual_active')
        self.assertEqual(self.call(self.now+4320)['reason'],'slot_used')
    def test_random_persistent(self):
        a=self.call(draw=lambda n:1000)
        b=self.call(self.now+60)
        self.assertEqual(a['random_due'],b['random_due'])
        self.assertEqual(b['reason'],'waiting_random')
        self.assertEqual(self.call(self.now+1000)['reason'],'random')
    def test_analytical_only_after_comparison(self):
        self.d['strategy']=dict(indicative_opportunity=True,operationally_fresh=True)
        self.assertEqual(self.call(draw=lambda n:1000)['reason'],'waiting_random')
        self.d['matched_replay']=dict(status='exploratory_comparison',efficiency_ratio=1.2)
        self.assertEqual(self.call(self.now+1)['reason'],'analytical')
    def test_rolling_cap(self):
        self.call(self.now+1000); self.call(self.now+HALF+1000)
        self.assertEqual(self.call(self.now+DAY)['reason'],'daily_or_rolling_limit')
    def test_stale_or_unsafe(self):
        self.d['blockers']=['income_stale_or_missing']
        self.assertEqual(self.call()['reason'],'inputs_unconfirmed')
        self.assertFalse(self.path.exists())
    def test_rate_increase_shrinks_window(self):
        self.call(); self.d['estimated_daily_atoms']=1000000000
        self.assertEqual(self.call(self.now+HALF)['window_seconds'],2160)
    def test_clock_reverse(self):
        self.call(self.now+1)
        self.assertEqual(self.call()['reason'],'clock_reversed')
    def test_no_late_start(self):
        self.assertEqual(self.call(self.now+HALF-100)['reason'],'slot_too_late')
