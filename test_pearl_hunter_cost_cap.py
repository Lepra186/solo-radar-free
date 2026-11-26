import sqlite3
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_cost_cap import evaluate

NOW=1000000

class CostCapTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.path=Path(d.name)/'e.db'
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE evidence_head(account TEXT, stamp INTEGER, seen INTEGER, ok INTEGER)')
            db.execute('CREATE TABLE evidence_credit(account TEXT, start INTEGER, end INTEGER, delta INTEGER)')
            db.execute('INSERT INTO evidence_head VALUES (?,?,?,?)',('a',NOW*1000,NOW,1))
            db.execute('INSERT INTO evidence_credit VALUES (?,?,?,?)',('a',(NOW-60)*1000,NOW*1000,90000))
    def check(self, **kw):
        return evaluate(self.path,'a',NOW,86400,**kw)
    def test_readonly_and_margin(self):
        r=self.check()
        self.assertEqual(r['cap_atoms'],9000)
        self.assertEqual(r['proposed_window_seconds'],7200)
        self.assertEqual(r['cost_atoms'],9000)
        self.assertEqual(r['productive_seconds'],7020)
        self.assertFalse(r['budget_eligible'])
        with sqlite3.connect(self.path) as db:
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='candidate_costs'").fetchone())
    def test_atomic_reserve_and_no_repeat(self):
        r=self.check(reserve=True)
        self.assertTrue(r['candidate_reserved'])
        self.assertEqual(r['remaining_atoms'],0)
        self.assertEqual(self.check(reserve=True)['reason'],'reservation_active')
    def test_stale_and_isolation(self):
        self.assertEqual(evaluate(self.path,'a',NOW+121,86400,reserve=True)['proposed_window_seconds'],0)
        self.assertEqual(evaluate(self.path,'b',NOW,86400)['cap_atoms'],0)
    def test_credit_expiry_before_end(self):
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE evidence_credit SET start=?',((NOW-604800+7199)*1000,))
        self.assertEqual(self.check()['cap_atoms'],0)
    def test_rounding_and_minimum(self):
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE evidence_credit SET delta=22509')
        r=evaluate(self.path,'a',NOW,86401)
        self.assertLessEqual(r['cost_atoms'],r['cap_atoms'])
        self.assertEqual(r['proposed_window_seconds'],0)
    def test_clock_reverse_after_reservation(self):
        self.check(reserve=True)
        with self.assertRaises(ValueError): evaluate(self.path,'a',NOW-1,86400)
