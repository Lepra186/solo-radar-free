"""Explicit one-shot real miner commissioning; never armed by analytics."""
import argparse
import fcntl
import hashlib
import json
import os
import select
import stat
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

from pearl_hunter_hive_hook import MINER, LAB, original_ok, read_file, atomic
from pearl_hunter_hive_slot import UNIT, unit_state

RUN = Path('/run/pearl-hunter-one-shot')
PROFILES = Path('/opt/pearl-hunter/shadow-profiles')
DURATION = 120
WRAPPER = b'''#!/usr/bin/env bash
# Explicit one-shot Pearl commissioning; never an automatic SOLO permit.
. h-manifest.conf
if /usr/bin/python3 -B /opt/pearl-hunter/executor-lab/pearl_hunter_one_shot.py hook "$CUSTOM_API_PORT" "$CUSTOM_LOG_BASENAME.log"; then
    . /hive/miners/custom/onezerominer/h-run.pearl-original.sh
else
    echo "Pearl trial: launch slot not clear" >&2
    exit 75
fi
'''


def boot():
    return Path('/proc/sys/kernel/random/boot_id').read_text().strip()


def digest(args):
    return hashlib.sha256(b'\x00'.join(x.encode('ascii') for x in args)).hexdigest()


@contextmanager
def locked(root):
    root.mkdir(mode=0o700, exist_ok=True)
    s = root.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.geteuid() or s.st_mode & 0o077:
        raise ValueError('unsafe trial directory')
    fd = os.open(root/'lock', os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'r+') as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def put(root, name, data):
    from tempfile import mkstemp
    fd, tmp = mkstemp(dir=root)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(data, f); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, root/name)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def take_session(root, boot_id, now, plan_hash, *, allow_hybrid=False):
    p = root/'permit.json'
    try: raw = p.read_bytes()
    except FileNotFoundError: return None
    p.unlink()  # Single use, including rejected permits.
    try:
        d = json.loads(raw)
        if allow_hybrid and isinstance(d,dict) and d.get('kind')=='HYBRID':
            from pearl_hunter_hybrid_bridge import remaining
            duration=remaining(d,boot_id,plan_hash,now)
            return (duration,d) if duration else None
        valid=(set(d) == {'boot','issued','expires','plan'} and d['boot']==boot_id
                and type(d['issued']) is int and type(d['expires']) is int
                and 0 <= d['issued'] <= now <= d['expires']
                and d['expires']-d['issued']==180 and d['plan']==plan_hash)
        return (DURATION,None) if valid else None
    except (ValueError,TypeError,KeyError): return None


def take(root, boot_id, now, plan_hash):
    return take_session(root,boot_id,now,plan_hash) is not None


def clear():
    if unit_state() not in ('absent','clear'): return False
    r = subprocess.run(['/usr/bin/systemctl','list-jobs','--no-legend','--no-pager'],
                       capture_output=True, text=True, timeout=10, check=True)
    return not any(UNIT in line.split() for line in r.stdout.splitlines())


def profiles():
    from pearl_hunter_local_profiles import snapshot
    return (snapshot(MINER/'onezerominer.conf'), snapshot(PROFILES/'pool.conf'), snapshot(PROFILES/'solo.conf'))


def prepare_arm(root):
    from pearl_hunter_local_launcher import from_running
    from pearl_hunter_process_target import get_rows, choose
    from pearl_hunter_owned_slot import command
    from pearl_hunter_window_executor import run_window
    raw, meta = read_file(MINER/'h-run.sh')
    saved, _ = read_file(MINER/'h-run.pearl-original.sh')
    if raw != saved or not original_ok(raw) or not clear() or (root/'permit.json').exists():
        raise ValueError('stock hook or slot unconfirmed')
    row = choose(get_rows('/proc'))
    args = (Path('/proc')/str(row['pid'])/'cmdline').read_bytes().rstrip(b'\x00').decode('ascii').split('\x00')[1:]
    pool, solo = from_running(*profiles(),args)
    if choose(get_rows('/proc')) != row: raise ValueError('process changed')
    return raw,meta,pool,solo


def arm(root, *, hybrid_report=None):
    raw,meta,pool,solo=prepare_arm(root)
    now=int(time.monotonic())
    plan=digest(pool)
    if hybrid_report is None:
        permit=dict(boot=boot(),issued=now,expires=now+180,plan=plan)
        duration=DURATION
    else:
        # Candidate integration only; no timer or CLI invokes this branch.
        from pearl_hunter_hybrid_bridge import claim, remaining
        report=claim(Path('/opt/pearl-hunter/hybrid-execution.sqlite3'),hybrid_report,
                     int(time.time()),now,boot(),plan)
        permit=report['permit']
        if permit is None: return report['reason']
        duration=remaining(permit,boot(),plan,int(time.monotonic()))
        if not duration: return 'permit_expired_before_arm'
    if read_file(MINER/'h-run.sh')[0] != raw: raise ValueError('hook drift')
    put(root,'result.json',{'status':'armed','duration_seconds':duration})
    put(root,'permit.json',permit)
    atomic(MINER/'h-run.sh', WRAPPER, meta)
    return 'armed'


