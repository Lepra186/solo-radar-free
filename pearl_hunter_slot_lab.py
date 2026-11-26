"""Test the Hive slot adapter against real systemd using only dummy processes."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from pearl_hunter_hive_slot import UNIT, unit_state, handoff_ready
from pearl_hunter_crash_lab import identity, alive

WORKER = '''import json, os, subprocess, sys, time
from pathlib import Path
c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(90)'])
def ident(p):
    return [p, int(Path(f'/proc/{p}/stat').read_text().rsplit(') ',1)[1].split()[19])]
Path(sys.argv[1]).write_text(json.dumps([ident(os.getpid()), ident(c.pid)]))
time.sleep(90)
'''


def lab_runner(unit, run):
    if not re.fullmatch(r'pearl-slot-lab-[a-f0-9]{24}\.service', unit):
        raise ValueError('invalid lab unit')
    def mapped(args, timeout):
        if args == ['/usr/bin/systemctl', 'show', UNIT, '--property=LoadState,ActiveState,MainPID,ControlGroup'] or args == ['/usr/bin/systemctl', 'stop', UNIT]:
            return run([*args[:2], unit, *args[3:]], timeout)
        raise ValueError('unexpected command')
    return mapped


def command(args, timeout):
    return subprocess.run(args, timeout=timeout, text=True, capture_output=True)


def trial(root, expire):
    unit = 'pearl-slot-lab-' + os.urandom(12).hex() + '.service'
    mapped = lab_runner(unit, command)
    marker = root / 'identities.json'
    try:
        result = command(['/usr/bin/systemd-run', '--quiet', '--collect', '--unit='+unit,
            '-p', 'Type=exec', '-p', 'KillMode=control-group', '-p', 'TimeoutStopSec=2s',
            '-p', 'RuntimeMaxSec='+('8s' if expire else '30s'), '-p', 'PrivateNetwork=yes',
            '-p', 'ProtectSystem=strict', '-p', 'ReadWritePaths='+str(root),
            sys.executable, '-B', '-c', WORKER, str(marker)], 15)
        if result.returncode:
            raise RuntimeError('lab start failed')
        end = time.monotonic()+4
        while not marker.exists() and time.monotonic()<end:
            time.sleep(0.1)
        ids = json.loads(marker.read_text())
        if len(ids)!=2 or not all(alive(*i) for i in ids) or unit_state(mapped)!='busy':
            raise RuntimeError('lab processes not confirmed')
        if expire:
            end = time.monotonic()+15
            while time.monotonic()<end and (any(alive(*i) for i in ids) or unit_state(mapped)=='busy'):
                time.sleep(0.2)
            # Prove timeout alone cleared both processes, before calling handoff.
            if any(alive(*i) for i in ids) or unit_state(mapped)=='busy':
                raise RuntimeError('runtime timeout failed')
        if not handoff_ready(mapped) or any(alive(*i) for i in ids):
            raise RuntimeError('handoff not safe')
        pool = command([sys.executable, '-c', 'print("POOL")'], 5)
        if pool.returncode or pool.stdout.strip()!='POOL':
            raise RuntimeError('dummy POOL failed')
        return {'scenario':'timeout' if expire else 'explicit_stop', 'processes_gone':True, 'pool_started':True}
    finally:
        command(['/usr/bin/systemctl','stop',unit], 10)


def main():
    results=[]
    for expire in (False, True):
        with tempfile.TemporaryDirectory(prefix='pearl-slot-lab-', dir='/run') as d:
            results.append(trial(Path(d), expire))
    print(json.dumps({'live':False,'lab_only':True,'results':results}))


if __name__=='__main__':
    main()
