"""Opt-in hybrid controller. Default disabled; never invoked by SHADOW."""
import argparse
import json
import os
import select
import shutil
import stat
import subprocess
import time
from pathlib import Path

ROOT = Path('/opt/pearl-hunter')
ENABLE = 'hybrid.enabled'
HOLD = 'hybrid.hold'
ATTEMPT = 'hybrid.commissioning-attempted'


def enabled(root=ROOT):
    try:
        with os.fdopen(os.open(root/ENABLE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
            s = os.fstat(f.fileno())
            return (stat.S_ISREG(s.st_mode) and s.st_uid == 0 and not s.st_mode & 0o077
                    and f.read(64) == b'HYBRID-10-PERCENT\n')
    except OSError:
        return False


def session_limit(root=ROOT):
    # Default to a short commissioning run. Full sessions require explicit
    # operator promotion, not a successful shadow or laboratory result.
    try:
        with os.fdopen(os.open(root/'hybrid.full',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
            st=os.fstat(f.fileno())
            if stat.S_ISREG(st.st_mode) and st.st_uid==0 and not st.st_mode & 0o077 and f.read(64)==b'HYBRID-FULL\n':
                return 4140
    except OSError:
        pass
    return 300


def lease_open(run):
    from pearl_hunter_owned_slot import open_owner
    data = json.loads((run/'controller.json').read_text())
    return open_owner(data['pid'], data['start'], data['boot'])


def lease_alive(fd, root=ROOT):
    if not enabled(root): return False
    p = select.poll()
    p.register(fd, select.POLLIN | select.POLLHUP | select.POLLERR)
    return not p.poll(0)


def sync_dir(root):
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)


def latch(root):
    with os.fdopen(os.open(root/HOLD, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), 'w') as f:
        f.write('session not yet verified\n'); f.flush(); os.fsync(f.fileno())
    sync_dir(root)


def unlatch(root):
    (root/HOLD).unlink()
    sync_dir(root)


def cycle(root, *, allowed, arm, restart, recover, restore):
    """Conservatively retain the latch after ambiguous execution or recovery."""
    if not allowed(): return 'disabled'
    if os.path.lexists(root/HOLD): return 'hold_requires_inspection'
    try: latch(root)
    except FileExistsError: return 'hold_requires_inspection'
    try:
        if not allowed():
            unlatch(root); return 'disabled'
        outcome = arm()
        if outcome != 'armed':
            if not restore(): return 'restore_unconfirmed'
            unlatch(root); return outcome
        if not allowed():
            if not restore(): return 'restore_unconfirmed'
            unlatch(root); return 'disabled'
        if not restart(): return 'restart_unconfirmed'
        recovered, solo_ok = recover()
        if not recovered: return 'recovery_unconfirmed'
        if not restore(): return 'restore_unconfirmed'
        if not solo_ok: return 'solo_unconfirmed'
        unlatch(root)
        return 'pool_recovered'
    except Exception:
        return 'controller_error'


def hive_environment_ok(which=shutil.which):
    return (which('miner-run') == '/hive/bin/miner-run'
            and which('miner') == '/hive/bin/miner'
            and which('screen') == '/usr/bin/screen')


def restart_command(nonce):
    if type(nonce) is not int or nonce <= 0: raise ValueError('invalid scope identity')
    return ['/usr/bin/systemd-run','--scope','--unit=pearl-hunter-hive-launch-'+str(nonce),
            '--','/hive/bin/miner','restart']


def commissioning_blocked(root, limit):
    return limit <= 300 and os.path.lexists(root/ATTEMPT)


def record_commissioning(root):
    with os.fdopen(os.open(root/ATTEMPT, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600), 'w') as f:
        f.write('commissioning attempt reserved\n')
        f.flush()
        os.fsync(f.fileno())
    sync_dir(root)


def production():
    from pearl_hunter_one_shot import RUN, PROFILES, locked, put, boot, arm, restore
    from pearl_hunter_owned_slot import proc_start
    from pearl_hunter_restart_check import capture, evaluate
    from pearl_hunter_hive_slot import unit_state
    from pearl_hunter_status import latest_report
    if not hive_environment_ok():
        return 'hive_environment_unconfirmed'
    before = {}
    limit = session_limit()
    if commissioning_blocked(ROOT,limit): return 'commissioning_attempted'
    def arm_session():
        r = subprocess.run(['/usr/bin/journalctl','-u','pearl-hunter-shadow.service','-n','200','-o','cat','--no-pager'],capture_output=True,text=True,timeout=10,check=True)
        report = latest_report(r.stdout)
        with locked(RUN):
            row,rig,ok = capture(PROFILES)
            if not ok or any(x < 150 for x in rig['gpu_ths']): return 'pool_not_healthy'
            before.update(at=time.time(),identity=[row['pid'],row['start']],gpu_ths=rig['gpu_ths'])
            put(RUN,'controller.json',dict(pid=os.getpid(),start=proc_start(os.getpid()),boot=boot()))
            outcome = arm(RUN,hybrid_report=report)
            if outcome == 'armed' and limit <= 300:
                record_commissioning(ROOT)
            return outcome
    def restart():
        result = subprocess.run(restart_command(time.time_ns()),timeout=60,check=False)
        print(json.dumps(dict(hive_restart_returncode=result.returncode)),flush=True)
        return result.returncode == 0
    def recover():
        deadline = time.monotonic()+min(4500,limit+240)
        previous = None
        while time.monotonic() < deadline:
            try:
                if unit_state() in ('absent','clear'):
                    row,rig,ok = capture(PROFILES)
                    if evaluate(before,row,rig,ok,time.time()):
                        current = ((row['pid'],row['start']),rig['observed_at'])
                        if previous and current[0]==previous[0] and current[1]>previous[1]:
                            result = json.loads((RUN/'result.json').read_text())
                            solo_ok = (result.get('status')=='trial_finished' and result.get('solo_process_observed') is True
                                       and result.get('slot_clear') is True and result.get('target')=='POOL'
                                       and result.get('solo_share_observed') is True
                                       and result.get('share_watchdog_failed') is False)
                            return True, solo_ok
                        if previous is None or current[0]!=previous[0]: previous = current
                    else: previous = None
                else: previous = None
            except (OSError,ValueError,KeyError,TypeError,RuntimeError,subprocess.SubprocessError):
                previous = None
            time.sleep(5)
        return False, False
    def restore_session():
        with locked(RUN):
            restore(RUN)
            (RUN/'controller.json').unlink(missing_ok=True)
        return True
    return cycle(ROOT,allowed=enabled,arm=arm_session,restart=restart,recover=recover,restore=restore_session)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check',action='store_true')
    a=p.parse_args()
    if a.check:
        print(json.dumps(dict(enabled=enabled(),hold=os.path.lexists(ROOT/HOLD),max_solo_seconds=session_limit(),commissioning_attempted=os.path.lexists(ROOT/ATTEMPT),live=False,switching_allowed=False)))
        return 0
    outcome=production() if enabled() else 'disabled'
    print(json.dumps(dict(controller=outcome)),flush=True)
    return 0 if outcome in ('disabled','pool_recovered','waiting_random','daily_or_rolling_limit','slot_used','slot_too_late','virtual_active','inputs_unconfirmed','pool_not_healthy','commissioning_attempted') else 2


if __name__ == '__main__':
    raise SystemExit(main())
