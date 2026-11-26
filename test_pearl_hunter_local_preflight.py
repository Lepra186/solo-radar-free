import tempfile
import unittest
from pathlib import Path
from pearl_hunter_local_profiles import make_solo, POOL
from pearl_hunter_local_preflight import inspect

RAW=b'--algo=pearl --wallet=prl1'+b'a'*40+b'.archi --pool='+POOL+b' --mclk 405\n'

class LocalPreflightTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.source=self.root/'live.conf'
        self.source.write_bytes(RAW)
        self.profiles=self.root/'profiles'
        self.profiles.mkdir()
        (self.profiles/'pool.conf').write_bytes(RAW)
        (self.profiles/'solo.conf').write_bytes(make_solo(RAW))
        self.proc=self.root/'proc'
        self.proc.mkdir()

    def process(self,pid,raw):
        d=self.proc/str(pid); d.mkdir()
        (d/'comm').write_text('onezerominer\n')
        (d/'cmdline').write_bytes(b'\x00'.join([b'./onezerominer']+raw.split()+[b'--api-port=1234',b'--log-file=miner.log'])+b'\x00')

    def inspect(self):
        return inspect(self.source,self.profiles,self.proc)

    def test_matching_pool(self):
        self.process(1,RAW)
        r=self.inspect()
        self.assertTrue(r['reported_pool_arguments_match'])
        self.assertFalse(r['switching_allowed'])
        self.assertEqual(self.source.read_bytes(),RAW)
        self.assertNotIn('prl1',str(r))

    def test_other_process_prevents_match(self):
        self.process(1,RAW)
        self.process(2,make_solo(RAW))
        self.assertFalse(self.inspect()['reported_pool_arguments_match'])

    def test_config_drift(self):
        self.process(1,RAW)
        self.source.write_bytes(RAW.replace(b'405',b'810'))
        self.assertEqual(self.inspect()['active_config'],'UNKNOWN')

    def test_corrupt_profile(self):
        (self.profiles/'solo.conf').write_bytes(RAW)
        with self.assertRaises(ValueError): self.inspect()
