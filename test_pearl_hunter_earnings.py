import tempfile
import unittest
from pathlib import Path
from pearl_hunter_earnings import record,parse

class EarningsTests(unittest.TestCase):
    def test_baseline_payout_and_new_earnings(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'db'
            self.assertEqual(record(p,'a',100,100000000)['delta_prl'],'0.00000000')
            self.assertEqual(record(p,'a',200,100000000)['delta_prl'],'0.00000000')
            self.assertEqual(record(p,'a',300,110000000)['since_baseline_prl'],'0.10000000')
            self.assertEqual(record(p,'a',300,110000000)['delta_prl'],'0.00000000')
            self.assertFalse(record(p,'a',400,120000000)['budget_eligible'])
            with self.assertRaises(ValueError): record(p,'a',500,110000000)
    def test_parse_excludes_pending(self):
        d=dict(v=1,network='mainnet',unit='MAC/s',address='test',
               updatedAt='1970-01-01T00:16:40Z',
               balance=dict(paidPrl='20.00000000',owedPrl='0.50000000',pendingPrl='2.00000000'))
        self.assertEqual(parse(d,'test',1001),(1000000,2050000000))
        for now in (999,1121):
            with self.assertRaises(ValueError): parse(d,'test',now)
        with self.assertRaises(ValueError): parse(d,'other',1001)
    def test_account_separation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'db'
            record(p,'a',100,100)
            self.assertEqual(record(p,'b',200,200)['since_baseline_prl'],'0.00000000')

    def test_curl_transport(self):
        from pearl_hunter_earnings import fetch
        from types import SimpleNamespace
        address='prl1'+'a'*40
        def runner(args,**kwargs):
            self.assertEqual(args[0],'/usr/bin/curl')
            self.assertEqual(args[-1],'https://app.peryn.ai/api/v1/miner/'+address)
            self.assertIn('--max-filesize',args)
            self.assertIn('Cache-Control: no-cache',args)
            self.assertNotIn('--location',args)
            self.assertTrue(kwargs['check'])
            self.assertEqual(kwargs['timeout'],25)
            self.assertNotIn('shell',kwargs)
            return SimpleNamespace(stdout=b'{"v":1}')
        self.assertEqual(fetch(address,runner),{'v':1})
        with self.assertRaises(ValueError): fetch('../other',runner)

    def test_transport_oversize(self):
        from pearl_hunter_earnings import fetch
        from types import SimpleNamespace
        with self.assertRaises(ValueError):
            fetch('prl1'+'a'*40,lambda *a,**k:SimpleNamespace(stdout=b'x'*2097153))

    def test_rolling_observation_and_expiry(self):
        from pearl_hunter_earnings import WINDOW_MS
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'db'
            self.assertEqual(record(p,'a',100,1000)['indicative_10pct_prl'],'0.00000000')
            r=record(p,'a',200,1119)
            self.assertEqual(r['observed_7d_prl'],'0.00000119')
            self.assertEqual(r['indicative_10pct_prl'],'0.00000011')
            self.assertEqual(record(p,'a',200,1119)['observed_7d_prl'],'0.00000119')
            self.assertEqual(record(p,'a',100+WINDOW_MS,1119)['observed_7d_prl'],'0.00000119')
            self.assertEqual(record(p,'a',101+WINDOW_MS,1119)['observed_7d_prl'],'0.00000000')

    def test_existing_database_no_retroactive_credit(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'db'
            with sqlite3.connect(p) as db:
                db.execute('CREATE TABLE earnings (account TEXT PRIMARY KEY, ts INTEGER, total INTEGER, baseline INTEGER)')
                db.execute('INSERT INTO earnings VALUES (?,?,?,?)',('a',100,2000,1000))
            r=record(p,'a',200,2100)
            self.assertEqual(r['since_baseline_prl'],'0.00001100')
            self.assertEqual(r['observed_7d_prl'],'0.00000100')

    def test_safe_reason(self):
        from pearl_hunter_earnings import safe_reason
        self.assertEqual(safe_reason(ValueError('stale or future snapshot')),'stale or future snapshot')
        self.assertEqual(safe_reason(ValueError('private data')),'ValueError')

    def test_snapshot_age_diagnostic(self):
        from pearl_hunter_earnings import SnapshotTimeError
        d=dict(v=1,network='mainnet',unit='MAC/s',address='test',
               updatedAt='1970-01-01T00:16:40Z',
               balance=dict(paidPrl='20.00000000',owedPrl='0.50000000'))
        for now,age in ((999,-1),(1121,121)):
            with self.assertRaises(SnapshotTimeError) as cm:
                parse(d,'test',now)
            self.assertEqual(cm.exception.age,age)
        self.assertEqual(parse(d,'test',1120),(1000000,2050000000))
        d['updatedAt']='1970-01-01T00:16:40'
        with self.assertRaises(SnapshotTimeError) as cm:
            parse(d,'test',1000)
        self.assertIsNone(cm.exception.age)

    def test_accounting_age_limit_does_not_change_default(self):
        d=dict(v=1,network='mainnet',unit='MAC/s',address='test',
               updatedAt='1970-01-01T00:16:40Z',
               balance=dict(paidPrl='20.00000000',owedPrl='0.50000000'))
        with self.assertRaises(ValueError): parse(d,'test',1300)
        self.assertEqual(parse(d,'test',1300,max_age=600),(1000000,2050000000))
        self.assertEqual(parse(d,'test',1600,max_age=600),(1000000,2050000000))
        for now in (999,1601):
            with self.assertRaises(ValueError): parse(d,'test',now,max_age=600)
        with self.assertRaises(ValueError): parse(d,'test',1000,max_age=601)
