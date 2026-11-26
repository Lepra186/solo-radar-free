"""Explicit real commissioning fault injection; never called by the timer."""
import argparse
import json
import os
import signal
import subprocess
import time
from pathlib import Path

from pearl_hunter_one_shot import RUN, LAB, boot
from pearl_hunter_owned_slot import open_owner, in_candidate_unit, proc_start
from pearl_hunter_process_target import get_rows, EXE
from pearl_hunter_hive_slot import UNIT

def argv(pid):
    return (Path('/proc')/str(pid)/'cmdline').read_bytes().rstrip(b'\x00').decode('ascii').split('\x00')

def worker_owner(args, boot_id):
    if (len(args)<10 or args[:3]!=['/usr/bin/python3','-B',str(LAB/'pearl_hunter_owned_slot.py')]
            or args[5]!=boot_id or args[6:9]!=['120','--',EXE]):
        raise ValueError('not the commissioning worker')
    pid,start=int(args[3]),int(args[4])
    if pid<=1 or start<0: raise ValueError('invalid owner')
    return pid,start

def owner_ok(args):
    return len(args)==6 and args[:4]==['/usr/bin/python3','-B',str(LAB/'pearl_hunter_one_shot.py'),'hook']

def worker_pid():
    p=subprocess.run(['/usr/bin/systemctl','show',UNIT,'-p','ActiveState','-p','MainPID'],
                     capture_output=True,text=True,timeout=5,check=True)
    fields=dict(line.split('=',1) for line in p.stdout.splitlines() if '=' in line)
    if fields.get('ActiveState')!='active': return None
    n=int(fields['MainPID'])
    return n if n>1 else None

def inject():
    deadline=time.monotonic()+100
    while time.monotonic()<deadline:
        try:
            worker=worker_pid()
            if worker is None: time.sleep(.5); continue
            wargs=argv(worker)
            pid,start=worker_owner(wargs,boot())
            if not owner_ok(argv(pid)): raise ValueError('unexpected owner')
            if not in_candidate_unit((Path('/proc')/str(worker)/'cgroup').read_text()):
                raise ValueError('worker not in candidate unit')
            if (RUN/'permit.json').exists() or json.loads((RUN/'result.json').read_text()).get('status')!='armed':
                raise ValueError('not an armed single-use test')
            age=time.monotonic()-start/os.sysconf('SC_CLK_TCK')
            if age<35: time.sleep(.5); continue
            if age>85: raise ValueError('test too close to deadline')
            rows=get_rows('/proc')
            if not rows or any(row['exe']!=EXE or
                not in_candidate_unit((Path('/proc')/str(row['pid'])/'cgroup').read_text()) or
                argv(row['pid'])[1:]!=wargs[9:] for row in rows):
                time.sleep(.5); continue
            fd=open_owner(pid,start,boot())
            try:
                if worker_pid()!=worker or argv(worker)!=wargs or not owner_ok(argv(pid)) or proc_start(pid)!=start:
                    raise ValueError('identity changed')
                signal.pidfd_send_signal(fd,signal.SIGKILL)
                print(json.dumps(dict(fault_injected=True,controller_age_seconds=round(age,1))),flush=True)
                return 0
            finally: os.close(fd)
        except (FileNotFoundError,ProcessLookupError,subprocess.SubprocessError):
            time.sleep(.5)
    print('FAULT NOT INJECTED: no confirmed active trial',flush=True)
    return 2

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--confirm-test',action='store_true',required=True)
    p.parse_args()
    try: raise SystemExit(inject())
    except (OSError,ValueError,RuntimeError,KeyError,TypeError):
        print('FAULT NOT INJECTED: identity or trial unconfirmed',flush=True)
        raise SystemExit(2)
