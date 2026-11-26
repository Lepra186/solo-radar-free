import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pearl_hunter_share_guard import ShareGuard,read_shares,UNIT

class ShareGuardTests(unittest.TestCase):
    def test_no_shares_expires(self):
        g=ShareGuard(100,lambda *a:[])
        self.assertTrue(g.check(279)); self.assertFalse(g.check(280)); self.assertFalse(g.check(281))
    def test_share_extends_deadline(self):
        g=ShareGuard(100,lambda *a:[200])
        self.assertTrue(g.check(201)); self.assertTrue(g.check(379)); self.assertFalse(g.check(380))
    def test_old_or_future_share_ignored(self):
        g=ShareGuard(100,lambda *a:[99,1000])
        self.assertFalse(g.check(280)); self.assertIsNone(g.last)
    def test_journal_failure_does_not_extend(self):
        def fail(*a): raise OSError()
        g=ShareGuard(100,fail)
        self.assertTrue(g.check(100)); self.assertFalse(g.check(280))
    def test_only_current_invocation_accepted(self):
        inv='a'*32
        base={'_SYSTEMD_INVOCATION_ID':inv,'_SYSTEMD_UNIT':UNIT,'__MONOTONIC_TIMESTAMP':'150000000','MESSAGE':'09:38:05 [pearlhash] GPU 0 Share accepted (77 ms)'}
        rows=[base,dict(base,MESSAGE='GPU 0 Share rejected'),dict(base,_SYSTEMD_INVOCATION_ID='b'*32),dict(base,__MONOTONIC_TIMESTAMP='90000000'),dict(base,__MONOTONIC_TIMESTAMP='300000000')]
        with patch('pearl_hunter_share_guard.subprocess.run',side_effect=[SimpleNamespace(stdout=inv),SimpleNamespace(stdout='\n'.join(map(json.dumps,rows)))]) as run:
            self.assertEqual(read_shares(100,200),[150]); self.assertIn('_SYSTEMD_INVOCATION_ID='+inv,run.call_args.args[0])
    def test_poll_throttled(self):
        calls=[]
        g=ShareGuard(100,lambda *a: calls.append(a) or [])
        for t in range(100,130): g.check(t)
        self.assertEqual(len(calls),2)
