"""Candidate process executor; not wired to the installed shadow service.
Caller must own the miner launch slot and supply a verified authorization.
"""
import os
import signal
import subprocess
import time


class UnsafeStop(RuntimeError):
    pass


def group_exists(pgid):
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False


def stop_child(child, grace=5):
    # The child is a session leader, not part of Hive's screen process group.
    if child.poll() is None:
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            child.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait(timeout=grace)
    # Never start another miner while descendants may remain alive.
    if group_exists(child.pid):
        raise UnsafeStop('child process group still exists')


def allowed(permit):
    try:
        return permit() is True
    except Exception:
        return False


def run_slot(pool_args, solo_args, permit, deadline, *, clock=time.monotonic,
             launch=subprocess.Popen, pause=time.sleep, stopped=lambda: False):
    """Execute at most one bounded SOLO process, then return control to POOL launcher.

    No CLI, no HiveOS file writes. Not a live authorization mechanism. A caller
    must confirm exclusive launch ownership before invoking this function.
    The deadline is monotonic and includes the return margin set by the caller.
    """
    if not callable(permit) or not callable(stopped):
        raise ValueError('invalid callbacks')
    if not pool_args or not solo_args or pool_args[0] != solo_args[0]:
        raise ValueError('invalid launch plans')
    if type(deadline) not in (int, float) or not 0 < deadline-clock() <= 7200:
        return 'POOL', 'invalid_deadline'
    if stopped():
        return 'STOP', 'operator_stop'
    if not allowed(permit):
        return 'POOL', 'authorization_missing'
    child = None
    reason = 'solo_deadline'
    try:
        child = launch(solo_args, start_new_session=True)
        while clock() < deadline:
            if stopped():
                return 'STOP', 'operator_stop'
            if child.poll() is not None:
                reason = 'solo_process_exited'
                break
            if not allowed(permit):
                reason = 'authorization_lost'
                break
            pause(min(0.5, max(0, deadline-clock())))
    except OSError:
        reason = 'solo_launch_failed'
    finally:
        if child is not None:
            stop_child(child)
    return 'POOL', reason
