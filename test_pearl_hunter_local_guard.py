import unittest
from pearl_hunter_local_guard import check


def state(*args):
    return dict(live=False, switching_allowed=False, profiles_match=True,
                active_config='POOL', reported_pool_arguments_match=True)


def rig():
    return dict(live=False, signal='POOL', algorithm='pearlhash',
                observed_at=990, total_ths=389.63)


class LocalGuardTests(unittest.TestCase):
    def test_healthy(self):
        r = check('profiles', state, rig, lambda: 1000)
        self.assertEqual(r['status'], 'monitoring')
        self.assertFalse(r['switching_allowed'])
        self.assertFalse(r['live'])

    def test_wrong_pool_blocks(self):
        r = check('profiles', lambda *a: dict(state(), active_config='SOLO',
                  reported_pool_arguments_match=False), rig, lambda: 1000)
        self.assertEqual(r['status'], 'blocked')
        self.assertEqual(r['reason'], 'pool_configuration_or_process_mismatch')

    def test_stale_or_future_blocks(self):
        for stamp in (879, 1001):
            r = check('profiles', state, lambda: dict(rig(), observed_at=stamp), lambda: 1000)
            self.assertEqual(r['reason'], 'invalid_or_stale_telemetry')
            self.assertFalse(r['switching_allowed'])

    def test_read_failure_sanitized(self):
        def broken(*args):
            raise OSError('secret')
        r = check('profiles', broken, rig, lambda: 1000)
        self.assertEqual(r['reason'], 'read_failed')
        self.assertNotIn('secret', str(r))
