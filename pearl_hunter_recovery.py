"""Independent, bounded POOL recovery after a failed Hunter controller."""
import json
import os
import re
import subprocess
import time
from pathlib import Path

ROOT=Path('/opt/pearl-hunter')

def recover(*, revoke, state, restore, idle, start, healthy, sleep=time.sleep):
    """No second miner, no forced stop of an unknown process, no SOLO retry."""
    revoke()
    for _ in range(24):
        if state() in ('clear','absent') and restore():
            break
        sleep(5)
    else:
        return 'restore_unconfirmed'
    # A running miner or a launch in progress must not be restarted.
    started=False
    empty=0
    for _ in range(24):
        if healthy():
            return 'pool_verified'
        if not started and state() in ('clear','absent') and idle():
            empty+=1
            if empty>=2:
                if state() not in ('clear','absent') or not idle():
                    empty=0
                    continue
                started=True
                start()  # The return code is not proof of actual mining.
        else:
            empty=0
        sleep(5)
    return 'pool_unconfirmed'

def production():
    from pearl_hunter_controller import HOLD, ENABLE, sync_dir, hive_environment_ok
    from pearl_hunter_one_shot import RUN, PROFILES, locked, restore as restore_hook, clear
    from pearl_hunter_hive_slot import unit_state
    from pearl_hunter_local_preflight import inspect
    from pearl_hunter_process_target import get_rows, choose
    from pearl_hunter_telemetry import read
    if not os.path.lexists(ROOT/HOLD):
        return 'no_hold'
    def revoke():
        (ROOT/ENABLE).unlink(missing_ok=True)
        sync_dir(ROOT)
    def state():
        try: return unit_state() if clear() else 'busy'
        except Exception: return 'unknown'
    def pool_state():
        return inspect('/hive/miners/custom/onezerominer/onezerominer.conf',PROFILES,'/proc')
    def restore():
        try:
            with locked(RUN):
                if pool_state()['active_config']!='POOL' or not clear():
                    return False
                restore_hook(RUN)
                (RUN/'controller.json').unlink(missing_ok=True)
                return True
        except Exception: return False
    def idle():
        try:
            if not hive_environment_ok() or pool_state()['active_config']!='POOL' or get_rows('/proc') or not clear():
                return False
            r=subprocess.run(['/usr/bin/systemctl','list-units','--all','--plain','--no-legend','--no-pager','pearl-hunter-hive-launch-*.scope','pearl-hunter-recovery-*.scope'],capture_output=True,text=True,timeout=5)
            if r.returncode or any('.scope' in x for x in r.stdout.splitlines()):
                return False
            r=subprocess.run(['/usr/bin/screen','-ls','miner'],capture_output=True,text=True,timeout=5,env=dict(os.environ,LC_ALL='C'))
            # Do not interfere with an existing or ambiguous Hive screen.
            return r.returncode==1 and bool(re.search(r'(?im)^No Sockets found\b',r.stdout+r.stderr))
        except Exception: return False
    def start():
        command=['/usr/bin/systemd-run','--scope','--unit=pearl-hunter-recovery-'+str(time.time_ns()),'--','/hive/bin/miner','start']
        try:
            r=subprocess.run(command,timeout=60,check=False)
            print(json.dumps(dict(recovery_start_returncode=r.returncode)),flush=True)
        except subprocess.SubprocessError as exc:
            print(json.dumps(dict(recovery_start_error=type(exc).__name__)),flush=True)
    prior=None
    def healthy():
        nonlocal prior
        try:
            if state() not in ('clear','absent') or not pool_state()['reported_pool_arguments_match']:
                prior=None; return False
            row=choose(get_rows('/proc'))
            rig=read()
            identity=(row['pid'],row['start'])
            stamp=rig['observed_at']
            if stamp < time.time()-120 or any(x<150 for x in rig['gpu_ths']):
                prior=None; return False
            if prior and prior[0]==identity and stamp>prior[1]:
                return True
            if prior is None or prior[0]!=identity:
                prior=(identity,stamp)
            return False
        except Exception:
            prior=None; return False
    return recover(revoke=revoke,state=state,restore=restore,idle=idle,start=start,healthy=healthy)

if __name__=='__main__':
    try: result=production()
    except Exception as exc:
        result='recovery_error_'+type(exc).__name__
    print(json.dumps(dict(emergency_recovery=result,automatic_solo=False)),flush=True)
    raise SystemExit(0 if result in ('pool_verified','no_hold') else 2)
