import tempfile
import unittest
from pearl_hunter_engine import Observation, consensus, tick

class EngineTests(unittest.TestCase):
    def samples(self, t):
        return [Observation("a",t,1e18,1440),Observation("b",t,1.1e18,1400)]

    def test_consensus(self):
        self.assertEqual(consensus(self.samples(100),100),(1.1e18,1400))
        for samples in ([Observation("a",100,1e18,1440)]*2,
                        self.samples(100),
                        [Observation("a",300,1e18,1440,"TH/s"),Observation("b",300,1e18,1440)],
                        [Observation("a",300,1e18,1440),Observation("b",300,2e18,1440)]):
            with self.assertRaises(ValueError):
                consensus(samples,300)

    def test_budget_and_candidate(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(9):
                t=1000+i*60
                result=tick(d,t,t+60,self.samples(t+60),389e12,86400000,True,[])
                self.assertEqual(result["mode"],"POOL")
            t=1540
            result=tick(d,t,t+60,self.samples(t+60),389e12,86400000,True,[1e-12]*60)
            # Conservative per-interval rounding leaves a small shortfall.
            self.assertEqual(result["mode"],"POOL")
            t+=60
            result=tick(d,t,t+60,self.samples(t+60),389e12,86400000,True,[1e-12]*60)
            self.assertEqual(result["mode"],"SIMULATED_SOLO")
            self.assertFalse(result["live"])

    def test_stale_and_unverified(self):
        with tempfile.TemporaryDirectory() as d:
            r=tick(d,1000,1060,self.samples(100),389e12,86400000,False,[1e-12]*60)
            self.assertEqual(r["available_micro"],0)
            self.assertFalse(r["candidate"])

if __name__ == "__main__":
    unittest.main()
