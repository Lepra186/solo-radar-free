import tempfile
import unittest
from pathlib import Path
from pearl_hunter_supervisor import combine
from pearl_hunter_hybrid import for_hybrid, step, DAY, HALF, MAX, MIN
from pearl_hunter_hybrid_bridge import claim

NOW=10*DAY
BOOT='12345678-1234-1234-1234-123456789abc'
PLAN='a'*64'

class ForecastTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.path=Path(d.name)/'hybrid-execution.sqlite3'
        self.safe=dict(live=False,signal='POOL',switching_allowed=False)
        self.e=dict(live=False,operationally_fresh=False,daily_atoms=500000000,
                    quote_timestamp=NOW-30,wallet_timestamp=NOW-300,journal_timestamp=NOW-300)
        self.g=dict(live=False,status='monitoring',active_config='POOL',checked_at=NOW-5)
        self.l=dict(live=False,operationally_fresh=False,remaining_shadow_atoms=0)
    def decision(self):
        d=combine({},self.e,self.l,self.g,NOW)
        d.update(history_regime='legacy',history_regime_status='fork_height_not_configured')
        return d
    def report(self,d):
        return dict(self.safe,status='observed',timestamp=NOW,supervisor=d,
                    account_evidence=dict(self.safe,evidence_qualified=True))
    def get(self,d):
        return claim(self.path,self.report(d),NOW,1000,BOOT,PLAN,lambda n:0)
    def test_delayed_accounting_allows_random_only(self):
        d=self.decision()
        self.assertIn('income_stale_or_missing',d['blockers'])
        d.update(strategy=dict(indicative_opportunity=True,operationally_fresh=True),
                 matched_replay=dict(status='exploratory_comparison',efficiency_ratio=2))
        out=for_hybrid(d,NOW)
        self.assertNotIn('income_stale_or_missing',out['blockers'])
        self.assertIn('income_stale_or_missing',d['blockers'])
        self.assertEqual(out['strategy'],{})
        r=self.get(d)
        self.assertEqual(r['reason'],'random')
        self.assertFalse(r['switching_allowed'])
    def test_stale_quote_wallet_journal_or_guard(self):
        for key,age in [('quote_timestamp',121),('wallet_timestamp',601),('journal_timestamp',601),('guard_timestamp',121)]:
            d=self.decision(); d['hybrid_forecast'][key]=NOW-age
            self.assertIsNone(self.get(d)['permit'])
        self.assertFalse(self.path.exists())
    def test_missing_future_or_inconsistent(self):
        for key,value in [('quote_timestamp',None),('wallet_timestamp',NOW+1),('daily_atoms',1),('journal_timestamp',NOW-100)]:
            d=self.decision(); d['hybrid_forecast'][key]=value
            self.assertIsNone(self.get(d)['permit'])
    def test_other_blockers_still_block(self):
        d=self.decision(); d['blockers'].append('unexpected')
        self.assertIsNone(self.get(d)['permit'])
        d=self.decision(); d['local_pool_ok']=False
        self.assertIsNone(self.get(d)['permit'])
    def test_late_existing_slot_shortens(self):
        d=dict(self.safe,timestamp=NOW,local_pool_ok=True,blockers=[],estimated_daily_atoms=500000000)
        t=NOW+HALF-MAX
        d['timestamp']=t-100
        r=step(self.path,d,t-100,lambda n:100)
        self.assertEqual(r['reason'],'waiting_random')
        d['timestamp']=t+300
        r=step(self.path,d,t+300)
        self.assertTrue(r['virtual_start'])
        self.assertEqual(r['window_seconds'],MAX-300)
        self.assertEqual(r['virtual_end'],NOW+HALF)
    def test_late_existing_slot_below_minimum(self):
        d=dict(self.safe,timestamp=NOW,local_pool_ok=True,blockers=[],estimated_daily_atoms=500000000)
        step(self.path,d,NOW,lambda n:1)
        t=NOW+HALF-MIN+1; d['timestamp']=t
        r=step(self.path,d,t)
        self.assertEqual(r['reason'],'slot_too_late')
        self.assertFalse(r['virtual_start'])
