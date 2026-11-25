import unittest
import tempfile
from pathlib import Path
from pearl_hunter_store import shadow_interval, transaction

class StoreTests(unittest.TestCase):
    def test_restart_and_spend(self):
        with tempfile.TemporaryDirectory() as d:
            for t in range(0,600,60):
                shadow_interval(d,t,t+60,86400000,False,True)
            r=shadow_interval(d,600,660,86400000,True,True)
            self.assertEqual(r["mode"],"SIMULATED_SOLO")
            self.assertEqual(r["spent_micro"],60000)
            self.assertFalse(r["live"])
            with self.assertRaises(ValueError):
                shadow_interval(d,600,660,86400000,True,True)
    def test_no_credit_without_telemetry(self):
        with tempfile.TemporaryDirectory() as d:
            r=shadow_interval(d,0,60,86400000,True,False)
            self.assertEqual(r["available_micro"],0)
            self.assertEqual(r["mode"],"POOL")
    def test_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ledger.json"
            p.write_text("broken")
            with self.assertRaises(ValueError):
                shadow_interval(d,0,60,1,False,True)
            self.assertEqual(p.read_text(),"broken")
    def test_lock_and_rollback(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(RuntimeError):
                with transaction(d) as ledger:
                    ledger.record_pool(0,60,86400000,True)
                    with self.assertRaises(BlockingIOError):
                        with transaction(d): pass
                    raise RuntimeError("abort")
            with transaction(d) as ledger:
                self.assertEqual(ledger.last_end,0)
