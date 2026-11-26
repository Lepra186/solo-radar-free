import tempfile
import unittest
from pathlib import Path
from pearl_hunter_hybrid_bridge import claim, remaining

BOOT='12345678-1234-1234-1234-123456789abc'
PLAN='a'*64
NOW=864000
MONO=1000

class BridgeTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.path=Path(d.name)/'hybrid-execution.sqlite3'
        safe=dict(live=False,signal='POOL',switching_allowed=False)
        self.d=dict(safe,timestamp=NOW,local_pool_ok=True,estimated_daily_atoms=500000000,
                    history_regime='legacy',history_regime_status='fork_height_not_configured',
                    blockers=['network_unverified','rig_units_unverified','budget_unverified'])
        self.r=dict(safe,status='observed',timestamp=NOW,supervisor=self.d,account_evidence=dict(safe,evidence_qualified=True))
    def get(self, draw=lambda n:0):
        return claim(self.path,self.r,NOW,MONO,BOOT,PLAN,draw)
    def test_reserve_and_no_duplicate(self):
        r=self.get(); p=r['permit']
        self.assertEqual(r['reserved_seconds'],4320)
        self.assertEqual(remaining(p,BOOT,PLAN,MONO),4140)
        self.assertEqual(remaining(p,BOOT,PLAN,MONO+60),4140)
        self.assertEqual(remaining(p,BOOT,PLAN,MONO+61),0)
        self.assertIsNone(self.get()['permit'])
    def test_deadline_and_no_extension(self):
        p=self.get()['permit']
        self.assertEqual(remaining(p,BOOT,PLAN,p['hard_stop']-1,entry=False),1)
        self.assertEqual(remaining(p,BOOT,PLAN,p['hard_stop'],entry=False),0)
        self.assertEqual(remaining(dict(p,hard_stop=p['hard_stop']+1),BOOT,PLAN,MONO),0)
    def test_identity_and_time(self):
        p=self.get()['permit']
        for boot,plan,mono in ((BOOT,'b'*64,MONO),('bad',PLAN,MONO),(BOOT,PLAN,MONO-1)):
            self.assertEqual(remaining(p,boot,plan,mono),0)
    def test_not_shadow_database(self):
        with self.assertRaises(ValueError): claim(self.path.with_name('hybrid-shadow.sqlite3'),self.r,NOW,MONO,BOOT,PLAN)
        self.assertFalse(self.path.exists())
    def test_account_stale_or_fork(self):
        self.r['account_evidence']['evidence_qualified']=False
        self.assertIsNone(self.get()['permit'])
        self.r['account_evidence']['evidence_qualified']=True
        self.d['history_regime_status']='fork_adapter_not_accepted'
        self.assertIsNone(self.get()['permit'])
        self.assertFalse(self.path.exists())
    def test_unverified_units_do_not_enable_analytical(self):
        self.d['strategy']=dict(indicative_opportunity=True,operationally_fresh=True)
        self.d['matched_replay']=dict(status='exploratory_comparison',efficiency_ratio=1.4)
        self.assertEqual(self.get(lambda n:1000)['reason'],'waiting_random')
    def test_stale_report_and_unknown_blocker(self):
        self.r['timestamp']=NOW-121
        self.assertIsNone(self.get()['permit'])
        self.r['timestamp']=NOW; self.d['blockers'].append('unexpected')
        self.assertIsNone(self.get()['permit'])
        self.assertFalse(self.path.exists())
