import sqlite3
import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from pearl_hunter_ticket import issue, consume
from pearl_hunter_cost_cap import evaluate

ACCOUNT='a'*64
PLAN='b'*64
BOOT='12345678-1234-1234-1234-123456789abc'
NOW=1000000

class TicketTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.path=Path(d.name)/'lab.sqlite3'
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE evidence_head(account TEXT, stamp INTEGER, seen INTEGER, ok INTEGER)')
            db.execute('CREATE TABLE evidence_credit(account TEXT, start INTEGER, end INTEGER, delta INTEGER)')
            db.execute('INSERT INTO evidence_head VALUES (?,?,?,?)',(ACCOUNT,NOW*1000,NOW,1))
            db.execute('INSERT INTO evidence_credit VALUES (?,?,?,?)',(ACCOUNT,(NOW-60)*1000,NOW*1000,90000))
    def make(self):
        return issue(self.path,ACCOUNT,BOOT,PLAN,NOW,86400)
    def use(self,t,now=NOW,plan=PLAN,boot=BOOT):
        return consume(self.path,t,ACCOUNT,boot,plan,now)
    def test_ticket_and_cost_atomic(self):
        r=self.make()
        self.assertEqual(r['cost_atoms'],9000)
        self.assertFalse(r['switching_allowed'])
        self.assertIsNone(self.make()['ticket'])
        v=self.use(r['ticket'],NOW+30)
        self.assertTrue(v['accepted'])
        self.assertFalse(v['switching_allowed'])
        self.assertEqual(v['productive_seconds'],6990)
        self.assertFalse(self.use(r['ticket'])['accepted'])
    def test_rollback_on_insert_failure(self):
        def fail(*args): raise RuntimeError('failure')
        with self.assertRaises(RuntimeError):
            evaluate(self.path,ACCOUNT,NOW,86400,reserve=True,on_reserve=fail)
        self.assertEqual(evaluate(self.path,ACCOUNT,NOW,86400)['charged_atoms'],0)
        self.assertIsNotNone(self.make()['ticket'])
    def test_wrong_plan_consumes(self):
        t=self.make()['ticket']
        self.assertFalse(self.use(t,plan='c'*64)['accepted'])
        self.assertFalse(self.use(t)['accepted'])
    def test_expired_consumes(self):
        t=self.make()['ticket']
        self.assertFalse(self.use(t,NOW+61)['accepted'])
        self.assertFalse(self.use(t)['accepted'])
    def test_wrong_boot(self):
        t=self.make()['ticket']
        self.assertFalse(self.use(t,boot='0'*36)['accepted'])
    def test_deleted_reservation_blocks(self):
        t=self.make()['ticket']
        with sqlite3.connect(self.path) as db: db.execute('DELETE FROM candidate_costs')
        self.assertFalse(self.use(t)['accepted'])
    def test_concurrent_issue_and_consume(self):
        with ThreadPoolExecutor(2) as pool:
            results=list(pool.map(lambda _:self.make(),range(2)))
            tokens=[r['ticket'] for r in results if r['ticket']]
            self.assertEqual(len(tokens),1)
            used=list(pool.map(lambda _:self.use(tokens[0]),range(2)))
            self.assertEqual(sum(r['accepted'] for r in used),1)
    def test_stale_or_insufficient(self):
        self.assertIsNone(issue(self.path,ACCOUNT,BOOT,PLAN,NOW+121,86400)['ticket'])
        with sqlite3.connect(self.path) as db: db.execute('UPDATE evidence_credit SET delta=1')
        self.assertIsNone(self.make()['ticket'])
