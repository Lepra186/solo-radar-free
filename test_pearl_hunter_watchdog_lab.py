import tempfile
import unittest
from pathlib import Path
from pearl_hunter_watchdog_lab import initialize, recover, state, marker, POOL, SOLO, checked_root


class WatchdogLabTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.root=Path(d.name); initialize(self.root,100)

    def test_deadline_and_restore(self):
        self.assertEqual(recover(self.root,5_000_000_099),'not_due')
        self.assertEqual((self.root/'active.conf').read_bytes(),SOLO)
        self.assertEqual(recover(self.root,5_000_000_100),'pool_restored')
        self.assertEqual(state(self.root)[1],'POOL')
        self.assertEqual(state(self.root)[0]['state'],'blocked')

    def test_crash_after_latch(self):
        marker(self.root,'blocked',5_000_000_100)
        self.assertEqual(recover(self.root,101),'pool_restored')
        self.assertEqual(recover(self.root,102),'pool_restored')
        self.assertEqual((self.root/'active.conf').read_bytes(),POOL)

    def test_unknown_untouched(self):
        (self.root/'active.conf').write_bytes(b'other')
        with self.assertRaises(ValueError): recover(self.root,9_000_000_000)
        self.assertEqual((self.root/'active.conf').read_bytes(),b'other')

    def test_real_path_rejected(self):
        with self.assertRaises(ValueError): checked_root('/hive/miners/custom/onezerominer')

    def test_corrupt_marker(self):
        (self.root/'guard.json').write_bytes(b'{}')
        with self.assertRaises(ValueError): recover(self.root,9_000_000_000)
