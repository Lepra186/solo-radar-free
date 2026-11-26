import unittest
from pearl_hunter_local_launcher import build, EXE, from_running
from pearl_hunter_local_profiles import make_solo, POOL

RAW=b'--algo=pearl --wallet=prl1'+b'a'*40+b'.archi --pool='+POOL+b' --mclk 405\n'

class LaunchTests(unittest.TestCase):
    def test_default_pool(self):
        a,b=build(RAW,RAW,make_solo(RAW),1234,'/tmp/log')
        self.assertEqual(a,b)
        self.assertEqual(a[0],EXE)
    def test_candidate_only_changes_two(self):
        a,b=build(RAW,RAW,make_solo(RAW),1234,'/tmp/log',True)
        self.assertEqual(sum(x!=y for x,y in zip(a,b)),2)
        self.assertEqual(a[-2:],b[-2:])
    def test_drift(self):
        with self.assertRaises(ValueError): build(RAW+b' ',RAW,make_solo(RAW),1234,'/tmp/log',True)
    def test_bad_options(self):
        for port,log in ((True,'/tmp/log'),(0,'/tmp/log'),(1234,'relative'),(1234,'/tmp/a\nb')):
            with self.assertRaises(ValueError): build(RAW,RAW,make_solo(RAW),port,log)
        raw=RAW+b' --api-port=22'
        with self.assertRaises(ValueError): build(raw,raw,make_solo(raw),1234,'/tmp/log')
    def test_running_suffix_and_drift(self):
        args=RAW.decode().split()+['--api-port=1234','--log-file=/tmp/real.log']
        a,b=from_running(RAW,RAW,make_solo(RAW),args)
        self.assertEqual(a[1:],args)
        self.assertEqual(a[-2:],b[-2:])
        with self.assertRaises(ValueError): from_running(RAW,RAW,make_solo(RAW),args[1:])
