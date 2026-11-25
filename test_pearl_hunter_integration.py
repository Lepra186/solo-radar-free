import tempfile
import unittest
from pearl_hunter_engine import Observation,tick

class ShadowIntegrationTests(unittest.TestCase):
    def test_candidate_requires_accumulated_budget_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as d:
            def run(start,verified=True):
                end=start+60
                samples=[Observation(s,start,1e18,500) for s in ("a","b")]
                return tick(d,start,end,samples,1e14,77760000,verified,[1e-12]*60)
            first=run(1000)
            self.assertEqual(first["mode"],"POOL")
            for i in range(1,9):
                self.assertEqual(run(1000+i*60)["mode"],"POOL")
            self.assertEqual(run(1540)["mode"],"SIMULATED_SOLO")
            self.assertEqual(run(1600,False)["mode"],"POOL")
    def test_missing_sources_no_candidate(self):
        with tempfile.TemporaryDirectory() as d:
            r=tick(d,1000,1060,[],1e14,86400000,False,[])
            self.assertEqual(r["mode"],"POOL")
            self.assertEqual(r["available_micro"],0)
