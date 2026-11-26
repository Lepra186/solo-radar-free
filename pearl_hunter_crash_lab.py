"""Synthetic systemd cgroup crash rehearsal; never invokes a real miner."""
import argparse
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PREFIX = 'pearl-crash-lab-'


def identity(pid):
    try:
        fields = Path(f'/proc/{pid}/stat').read_text().rsplit(') ', 1)[1].split()
        return int(fields[19]), fields[0]
    except (FileNotFoundError, ProcessLookupError):
        return None


def alive(pid, start):
    state = identity(pid)
    return state is not None and state[0] == start and state[1] not in ('Z', 'X')


def checked(value):
    p = Path(value)
    s = p.lstat()
    if (p.parent != Path('/run') or not p.name.startswith(PREFIX)
            or not stat.S_ISDIR(s.st_mode) or s.st_uid != os.geteuid()
            or s.st_mode & 0o077):
        raise ValueError('not a private lab directory')
    return p


def write(root, name, data):
    fd, tmp = tempfile.mkstemp(dir=root)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(data, f); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, root/name)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def crash(root):
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'],
                             start_new_session=True, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    ident = identity(child.pid)
    if ident is None:
        raise RuntimeError('dummy child disappeared')
    write(root, 'child.json', {'pid': child.pid, 'start': ident[0]})
    os.kill(os.getpid(), signal.SIGKILL)


def recover(root, *, probe=alive, runner=subprocess.run):
    d = json.loads((root/'child.json').read_text())
    if (set(d) != {'pid', 'start'} or type(d['pid']) is not int or d['pid'] <= 1
            or type(d['start']) is not int or d['start'] < 0):
        raise ValueError('invalid child identity')
    if probe(d['pid'], d['start']):
        write(root, 'result.json', {'live': False, 'lab_only': True,
                                    'orphan_alive': True, 'pool_started': False})
        return False
    r = runner([sys.executable, '-c', 'print("POOL")'], capture_output=True,
               text=True, timeout=5, check=True)
    ok = r.stdout.strip() == 'POOL'
    write(root, 'result.json', {'live': False, 'lab_only': True,
                                'orphan_alive': False, 'pool_started': ok})
    return ok


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['prepare', 'crash', 'recover', 'status'])
    p.add_argument('--lab')
    a = p.parse_args()
    if a.action == 'prepare':
        print(tempfile.mkdtemp(prefix=PREFIX, dir='/run')); return 0
    root = checked(a.lab)
    if a.action == 'crash': crash(root)
    if a.action == 'recover': return 0 if recover(root) else 2
    if a.action == 'status':
        d = json.loads((root/'result.json').read_text())
        print(json.dumps(d)); return 0 if d['pool_started'] and not d['orphan_alive'] else 2
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
