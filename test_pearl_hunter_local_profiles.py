import tempfile
import unittest
from pathlib import Path
from pearl_hunter_local_profiles import make_solo, stage, POOL, SOLO

RAW = b'--algo=pearl  --wallet=prl1'+b'a'*40+b'.archi\t--pool=stratum+tcp://'+POOL+b' --pass x --mclk 405\n'

class LocalProfilesTests(unittest.TestCase):
    def test_exact_changes(self):
        self.assertEqual(make_solo(RAW),RAW.replace(POOL,SOLO).replace(b'--wallet=prl1',b'--wallet=solo:prl1'))
    def test_duplicate_and_wrong_pool(self):
        for bad in (RAW+b' --pool=other',RAW.replace(POOL,b'other'),RAW+b' --wallet=other',RAW.replace(b'--wallet=prl1',b'--wallet=solo:prl1')):
            with self.assertRaises(ValueError): make_solo(bad)
    def test_stage_unchanged_and_private(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'live.conf'; p.write_bytes(RAW)
            r=stage(p,d); out=Path(r['directory'])
            self.assertEqual(p.read_bytes(),RAW)
            self.assertEqual((out/'pool.conf').read_bytes(),RAW)
            self.assertEqual((out/'solo.conf').read_bytes(),make_solo(RAW))
            self.assertEqual(out.stat().st_mode & 0o777,0o700)
            self.assertEqual((out/'pool.conf').stat().st_mode & 0o777,0o600)
            self.assertFalse(r['live'])
    def test_reject_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'live.conf'; p.write_bytes(RAW)
            link=Path(d)/'link'; link.symlink_to(p)
            with self.assertRaises(OSError): stage(link,d)
            self.assertEqual(p.read_bytes(),RAW)
