import unittest
from pearl_hunter_matched import replay, BUDGET


def series(days=4, change=False):
    rows=[]
    for i in range(days*96):
        # Alternating high/low opportunity; high persists into the next two hours.
        factor=2 if change and ((i+1)//8)%2 else 1
        rows.append((i*900,i*900,480_000_000,0.004*factor))
    return rows


class MatchedTests(unittest.TestCase):
    def test_constant_no_selected(self):
        r=replay(series())
        self.assertEqual(r['selected_complete'],0)
        self.assertEqual(r['matched_sessions'],0)
        self.assertFalse(r['switching_allowed'])
    def test_equal_cost_and_effect(self):
        r=replay(series(6,True))
        self.assertGreaterEqual(r['matched_sessions'],10)
        self.assertEqual(r['matched_cost_atoms'],r['matched_sessions']*BUDGET)
        self.assertGreater(r['efficiency_ratio'],1)
        self.assertEqual(r['status'],'exploratory_comparison')
    def test_warmup(self):
        self.assertEqual(replay(series(1,True))['matched_sessions'],0)
    def test_gap_not_filled(self):
        rows=series(6,True)
        del rows[104]
        r=replay(rows)
        self.assertGreater(r['selected_missing']+r['ordinary_missing'],0)
        self.assertEqual(r['status'],'insufficient_or_incomplete')
    def test_capped(self):
        rows=[(b,t,10_000_000,e) for b,t,d,e in series(3,True)]
        r=replay(rows)
        self.assertGreater(r['selected_capped']+r['ordinary_capped'],0)
        self.assertEqual(r['matched_sessions'],0)
    def test_invalid_and_duplicate(self):
        for rows in ([(0,0,0,1)],[(0,0,1,float('nan'))],[(0,0,1,1)]*2):
            with self.assertRaises(ValueError): replay(rows)
    def test_overhead_charged(self):
        r=replay(series(4,True))
        self.assertGreater(r['matched_sessions'],0)
        self.assertLess(r['selected_expected_blocks']/r['matched_sessions'],0.008*1800/86400)
