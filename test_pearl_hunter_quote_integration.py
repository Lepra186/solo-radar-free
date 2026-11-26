import tempfile
import unittest
from pathlib import Path
from pearl_hunter_monitor import cycle

class QuoteIntegrationTests(unittest.TestCase):
    def test_quote_is_advisory(self):
        def fetch(name):
            if name != 'Peryn':
                raise TimeoutError()
            return dict(v=1,coin='PRL',network='mainnet',algorithm='pearlhash',
                        unit='MAC/s',updatedAt='1970-01-01T00:16:40Z',
                        networkStats=dict(height=100,hashrate=1e20),
                        fees={'fpps':{'open':True,'prlPerPhDay':'10'}})
        with tempfile.TemporaryDirectory() as d:
            r=cycle(Path(d)/'db',fetch,lambda:1000,rig_macs=388e12)
        q=r['sources'][-1]['indicative_quote']
        self.assertFalse(q['budget_eligible'])
        self.assertEqual(r['signal'],'POOL')
        self.assertFalse(r['live'])

    def test_bad_quote_does_not_discard_network_point(self):
        def fetch(name):
            if name != 'Peryn':
                raise TimeoutError()
            return dict(v=1,coin='PRL',network='mainnet',algorithm='pearlhash',
                        unit='MAC/s',updatedAt='1970-01-01T00:16:40Z',
                        networkStats=dict(height=100,hashrate=1e20))
        with tempfile.TemporaryDirectory() as d:
            r=cycle(Path(d)/'db',fetch,lambda:1000,rig_macs=388e12)
        self.assertEqual(r['sources'][-1]['status'],'validated_point')
        self.assertEqual(r['sources'][-1]['quote_status'],'unavailable')
