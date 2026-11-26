import fcntl
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_daemon import observe


def safe(*args):
    return dict(live=False, signal='POOL', status='ok')


class DaemonTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)

    def test_order_and_safe_output(self):
        calls = []
        def collect(name):
            def run(*args):
                calls.append(name)
                return safe()
            return run
        r = observe(self.root, None, collect('n'), collect('e'), collect('s'))
        self.assertEqual(calls, ['n', 'e', 's'])
        self.assertFalse(r['switching_allowed'])
        self.assertEqual(r['status'], 'observed')

    def test_failure_isolated_and_sanitized(self):
        def bad(*args):
            raise OSError('private data')
        r = observe(self.root, None, bad, safe, safe)
        self.assertEqual(r['network_status'], 'OSError')
        self.assertEqual(r['earnings_status'], 'ok')
        self.assertNotIn('private data', str(r))

    def test_unsafe_supervisor(self):
        r = observe(self.root, None, safe, safe, lambda *a: dict(live=False, signal='SOLO'))
        self.assertEqual(r['supervisor']['error'], 'ValueError')
        self.assertEqual(r['signal'], 'POOL')

    def test_lock(self):
        with (self.root/'shadow-cycle.lock').open('a') as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            r = observe(self.root, None, safe, safe, safe)
            self.assertEqual(r['status'], 'busy')
