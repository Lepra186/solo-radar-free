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
