import unittest
from pearl_hunter_supervisor import combine

class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.n=dict(live=False,timestamp=990,reason='insufficient_verified_sources',rig={})
        self.e=dict(live=False,operationally_fresh=True,budget_eligible=False,daily_atoms=86400)
        self.l=dict(live=False,operationally_fresh=True,remaining_shadow_atoms=1800)
        self.g=dict(live=False,status='monitoring',active_config='POOL',checked_at=999)
    def run_check(self):
        return combine(self.n,self.e,self.l,self.g,1000)
    def test_uses_remaining_not_original_credit(self):
        self.l['credit_atoms']=100000
        self.l['remaining_shadow_atoms']=1799
        r=self.run_check()
        self.assertEqual(r['indicative_window_seconds'],0)
        self.assertIn('insufficient_indicative_reserve',r['blockers'])
    def test_window_never_authorizes(self):
        r=self.run_check()
        self.assertEqual(r['indicative_window_seconds'],1800)
        self.assertFalse(r['switching_allowed'])
        self.assertFalse(r['virtual_reservation_made'])
        self.assertIn('network_unverified',r['blockers'])
    def test_future_or_stale_local(self):
        for stamp in (1001,879):
            self.g['checked_at']=stamp
            self.assertFalse(self.run_check()['local_pool_ok'])
    def test_missing_inputs(self):
        r=combine(None,None,None,None,1000)
        self.assertEqual(r['signal'],'POOL')
        self.assertIsNone(r['indicative_window_seconds'])
        self.assertIn('income_stale_or_missing',r['blockers'])
    def test_live_payload_rejected(self):
        self.e['live']=True
        self.assertIsNone(self.run_check()['estimated_daily_atoms'])
