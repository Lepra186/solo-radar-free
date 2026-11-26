import sys
import time
import unittest
from pearl_hunter_child_executor import run_slot, group_exists
import subprocess

ARGS = [sys.executable, '-c', 'import time; time.sleep(20)']


class ChildExecutorTests(unittest.TestCase):
    def test_denied_never_launches(self):
        def fail(*a, **k):
            self.fail('unexpected process')
        self.assertEqual(run_slot(ARGS, ARGS, lambda: False, time.monotonic()+1, launch=fail),
                         ('POOL', 'authorization_missing'))

    def test_deadline_stops_actual_child(self):
        children = []
        def launch(*a, **k):
            child = subprocess.Popen(*a, **k)
            children.append(child)
            return child
        self.assertEqual(run_slot(ARGS, ARGS, lambda: True, time.monotonic()+0.2, launch=launch),
                         ('POOL', 'solo_deadline'))
        self.assertIsNotNone(children[0].poll())
        self.assertFalse(group_exists(children[0].pid))

    def test_lost_authorization_stops_child(self):
        calls = iter([True, False])
        self.assertEqual(run_slot(ARGS, ARGS, lambda: next(calls), time.monotonic()+2),
                         ('POOL', 'authorization_lost'))

    def test_failed_launch_falls_back(self):
        def fail(*a, **k):
            raise OSError('launch failure')
        self.assertEqual(run_slot(ARGS, ARGS, lambda: True, time.monotonic()+2, launch=fail),
                         ('POOL', 'solo_launch_failed'))

    def test_operator_stop(self):
        calls = iter([False, True])
        self.assertEqual(run_slot(ARGS, ARGS, lambda: True, time.monotonic()+2, stopped=lambda: next(calls)),
                         ('STOP', 'operator_stop'))

    def test_expired_deadline(self):
        self.assertEqual(run_slot(ARGS, ARGS, lambda: True, time.monotonic()-1),
                         ('POOL', 'invalid_deadline'))
