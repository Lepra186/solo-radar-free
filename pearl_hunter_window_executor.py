"""Uninstalled SOLO window orchestration. No CLI or live permit issuer.

The caller must own Hive's launch slot and prove that the ordinary miner has
stopped. Only that caller may restart POOL, after a confirmed clear slot.
"""
import math
import subprocess
import time

from pearl_hunter_hive_slot import handoff_ready, unit_state, run_command
from pearl_hunter_owned_slot import command


def _yes(fn):
    try:
        return fn() is True
    except Exception:
        return False


def run_window(pid, start, boot, args, seconds, *, permit, owns_slot,
               pool_stopped, stopped, build=command, run=run_command,
               state=unit_state, clear=handoff_ready, clock=time.monotonic,
               sleep=time.sleep):
    """Return POOL only after verified cleanup. HOLD requires intervention.

    Permit must be revalidated by the caller on every check, not inferred from
    shadow analytics. No process or config write is made without all gates.
    """
    def result(target, reason):
        return dict(target=target, reason=reason)
    def safe_owner():
        try:
            return owns_slot() is True and pool_stopped() is True and stopped() is False
        except Exception:
            return False
    if type(seconds) is not int or not 1 <= seconds <= 7110:
        return result('HOLD','invalid_duration')
    if not safe_owner():
        return result('HOLD','exclusive_slot_unconfirmed')
    try:
        if state(run) not in ('absent','clear'):
            return result('HOLD','solo_slot_not_clear')
    except Exception:
        return result('HOLD','solo_slot_unknown')
    if not _yes(permit):
        return result('POOL','permit_missing')
    try:
        argv=build(pid,start,boot,args,seconds)
        # Type=exec waits for start acknowledgement. Never queue an unattended
        # asynchronous start and then race the subsequent POOL launch.
        if argv.count('--no-block') != 1:
            return result('HOLD','unexpected_launch_contract')
        argv.remove('--no-block')
    except Exception:
        return result('POOL' if safe_owner() else 'HOLD','launch_plan_rejected')
    if not safe_owner() or not _yes(permit):
        return result('POOL' if safe_owner() else 'HOLD','gate_changed')
    try:
        if state(run) not in ('absent','clear'):
            return result('HOLD','solo_slot_changed')
    except Exception:
        return result('HOLD','solo_slot_unknown')
    deadline=clock()+seconds
    reason='deadline'
    uncertain=False
    try:
        submitted=run(argv,20)
        if submitted.returncode != 0:
            reason='launch_failed'
            uncertain=True
        else:
            while clock()<deadline:
                if not safe_owner():
                    reason='owner_or_slot_lost'; break
                if not _yes(permit):
                    reason='permit_lost'; break
                status=state(run)
                if status in ('absent','clear'):
                    reason='solo_exited'; break
                if status!='busy':
                    reason='solo_state_unknown'; break
                remaining=deadline-clock()
                if not math.isfinite(remaining):
                    reason='clock_invalid'; break
                sleep(max(0,min(.5,remaining)))
    except Exception:
        # Submission can have succeeded even when its response was lost.
        # Do not hand off on an ambiguous systemd request.
        reason='systemd_request_uncertain'
        uncertain=True
    finally:
        try:
            cleaned=clear(run) is True and state(run) in ('absent','clear')
        except Exception:
            cleaned=False
    if not cleaned or uncertain:
        return result('HOLD',reason if cleaned else 'cleanup_unconfirmed')
    if not safe_owner():
        return result('HOLD','owner_or_slot_lost')
    return result('POOL',reason)
