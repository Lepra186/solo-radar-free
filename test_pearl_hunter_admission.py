import unittest
from pearl_hunter_admission import assess

class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.d=dict(live=False,signal='POOL',switching_allowed=False,timestamp=1000,
                    local_pool_ok=True,blockers=['network_unverified'],strategy={'status':'history_warmup'})
        self.c=dict(live=False,signal='POOL',switching_allowed=False,estimated_daily_upper_atoms=437346508,
                    remaining_atoms=128824,evidence_fresh=True,proposed_window_seconds=0)
    def test_current_example(self):
        r=assess(self.d,self.c,1000)
        self.assertEqual(r['minimum_atoms'],9111386)
        self.assertEqual(r['missing_atoms'],8982562)
        self.assertIn('history_warmup',r['conditions'])
        self.assertFalse(r['switching_allowed'])
    def test_stale(self):
        self.assertEqual(assess(self.d,self.c,1121)['conditions'],['stale_observation'])
    def test_unsafe(self):
        self.c['live']=True
        self.assertEqual(assess(self.d,self.c,1000)['conditions'],['invalid_observation'])
    def test_never_authorizes(self):
        self.d.update(blockers=[],strategy=dict(status='indicative_comparison',indicative_opportunity=True,operationally_fresh=True),
                      strategy_validation=dict(status='indicative_comparison',selected_outcomes=30,ordinary_outcomes=30,next_bucket_ratio=1.5))
        self.c.update(remaining_atoms=10000000,proposed_window_seconds=1800)
        r=assess(self.d,self.c,1000)
        self.assertEqual(r['conditions'],['matched_cost_validation_missing','live_admission_not_implemented'])
        self.assertFalse(r['switching_allowed'])
    def test_missing_data(self):
        del self.c['remaining_atoms']
        self.assertIn('candidate_cap_unavailable',assess(self.d,self.c,1000)['conditions'])
