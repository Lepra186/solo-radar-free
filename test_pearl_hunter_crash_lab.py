import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_crash_lab import identity, alive, recover, write, checked


class CrashLabTests(unittest.TestCase):
    def test_live_child_blocks_pool_and_dead_child_allows_pool(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'])
            try:
                start = identity(child.pid)[0]
                write(root, 'child.json', {'pid': child.pid, 'start': start})
                self.assertTrue(alive(child.pid, start))
                self.assertFalse(alive(child.pid, start+1))
                self.assertFalse(recover(root, runner=lambda *a, **k: self.fail('second process')))
            finally:
                child.terminate(); child.wait(timeout=5)
            self.assertTrue(recover(root))
            self.assertTrue(json.loads((root/'result.json').read_text())['pool_started'])

    def test_invalid_marker_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            write(root, 'child.json', {'pid': True, 'start': 1})
            with self.assertRaises(ValueError): recover(root)

    def test_real_paths_rejected(self):
        with self.assertRaises(ValueError): checked('/tmp')
