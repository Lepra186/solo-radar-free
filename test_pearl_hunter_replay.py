import unittest
from pearl_hunter_replay import compare,replay

def rows(n):
    return [dict(start=i*60,end=(i+1)*60,observed_at=i*60,verified=True,
                 unit="MAC/s",network_macs=1e18,blocks_per_day=500,
                 daily_micro=86400000) for i in range(n)]

class ReplayTests(unittest.TestCase):
    def test_constant_efficiency_no_adaptive_edge(self):
        r=compare(rows(3000),389e12)
        self.assertEqual(r["adaptive"]["spent_micro"],0)
        self.assertGreater(r["fixed"]["spent_micro"],0)
        self.assertLessEqual(r["fixed"]["spent_fraction"],.1)
    def test_better_windows_within_budget(self):
        data=rows(300)
        for row in data[180:]:
            row["network_macs"]=5e17
        r=replay(data,389e12,"adaptive")
        self.assertGreater(r["spent_micro"],0)
        self.assertLessEqual(r["spent_fraction"],.1)
        self.assertGreater(r["expected_blocks"],0)
    def test_no_future_or_unverified_observation(self):
        data=rows(300)
        for row in data[180:]:
            row["network_macs"]=5e17
            row["observed_at"]=row["end"]
        self.assertEqual(replay(data,389e12,"adaptive")["spent_micro"],0)
        for row in data:
            row["verified"]=False
        self.assertEqual(replay(data,389e12,"fixed")["spent_micro"],0)
    def test_no_lookahead(self):
        data=rows(300)
        prefix=replay(data[:180],389e12,"adaptive")
        self.assertEqual(prefix["spent_micro"],0)
        for row in data[180:]:
            row["network_macs"]=5e17
        self.assertEqual(replay(data[:180],389e12,"adaptive"),prefix)
    def test_overlap(self):
        data=rows(3)
        data[1]["start"]=0
        with self.assertRaises(ValueError):
            replay(data,389e12,"fixed")
