import unittest
from dataclasses import asdict
from pearl_hunter_budget import Ledger, TTL, block_probability, blocks_per_micro

class BudgetTests(unittest.TestCase):
    def test_exact_limit(self):
        l=Ledger()
        for t in range(0,540,60):
            l.record_pool(t,t+60,86400000,True)
        self.assertEqual(l.available(540),59994)
        self.assertFalse(l.reserve_solo(540,600,86400000))
        self.assertTrue(l.reserve_solo(540,599,86400000))
        self.assertFalse(l.reserve_solo(600,660,86400000))
        self.assertEqual(l.spent,59000)
    def test_gap_unverified_overlap(self):
        l=Ledger()
        l.record_pool(1000,1060,86400000,False)
        self.assertEqual(l.available(1060),0)
        with self.assertRaises(ValueError): l.record_pool(1059,1100,1,True)
        with self.assertRaises(ValueError): l.record_pool(1060,2000,1,True)
    def test_expiry_and_restart(self):
        l=Ledger()
        l.record_pool(0,60,86400000,True)
        l=Ledger(**asdict(l))
        self.assertGreater(l.available(TTL+59),0)
        self.assertEqual(l.available(TTL+60),0)
        self.assertFalse(l.reserve_solo(TTL+59,TTL+60,1))
    def test_variable_rates_and_rounding(self):
        l=Ledger()
        l.record_pool(0,60,86400000,True)
        self.assertFalse(l.reserve_solo(60,120,86400000))
        self.assertTrue(l.reserve_solo(60,61,1))
        self.assertEqual(l.spent,1)
    def test_invalid(self):
        l=Ledger()
        for v in [-1,float("nan"),True]:
            with self.assertRaises(ValueError): l.record_pool(0,60,v,True)
    def test_probability(self):
        self.assertAlmostEqual(block_probability(389e12,90e18,450,86400),0.00194311,places=7)
        self.assertEqual(block_probability(1,10,1,0),0)
        self.assertAlmostEqual(blocks_per_micro(1,10,10,100),.01)
        with self.assertRaises(ValueError): block_probability(10,1,1,1)
if __name__=="__main__": unittest.main()
