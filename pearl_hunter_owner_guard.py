"""Candidate owner-bound process runner. No CLI; never installed automatically.
Run inside an exclusive systemd service with KillMode=control-group.
The unit manager must clean all descendants before the POOL handoff.
"""
import math
import os
import select
import subprocess
import time


def run_owned(owner_fd, args, seconds, *, launch=subprocess.Popen):
    if type(owner_fd) is not int or owner_fd < 0:
        raise ValueError('invalid owner fd')
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or not 0 < seconds <= 7110:
        raise ValueError('invalid duration')
    if not args:
        raise ValueError('empty command')
    # Caller must open pidfd and validate the owner's identity before invocation.
    poll = select.poll()
    poll.register(owner_fd, select.POLLIN | select.POLLHUP | select.POLLERR)
    if poll.poll(0):
        return 'owner_gone'
    deadline = time.monotonic() + seconds
    child = None
    try:
        child = launch(args, start_new_session=False)
        while True:
            if poll.poll(0):
                return 'owner_gone'
            if child.poll() is not None:
                return 'child_exited'
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                return 'deadline'
            if poll.poll(max(1, min(100, int(remaining*1000)))):
                return 'owner_gone'
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=3)
