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
            history=[(i,1e-12) for i in range(60)]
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

    def test_virtual_switch_and_expiry(self):
        from pearl_hunter_plan import Lease
        lease=Lease(600,660,60000,True)
        self.assertEqual(plan(600,State(1,600,True,True),1,2,lease,True,60000)["action"],"PROPOSE_SOLO")
        self.assertEqual(plan(660,State(2,660,True,True),1,2,lease,True,60000)["action"],"PROPOSE_POOL")
        self.assertEqual(plan(610,State(2,610,True,True),1,2,lease,True,60000,True)["action"],"PROPOSE_POOL")
        self.assertEqual(plan(610,State(2,610,False,True),1,2,lease,True,60000)["action"],"PROPOSE_POOL")

    def test_seven_day_credit_expiry(self):
        from pearl_hunter_budget import Ledger, TTL
        ledger=Ledger()
        ledger.record_pool(0,60,86400000,True)
        self.assertGreater(ledger.available(60+TTL-1),0)
        self.assertEqual(ledger.available(60+TTL),0)
        self.assertFalse(ledger.reserve_solo(60+TTL,120+TTL,86400000))

    def test_invalid_ledger_schema_fails_closed(self):
        for raw in ('{}','[]','null','{"version":1}',
                    '{"version":true,"last_end":0,"credits":[],"spent":0}',
                    '{"version":1,"last_end":0,"credits":{},"spent":0}'):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as d:
                path=Path(d,"ledger.json")
                path.write_text(raw)
                r=run_interval(d,Interval(0,60,388e12,86400000,True,60),[],[])
                self.assertEqual(r["reason"],"invalid_interval_or_ledger_unavailable")
                self.assertEqual(r["signal"],"POOL")
                self.assertFalse(r["live"])
                self.assertEqual(path.read_text(),raw)

    def test_downtime_earns_no_credit(self):
        with tempfile.TemporaryDirectory() as d:
            first=run_interval(d,Interval(0,60,388e12,86400000,True,60),[],[])
            outage=run_interval(d,Interval(3600,3660,388e12,86400000,False,3660),[],[])
            self.assertEqual(outage["available_micro"],first["available_micro"])
            resumed=run_interval(d,Interval(3660,3720,388e12,86400000,True,3720),[],[])
            self.assertEqual(resumed["available_micro"],2*first["available_micro"])
