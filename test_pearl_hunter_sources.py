import unittest
from pearl_hunter_sources import Point, peryn_point, observation

class SourceTests(unittest.TestCase):
    def payload(self):
        return dict(v=1,coin="PRL",network="mainnet",algorithm="pearlhash",
                    unit="MAC/s",updatedAt="2026-11-25T00:00:00Z",
                    networkStats=dict(height=148000,hashrate=9e19))
    def test_valid(self):
        p=peryn_point(self.payload(),1795564800)
        self.assertEqual(p.network_macs,9e19)
    def test_bad_units(self):
        d=self.payload()
        d["unit"]="TH/s"
        with self.assertRaises(ValueError):
            peryn_point(d,1795564800)
    def test_stale(self):
        with self.assertRaises(ValueError):
            peryn_point(self.payload(),1795564921)
    def test_chain_rate(self):
        p=Point("Peryn",3600,148020,9e19)
        self.assertEqual(observation(p,Point("Peryn",0,148000,9e19)).blocks_per_day,480)
    def test_reorg_and_short_window(self):
        p=Point("Peryn",3600,148020,9e19)
        for q in [Point("Peryn",0,148021,9e19),Point("Peryn",3500,148019,9e19),Point("other",0,148000,9e19)]:
            with self.assertRaises(ValueError):
                observation(p,q)
