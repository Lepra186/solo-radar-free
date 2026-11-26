import unittest
from pearl_hunter_session import estimate

class SessionTests(unittest.TestCase):
    def test_minimum_includes_both_switches(self):
        r=estimate(1800,86400)
        self.assertEqual(r['window_seconds'],1800)
        self.assertEqual(r['productive_seconds'],1620)
        self.assertEqual(r['cost_atoms'],1800)
        self.assertFalse(r['switching_allowed'])
    def test_insufficient_reserve(self):
        self.assertEqual(estimate(1799,86400)['window_seconds'],0)
    def test_two_hour_cap(self):
        r=estimate(90000,86400)
        self.assertEqual(r['window_seconds'],7200)
        self.assertEqual(r['cost_atoms'],7200)
    def test_integer_rounding_never_exceeds_reserve(self):
        for reserve in range(2000,2020):
            r=estimate(reserve,86501)
            self.assertLessEqual(r['cost_atoms'],reserve)
    def test_bad_inputs(self):
        for args in ((1,0,90),(-1,2,90),(True,2,90),(1,2,0)):
            with self.assertRaises(ValueError): estimate(*args)
