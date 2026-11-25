import unittest
from pearl_hunter_audit import audit
class AuditTests(unittest.TestCase):
    def test_duplicate_and_stale_not_consensus(self):
        s=dict(source="Peryn",eligible=True,unit="MAC/s",provider_timestamp=100)
        rows=[dict(timestamp=100,sources=[s,s],reason="consensus_ready_but_rig_and_income_unverified"),
              dict(timestamp=300,sources=[s])]
        r=audit(rows)
        self.assertEqual(r["eligible_counts"],{"Peryn":1})
        self.assertEqual(r["consensus_snapshots"],0)
        self.assertEqual(r["gaps"],1)
        self.assertFalse(r["replay_ready"])
    def test_reverse_time(self):
        with self.assertRaises(ValueError):
            audit([dict(timestamp=2),dict(timestamp=1)])