def restore(root):
    raw, _ = read_file(MINER/'h-run.sh')
    saved, meta = read_file(MINER/'h-run.pearl-original.sh')
    if not original_ok(saved) or raw not in (saved,WRAPPER) or not clear():
        raise ValueError('restore blocked; unknown hook or active SOLO unit')
    (root/'permit.json').unlink(missing_ok=True)
    if raw == WRAPPER: atomic(MINER/'h-run.sh', saved, meta)


def hook(root, port, logfile):
    from pearl_hunter_local_launcher import build
    from pearl_hunter_process_target import get_rows
    from pearl_hunter_owned_slot import proc_start, in_candidate_unit, open_owner
    from pearl_hunter_window_executor import run_window
    if not clear() or get_rows('/proc'): return 75
    if not (root/'permit.json').exists(): return 0
    try:
        pool, solo = build(*profiles(), int(port), logfile, True)
    except (OSError, ValueError, TypeError):
        (root/'permit.json').unlink(missing_ok=True)
        put(root,'result.json',{'status':'plan_rejected'})
        return 0 if clear() and not get_rows('/proc') else 75
    b = boot()
    plan=digest(pool)
    session=take_session(root,b,int(time.monotonic()),plan,allow_hybrid=True)
    if session is None:
        put(root,'result.json',{'status':'permit_rejected'})
        return 0
    duration,hybrid=session
    lease_fd=None
    if hybrid is not None:
        from pearl_hunter_controller import lease_open, lease_alive, session_limit
        try:
            lease_fd=lease_open(root)
            if not lease_alive(lease_fd):
                os.close(lease_fd)
                lease_fd=None
                raise ValueError('controller disabled')
        except (OSError,ValueError,KeyError,TypeError):
            if lease_fd is not None: os.close(lease_fd)
            put(root,'result.json',{'status':'controller_lease_rejected'})
            return 0 if clear() and not get_rows('/proc') else 75
    parent = os.getppid()
    fd = open_owner(parent,proc_start(parent),b)
    p = select.poll(); p.register(fd,select.POLLIN|select.POLLHUP|select.POLLERR)
    def owner(): return os.getppid()==parent and not p.poll(0)
    observed = False
    def no_other_miner():
        nonlocal observed
        try:
            rows = get_rows('/proc')
            for row in rows:
                path=Path('/proc')/str(row['pid'])
                if row['exe'] != pool[0] or not in_candidate_unit((path/'cgroup').read_text()): return False
                actual=(path/'cmdline').read_bytes().rstrip(b'\x00').decode('ascii').split('\x00')[1:]
                if actual != solo[1:]: return False
            observed = observed or bool(rows)
            return True
        except (OSError,ValueError): return False
    started=time.monotonic()
    share_guard=None
    try:
        if hybrid is not None:
            from pearl_hunter_hybrid_bridge import remaining
            from pearl_hunter_share_guard import ShareGuard
            share_guard=ShareGuard(started)
            duration=min(duration,remaining(hybrid,b,plan,int(time.monotonic())),session_limit())
            if duration<=0:
                put(root,'result.json',{'status':'permit_expired'})
                return 0
        def authorized():
            if not owner() or time.monotonic()-started>=duration: return False
            if hybrid is None: return True
            return (lease_alive(lease_fd) and remaining(hybrid,b,plan,int(time.monotonic()),entry=False)>0
                    and share_guard.check(time.monotonic()))
        result=run_window(os.getpid(),proc_start(os.getpid()),b,solo,duration,
                          permit=authorized,
                          owns_slot=owner,pool_stopped=no_other_miner,stopped=lambda:not owner())
        safe = clear() and not get_rows('/proc')
        put(root,'result.json',dict(status='trial_finished',solo_process_observed=observed,
                                   solo_share_observed=share_guard.last is not None if share_guard else None,
                                   share_watchdog_failed=share_guard.failed if share_guard else None,
                                   slot_clear=safe,elapsed_seconds=round(time.monotonic()-started,1),**result))
        return 0 if result['target']=='POOL' and safe and owner() else 75
    finally:
        os.close(fd)
        if lease_fd is not None: os.close(lease_fd)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['arm','hook','restore','status','preview'])
    p.add_argument('port',nargs='?'); p.add_argument('logfile',nargs='?')
    a=p.parse_args()
    try:
        with locked(RUN):
            if a.action=='preview':
                raw,meta,pool,solo=prepare_arm(RUN)
                from pearl_hunter_hybrid_bridge import ENTRY, RETURN
                from pearl_hunter_hybrid import MAX
                print(json.dumps(dict(status='hybrid_hook_ready',live=False,switching_allowed=False,changed_arguments=sum(a!=b for a,b in zip(pool,solo)),max_window_seconds=MAX,max_solo_seconds=MAX-ENTRY-RETURN)))
                return 0
            if a.action=='arm': arm(RUN); print('ONE_SHOT_ARMED'); return 0
            if a.action=='restore': restore(RUN); print('RESTORED'); return 0
            if a.action=='status': print((RUN/'result.json').read_text()); return 0
            return hook(RUN,a.port,a.logfile)
    except Exception as exc:
        print('ONE_SHOT_BLOCKED: '+type(exc).__name__)
        return 75

if __name__=='__main__':
    raise SystemExit(main())
