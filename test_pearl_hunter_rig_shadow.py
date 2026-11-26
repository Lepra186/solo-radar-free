import tempfile
import unittest
from pathlib import Path
from pearl_hunter_archive import read
from pearl_hunter_rig_shadow import step

def network(path):
    return dict(mode='SHADOW',live=False,signal='POOL',timestamp=1000,sources=[])

def rig():
    return dict(live=False,signal='POOL',observed_at=990,algorithm='pearlhash',
                gpu_ths=[194.65,195.09],total_ths=389.74,passwd='secret')

class RigShadowTests(unittest.TestCase):
    def test_archive_and_no_secret(self):
        with tempfile.TemporaryDirectory() as d:
            r=step(d,network,rig)
            self.assertEqual(r['rig']['total_ths'],389.74)
            self.assertFalse(r['solo_eligible'])
            self.assertFalse(r['budget_eligible'])
            self.assertNotIn('secret',str(r))
            self.assertEqual(read(Path(d)/'rig_snapshots.sqlite3'),[r])
    def test_telemetry_failure_preserves_network(self):
        def missing():
            raise OSError('secret')
        with tempfile.TemporaryDirectory() as d:
            r=step(d,network,missing)
            self.assertEqual(r['rig']['status'],'unavailable')
            self.assertEqual(r['signal'],'POOL')
            self.assertNotIn('secret',str(r))
    def test_stale_snapshot_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            r=step(d,network,lambda:dict(rig(),observed_at=879))
            self.assertEqual(r['rig']['status'],'unavailable')
    def test_unsafe_network_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            r=step(d,lambda p:dict(network(p),live=True),rig)
            self.assertIn('error',r)
            self.assertFalse(r['live'])
            self.assertFalse((Path(d)/'rig_snapshots.sqlite3').exists())
