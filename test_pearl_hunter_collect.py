import tempfile
import unittest
from pathlib import Path
from pearl_hunter_sources import Point
from pearl_hunter_collect import record

class CollectorTests(unittest.TestCase):
    def test_restart_and_rate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"history.sqlite"
            self.assertIsNone(record(p,Point("Peryn",1000,100,1e18),1000))
            self.assertEqual(record(p,Point("Peryn",4600,120,1e18),4600).blocks_per_day,480)
    def test_duplicate_and_stale(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"history.sqlite"
            record(p,Point("Peryn",1000,100,1e18),1000)
            record(p,Point("Peryn",1000,100,1e18),1000)
            with self.assertRaises(ValueError):
                record(p,Point("Peryn",1000,101,1e18),1000)
            with self.assertRaises(ValueError):
                record(p,Point("Peryn",1000,100,1e18),1121)
    def test_regression(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"history.sqlite"
            record(p,Point("Peryn",1000,100,1e18),1000)
            record(p,Point("Peryn",3000,120,1e18),3000)
            self.assertIsNone(record(p,Point("Peryn",4600,119,1e18),4600))
