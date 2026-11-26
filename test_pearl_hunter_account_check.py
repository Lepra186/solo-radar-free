import unittest
from pearl_hunter_account_check import assess

class AccountTests(unittest.TestCase):
    def setUp(self):
        self.address='prl1example'
        self.args=['--pool=st-petersburg.pool.peryn.ai:3333','--wallet=prl1example.rig','--pass','x']
        self.data=dict(v=1,address=self.address,network='mainnet',unit='MAC/s',workersOnline=1,workersOffline=0,next=None,updatedAt='1970-01-01T00:16:40Z',workers=[dict(name='rig',online=True,lastShare='1970-01-01T00:16:40Z')])
    def test_current_attribution_not_budget(self):
        r=assess(self.args,self.address,self.data,1010)
        self.assertTrue(r['current_attribution_ok'])
        self.assertFalse(r['budget_eligible'])
    def test_wrong_password_or_duplicate(self):
        for args in (self.args[:-1]+['mode=pplns'],self.args+['--pass=x']):
            self.assertFalse(assess(args,self.address,self.data,1010)['current_attribution_ok'])
    def test_wrong_worker_and_paginated(self):
        for changes in (dict(workers=[dict(name='other',online=True)]),dict(next='page'),dict(workersOffline=1)):
            self.assertFalse(assess(self.args,self.address,dict(self.data,**changes),1010)['current_attribution_ok'])
    def test_stale_and_future(self):
        for now in (999,1121):
            self.assertFalse(assess(self.args,self.address,self.data,now)['current_attribution_ok'])
    def test_wrong_address_and_pool(self):
        self.assertFalse(assess(self.args,self.address,dict(self.data,address='other'),1010)['current_attribution_ok'])
        self.assertFalse(assess(self.args+['--pool=other'],self.address,self.data,1010)['current_attribution_ok'])
