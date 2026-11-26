import unittest
from pearl_hunter_readiness import summarize

class ReadinessTests(unittest.TestCase):
    def test_fresh_still_blocked(self):
        r=summarize({'timestamp':990,'reason':'insufficient_verified_sources','rig':{}},(990000,123),{'status':'monitoring','active_config':'POOL'},1000)
        self.assertEqual(r['indicative_reserve_prl'],'0.00000012')
        self.assertIn('network_consensus_unverified',r['blockers'])
        self.assertFalse(r['switching_allowed'])
    def test_stale_income_not_displayed_as_current(self):
        r=summarize(None,(800000,1000),{},1000)
        self.assertIsNone(r['indicative_reserve_prl'])
        self.assertIn('earnings_snapshot_stale_or_missing',r['blockers'])
    def test_no_input(self):
        r=summarize(None,None,{},1000)
        self.assertEqual(r['signal'],'POOL')
        self.assertFalse(r['live'])
        self.assertFalse(r['local_pool_ok'])
