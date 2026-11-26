import sqlite3
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_prl_ledger import cycle, TTL

ACCOUNT='a'*64
NOW=1000000

class ShadowPRLTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.path=Path(t.name)/'earnings.sqlite3'
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE earnings (account TEXT PRIMARY KEY, ts INTEGER, total INTEGER, baseline INTEGER)')
            db.execute('CREATE TABLE earnings_events (account TEXT, start_ts INTEGER, end_ts INTEGER, delta INTEGER, PRIMARY KEY(account,end_ts))')
            db.execute('INSERT INTO earnings VALUES (?,?,?,?)',(ACCOUNT,NOW*1000,18000,0))
            db.execute('INSERT INTO earnings_events VALUES (?,?,?,?)',(ACCOUNT,(NOW-60)*1000,NOW*1000,18000))
    def fresh(self, now):
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE earnings SET ts=?',(now*1000,))
    def test_observe_no_spending(self):
        r=cycle(self.path,ACCOUNT,NOW)
        self.assertEqual(r['remaining_shadow_atoms'],1800)
        self.assertFalse(r['switching_allowed'])
        self.assertEqual(r['spent_shadow_atoms'],0)
    def test_reserve_once_and_persist(self):
        r=cycle(self.path,ACCOUNT,NOW,86400,True)
        self.assertEqual(r['cost_atoms'],1800)
        self.assertEqual(r['remaining_shadow_atoms'],0)
        self.assertEqual(cycle(self.path,ACCOUNT,NOW,86400,True)['reason'],'reservation_active')
        self.fresh(NOW+1800)
        self.assertEqual(cycle(self.path,ACCOUNT,NOW+1800,86400,True)['reason'],'insufficient_reserve')
    def test_stale_blocks(self):
        self.assertEqual(cycle(self.path,ACCOUNT,NOW+121,86400,True)['reason'],'stale_income')
    def test_credit_expires_before_session_end(self):
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE earnings_events SET start_ts=?',((NOW-TTL+1)*1000,))
        self.assertEqual(cycle(self.path,ACCOUNT,NOW,86400,True)['credit_atoms'],0)
    def test_clock_reversal(self):
        cycle(self.path,ACCOUNT,NOW,86400,True)
        with self.assertRaises(ValueError): cycle(self.path,ACCOUNT,NOW-1)
    def test_account_isolation(self):
        self.assertEqual(cycle(self.path,'b'*64,NOW,86400,True)['reason'],'stale_income')
    def test_charge_expires_conservatively(self):
        cycle(self.path,ACCOUNT,NOW,86400,True)
        self.assertEqual(cycle(self.path,ACCOUNT,NOW+TTL+1799)['spent_shadow_atoms'],1800)
        self.assertEqual(cycle(self.path,ACCOUNT,NOW+TTL+1800)['spent_shadow_atoms'],0)
