import tempfile
import unittest
from pathlib import Path
from pearl_hunter_account_evidence import observe

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.path=Path(d.name)/'e.db'
    def sample(self,t,amount,identity='rig',ok=True,stamp=None,account='a'):
        return observe(self.path,account,identity,t*1000 if stamp is None else stamp,amount,t,ok)
    def test_no_retroactive_and_credit(self):
        self.assertEqual(self.sample(1000,100000)['observed_gross_atoms'],0)
        r=self.sample(1060,100100)
        self.assertEqual(r['indicative_10pct_atoms'],10)
        self.assertFalse(r['budget_eligible'])
    def test_restart_and_gap(self):
        self.sample(1000,100)
        self.assertEqual(self.sample(1060,200,'new')['observed_delta_atoms'],0)
        self.assertEqual(self.sample(1300,300,'new')['observed_delta_atoms'],0)
    def test_invalid_duplicate_breaks_chain(self):
        self.sample(1000,100)
        self.sample(1060,100,ok=False,stamp=1000000)
        self.sample(1120,100,stamp=1000000)
        self.assertEqual(self.sample(1180,200)['observed_delta_atoms'],0)
    def test_future_and_stale(self):
        self.assertFalse(self.sample(1000,100,stamp=1001000)['evidence_qualified'])
        self.assertFalse(self.sample(2000,200,stamp=1100000)['evidence_qualified'])
    def test_account_isolation_and_expiry(self):
        self.sample(1000,100); self.sample(1060,200)
        self.assertEqual(self.sample(1120,300,account='b')['observed_gross_atoms'],0)
        self.assertEqual(self.sample(605861,400)['observed_gross_atoms'],0)
    def test_decreasing_total_rejected(self):
        self.sample(1000,100)
        with self.assertRaises(ValueError): self.sample(1060,99)
