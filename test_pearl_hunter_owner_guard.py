import os
import subprocess
import sys
import time
import unittest
from pearl_hunter_owner_guard import run_owned

SLEEP = [sys.executable, '-c', 'import time; time.sleep(20)']

@unittest.skipUnless(hasattr(os, 'pidfd_open'), 'pidfd unavailable')
class OwnerGuardTests(unittest.TestCase):
    def test_owner_death_stops_child(self):
        owner = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(.3)'])
        fd = os.pidfd_open(owner.pid)
        children = []
        def launch(*a, **k):
            child = subprocess.Popen(*a, **k)
            children.append(child)
            return child
        try:
            self.assertEqual(run_owned(fd, SLEEP, 5, launch=launch), 'owner_gone')
            self.assertEqual(len(children), 1)
            self.assertIsNotNone(children[0].poll())
        finally:
            os.close(fd)
            owner.wait(timeout=5)

    def test_dead_owner_never_launches(self):
        owner = subprocess.Popen([sys.executable, '-c', 'pass'])
        fd = os.pidfd_open(owner.pid)
        try:
            owner.wait(timeout=5)
            self.assertEqual(run_owned(fd, SLEEP, 1, launch=lambda *a, **k:self.fail('launch')), 'owner_gone')
        finally:
            os.close(fd)

    def test_deadline_reaps_child(self):
        fd = os.pidfd_open(os.getpid())
        children = []
        def launch(*a, **k):
            child = subprocess.Popen(*a, **k)
            children.append(child)
            return child
        try:
            self.assertEqual(run_owned(fd, SLEEP, .15, launch=launch), 'deadline')
            self.assertIsNotNone(children[0].poll())
        finally:
            os.close(fd)

    def test_child_exit(self):
        fd = os.pidfd_open(os.getpid())
        try:
            self.assertEqual(run_owned(fd, [sys.executable,'-c','pass'], 3), 'child_exited')
        finally:
            os.close(fd)

    def test_invalid_duration(self):
        fd = os.pidfd_open(os.getpid())
        try:
            for seconds in (0, 7111, float('nan'), True):
                with self.assertRaises(ValueError): run_owned(fd, SLEEP, seconds)
        finally:
            os.close(fd)
