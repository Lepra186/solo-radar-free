import tempfile
import unittest
from pathlib import Path
from pearl_hunter_strategy_history import observe

class HistoryTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.path=Path(d.name)/'history.db'
        self.now=1000000
    def run_at(self, stamp, rate=400e12, daily=400000000, fresh=True):
        n=dict(live=False,sources=[dict(source='Peryn',eligible=True,unit='MAC/s',provider_timestamp=stamp,network_rate=1e20,blocks_per_day=440)])
        e=dict(live=False,operationally_fresh=fresh,daily_atoms=daily,account_rate_macs=rate)
        return observe(self.path,n,e,stamp)
    def test_warmup_and_probability(self):
        r=self.run_at(self.now)
        self.assertEqual(r['status'],'history_warmup')
        self.assertGreater(r['probability_2h'],r['probability_30m'])
        self.assertFalse(r['candidate'])
    def test_distinct_buckets_and_prior_baseline(self):
        self.run_at(self.now)
        self.assertEqual(self.run_at(self.now+1)['history_samples'],0)
        for i in range(1,49): self.run_at(self.now+i*1800)
        r=self.run_at(self.now+49*1800, daily=300000000)
        self.assertEqual(r['history_samples'],49)
        self.assertTrue(r['indicative_opportunity'])
        self.assertFalse(r['switching_allowed'])
        self.assertFalse(r['candidate'])
    def test_constant_no_advantage(self):
        for i in range(49): self.run_at(self.now+i*1800)
        r=self.run_at(self.now+49*1800)
        self.assertFalse(r['indicative_opportunity'])
    def test_stale_and_reversed(self):
        self.assertEqual(self.run_at(self.now,fresh=False)['status'],'missing_comparable_data')
        self.run_at(self.now)
        self.assertEqual(self.run_at(self.now-1)['status'],'clock_or_source_reversed')
    def test_expiry(self):
        self.run_at(self.now)
        self.assertEqual(self.run_at(self.now+604801)['history_samples'],0)
