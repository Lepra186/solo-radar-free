import tempfile
import unittest
from pathlib import Path
from pearl_hunter_hybrid import step, DAY, HALF
from pearl_hunter_hybrid_bridge import claim, remaining

class ManualWindowTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.path=Path(d.name)/'hybrid-execution.sqlite3'
        self.now=10*DAY
        self.d=dict(live=False,signal='POOL',switching_allowed=False,local_pool_ok=True,blockers=[],estimated_daily_atoms=500000000)
    def call(self,window=None,offset=0,draw=lambda n:1000):
        now=self.now+offset
        return step(self.path,dict(self.d,timestamp=now),now,draw,manual_window=window)
    def test_manual_overrides_wait_and_charges_same_slot(self):
        self.assertEqual(self.call()['reason'],'waiting_random')
        r=self.call(1980,offset=1)
        self.assertEqual(r['reason'],'manual')
        self.assertEqual(r['productive_seconds'],1800)
        self.assertEqual(r['modeled_used_atoms'],11458334)
        self.assertEqual(self.call(offset=2000)['reason'],'slot_used')
    def test_hour_and_second_half(self):
        self.assertEqual(self.call(3780)['productive_seconds'],3600)
        r=self.call(3780,offset=HALF)
        self.assertEqual(r['rolling_charged_seconds'],7560)
        self.assertLessEqual(r['modeled_used_atoms'],50000000)
    def test_invalid_duration(self):
        for value in (True,1800,7200,1980.0):
            self.assertEqual(self.call(value)['reason'],'invalid_manual_window')
        self.assertFalse(self.path.exists())
    def test_income_change_refuses_oversized_window(self):
        self.call(1980)
        self.d['estimated_daily_atoms']=1000000000
        self.assertEqual(self.call(3780,offset=HALF)['reason'],'manual_budget_unavailable')
    def test_no_late_or_stale(self):
        self.assertEqual(self.call(3780,offset=HALF-100)['reason'],'slot_too_late')
        self.d['blockers']=['income_stale_or_missing']
        self.assertEqual(self.call(1980)['reason'],'inputs_unconfirmed')
    def test_bridge_reserves_manual_but_no_live_flag(self):
        safe=dict(live=False,signal='POOL',switching_allowed=False)
        d=dict(self.d,timestamp=self.now,history_regime='legacy',history_regime_status='fork_height_not_configured')
        report=dict(safe,status='observed',timestamp=self.now,supervisor=d,account_evidence=dict(safe,evidence_qualified=True))
        boot='12345678-1234-1234-1234-123456789abc'; plan='a'*64
        r=claim(self.path,report,self.now,1000,boot,plan,manual_window=1980)
        self.assertEqual(r['reason'],'manual')
        self.assertFalse(r['switching_allowed'])
        self.assertEqual(remaining(r['permit'],boot,plan,1000),1800)
