"""Virtual rig acceptance tests; no network, credentials or HiveOS writes."""
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_runtime import Interval, run_interval
from pearl_hunter_engine import Observation
from pearl_hunter_plan import State, plan

class VirtualRigTests(unittest.TestCase):
    def test_day_budget_and_restart(self):
        with tempfile.TemporaryDirectory() as d:
            history=[(i,1e-15) for i in range(60)]
            solo=0
            for i in range(1440):
                start=3600+i*60
                samples=[Observation(s,start,1e20,1440) for s in ("a","b")]
                r=run_interval(d,Interval(start,start+60,388e12,86400000,True,start+60),samples,history)
                self.assertIn(r["mode"],("POOL","SIMULATED_SOLO"))
                self.assertFalse(r["live"])
                self.assertEqual(r["signal"],"POOL")
                solo+=r["mode"]=="SIMULATED_SOLO"
                self.assertLessEqual(solo*10,i+1)
            self.assertGreater(solo,0)
            self.assertEqual(r["spent_micro"],solo*60000)
    def test_outage_corruption_and_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(10):
                run_interval(d,Interval(i*60,(i+1)*60,388e12,86400000,True,(i+1)*60),[],[])
            r=run_interval(d,Interval(600,660,388e12,86400000,False,660),[],[])
            self.assertEqual(r["mode"],"POOL")
            self.assertEqual(r["spent_micro"],0)
            Path(d,"ledger.json").write_text("broken")
            r=run_interval(d,Interval(660,720,388e12,86400000,True,720),[],[])
            self.assertEqual(r["signal"],"POOL")
            self.assertFalse(r["live"])
            self.assertEqual(plan(720,State(2,600,False,False),1,2)["action"],"PROPOSE_POOL")
