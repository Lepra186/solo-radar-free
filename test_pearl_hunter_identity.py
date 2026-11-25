import unittest
from pearl_hunter_identity import diagnostic
class IdentityTests(unittest.TestCase):
    def test_whitelist(self):
        x=diagnostic("Peryn",{"coin":"PRL","unit":"MAC/s","wallet":"secret","networkStats":{"height":1,"hashrate":2,"secret":"secret"}})
        self.assertEqual(x["network_rate"],2)
        self.assertNotIn("secret",str(x))
    def test_two_miners_nodes(self):
        x=diagnostic("2Miners SOLO",{"now":1,"nodes":[{"height":2,"difficulty":3,"lastBeat":4,"ip":"secret"}]})
        self.assertEqual(x["nodes"],[{"height":2,"difficulty":3,"lastBeat":4}])
