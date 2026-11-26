import unittest
from pearl_hunter_crosscheck import compare


class CrosscheckTests(unittest.TestCase):
    def setUp(self):
        self.p=dict(coin='PRL',network='mainnet',algorithm='pearlhash',unit='MAC/s',updatedAt='1970-01-01T00:16:40Z',networkStats=dict(height=100,hashrate=1e20,difficulty=6e7))
        self.c=dict(blockHeight=100,networkHashPs=1.01e20,difficulty=6e7)
    def test_close_is_not_verified(self):
        r=compare(self.p,self.c,1010,1009)
        self.assertEqual(r['status'],'numerically_close')
        self.assertEqual(r['same_height_difficulty_ratio'],1)
        self.assertFalse(r['eligible'])
        self.assertFalse(r['units_verified'])
    def test_mismatch(self):
        for changes in (dict(blockHeight=105),dict(networkHashPs=2e20),dict(difficulty=8e7)):
            self.assertEqual(compare(self.p,dict(self.c,**changes),1010,1009)['status'],'disagreement')
    def test_age_and_future(self):
        for now,received in ((1121,1120),(999,999),(1010,1011),(1010,889)):
            self.assertEqual(compare(self.p,self.c,now,received)['status'],'unavailable')
    def test_invalid_and_height_difference(self):
        self.assertEqual(compare(self.p,dict(self.c,networkHashPs=True),1010,1009)['status'],'unavailable')
        self.assertIsNone(compare(self.p,dict(self.c,blockHeight=101),1010,1009)['same_height_difficulty_ratio'])
