import tempfile
import unittest
from pearl_hunter_runtime import Interval,run_interval
from pearl_hunter_engine import Observation
class RuntimeTests(unittest.TestCase):
    def test_restart_and_future_observations(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(10):
                r=run_interval(d,Interval(i*60,(i+1)*60,1e12,86400000,True,(i+1)*60),[],[])
            self.assertGreater(r["available_micro"],0)
            samples=[Observation(s,660,1e15,1000) for s in ("a","b")]
            r=run_interval(d,Interval(600,660,1e12,86400000,True,660),samples,[(t,1e-12) for t in range(60)])
            self.assertEqual(r["mode"],"POOL")
            self.assertEqual(r["spent_micro"],0)
            samples=[Observation(s,660,1e15,1000) for s in ("a","b")]
            r=run_interval(d,Interval(660,720,1e12,86400000,True,720),samples,[(t,1e-12) for t in range(60)])
            self.assertEqual(r["mode"],"SIMULATED_SOLO")
            self.assertEqual(r["signal"],"POOL")
            self.assertFalse(r["live"])
    def test_overlap_and_stale_telemetry(self):
        with tempfile.TemporaryDirectory() as d:
            r=run_interval(d,Interval(100,160,1e12,86400000,True,99),[],[])
            self.assertEqual(r["available_micro"],0)
            r=run_interval(d,Interval(100,160,1e12,86400000,True,160),[],[])
            self.assertEqual(r["reason"],"invalid_interval_or_ledger_unavailable")

    def test_future_and_duplicate_baseline(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(10):
                run_interval(d,Interval(i*60,(i+1)*60,1e12,86400000,True,(i+1)*60),[],[])
            samples=[Observation(s,600,1e15,1000) for s in ("a","b")]
            r=run_interval(d,Interval(600,660,1e12,86400000,True,660),samples,[(599,1e-12)]*60+[(t,1e-12) for t in range(600,660)])
            self.assertEqual(r["mode"],"POOL")
            self.assertFalse(r["candidate"])
    def test_mid_interval_telemetry_no_credit(self):
        with tempfile.TemporaryDirectory() as d:
            r=run_interval(d,Interval(100,160,1e12,86400000,True,130),[],[])
            self.assertEqual(r["available_micro"],0)
