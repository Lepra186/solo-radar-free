import unittest
from pearl_hunter_live_economics import economics, chain_probe

class LiveEconomicsTests(unittest.TestCase):
    def setUp(self):
        self.wallet=dict(v=1,network='mainnet',unit='MAC/s',address='test',
                         updatedAt='1970-01-01T00:16:40Z',workersOnline=1,workersOffline=0,
                         hashrate1h=400e12,hashrate24h=350e12,
                         balance=dict(paidPrl='20.00000000',owedPrl='0.50000000'))
        self.pool=dict(v=1,coin='PRL',network='mainnet',algorithm='pearlhash',unit='MAC/s',
                       updatedAt='1970-01-01T00:16:40Z',fees={'fpps':{'open':True,'prlPerPhDay':'10'}})
        self.income=(1000000,2050000000,100000000)
    def test_actual_pool_units_and_quote(self):
        r=economics(self.wallet,'test',self.pool,self.income,1001)
        self.assertEqual(r['daily_atoms'],400000000)
        self.assertEqual(r['reserve_atoms'],10000000)
        self.assertEqual(r['window_seconds'],2160)
        self.assertFalse(r['switching_allowed'])
        self.assertFalse(r['budget_eligible'])
    def test_outdated_journal(self):
        with self.assertRaises(ValueError):
            economics(self.wallet,'test',self.pool,(1000000,1,100000000),1001)
    def test_other_worker(self):
        self.wallet['workersOnline']=2
        with self.assertRaises(ValueError): economics(self.wallet,'test',self.pool,self.income,1001)
    def test_chain_never_eligible(self):
        r=chain_probe(dict(blockHeight=148616,networkHashPs=1e20))
        self.assertFalse(r['eligible'])
        self.assertFalse(r['units_verified'])
        with self.assertRaises(ValueError): chain_probe(dict(blockHeight=True,networkHashPs=1e20))

    def test_delayed_accounting_stays_advisory(self):
        self.pool['updatedAt']='1970-01-01T00:21:00Z'
        r=economics(self.wallet,'test',self.pool,self.income,1261)
        self.assertEqual(r['wallet_age_seconds'],261)
        self.assertFalse(r['operationally_fresh'])
        self.assertFalse(r['switching_allowed'])
        self.assertFalse(r['budget_eligible'])
        self.assertFalse(r['live'])

    def test_accounting_expiry_and_future(self):
        self.pool['updatedAt']='1970-01-01T00:26:41Z'
        with self.assertRaises(ValueError):
            economics(self.wallet,'test',self.pool,self.income,1601)
        with self.assertRaises(ValueError):
            economics(self.wallet,'test',self.pool,self.income,999)
