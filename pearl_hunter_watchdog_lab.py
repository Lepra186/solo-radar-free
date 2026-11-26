"""Independent watchdog rehearsal using only synthetic files under /run."""
import argparse
import json
import os
import stat
import tempfile
import time
from pathlib import Path

POOL = b'SIMULATED_POOL\n'
SOLO = b'SIMULATED_SOLO\n'
PREFIX = 'pearl-watchdog-lab-'


def atomic_write(path, raw):
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def marker(root, state, deadline):
    atomic_write(root/'guard.json', json.dumps({'state':state,'deadline_ns':deadline}).encode())


def initialize(root, now):
    atomic_write(root/'active.conf', POOL)
    marker(root, 'armed', now+5_000_000_000)
    atomic_write(root/'active.conf', SOLO)


def state(root):
    d=json.loads((root/'guard.json').read_bytes())
    if (type(d) is not dict or set(d)!={'state','deadline_ns'} or
            d['state'] not in ('armed','blocked') or type(d['deadline_ns']) is not int or d['deadline_ns']<0):
        raise ValueError('invalid lab marker')
    raw=(root/'active.conf').read_bytes()
    mode='POOL' if raw==POOL else 'SOLO' if raw==SOLO else 'UNKNOWN'
    return d,mode


def recover(root, now):
    d,mode=state(root)
    if mode=='UNKNOWN': raise ValueError('unknown lab config')
    if d['state']=='armed' and now<d['deadline_ns']:
        return 'not_due'
    # Keep the latch even if the process crashes before restoring POOL.
    marker(root,'blocked',d['deadline_ns'])
    atomic_write(root/'active.conf',POOL)
    return 'pool_restored'


def checked_root(value):
    p=Path(value)
    if p.parent!=Path('/run') or not p.name.startswith(PREFIX):
        raise ValueError('not a lab directory')
    s=p.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.geteuid() or s.st_mode & 0o077:
        raise ValueError('unsafe lab directory')
    return p


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['prepare','recover','status'])
    p.add_argument('--lab')
    a=p.parse_args()
    if a.action=='prepare':
        if a.lab is not None: p.error('prepare creates a new directory')
        root=Path(tempfile.mkdtemp(prefix=PREFIX,dir='/run'))
        initialize(root,time.monotonic_ns())
        print(root)
        return
    root=checked_root(a.lab or '')
    result=recover(root,time.monotonic_ns()) if a.action=='recover' else 'status'
    d,mode=state(root)
    print(json.dumps(dict(live=False,lab_only=True,result=result,guard=d['state'],active=mode)))


if __name__=='__main__':
    main()
