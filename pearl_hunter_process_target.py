"""Read-only process identity preflight. Never signals a miner."""
import json
import os
import signal
from pathlib import Path

EXE = '/hive/miners/custom/onezerominer/onezerominer'


def parse_stat(raw):
    head, sep, tail = raw.rpartition(') ')
    if not sep:
        raise ValueError('invalid proc stat')
    fields = tail.split()
    return int(head.split(' ', 1)[0]), int(fields[1]), int(fields[19])


def choose(rows):
    if not rows or any(row['exe'] != EXE for row in rows):
        raise ValueError('unexpected executable')
    by_pid = {row['pid']: row for row in rows}
    if len(by_pid) != len(rows):
        raise ValueError('duplicate process')
    roots = [row for row in rows if row['ppid'] not in by_pid]
    if len(roots) != 1:
        raise ValueError('expected one process tree')
    root = roots[0]
    for row in rows:
        seen = set()
        while row['pid'] != root['pid']:
            if row['pid'] in seen or row['ppid'] not in by_pid:
                raise ValueError('invalid process tree')
            seen.add(row['pid'])
            row = by_pid[row['ppid']]
    return root


def get_rows(proc):
    rows = []
    for entry in Path(proc).iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            if (entry/'comm').read_text().strip() != 'onezerominer':
                continue
            pid, ppid, start = parse_stat((entry/'stat').read_text())
            if pid != int(entry.name):
                raise ValueError('pid mismatch')
            rows.append(dict(pid=pid, ppid=ppid, start=start, exe=os.readlink(entry/'exe')))
        except (FileNotFoundError, ProcessLookupError):
            continue
    return rows


def probe():
    from pearl_hunter_local_preflight import inspect
    from pearl_hunter_local_guard import check
    from pearl_hunter_telemetry import read
    profiles = list(Path('/opt/pearl-hunter').glob('profiles-*'))
    if len(profiles) != 1:
        raise ValueError('ambiguous profiles')
    guard = check(profiles[0], inspect, read)
    if guard.get('status') != 'monitoring':
        raise ValueError('pool preflight failed')
    rows = get_rows('/proc')
    root = choose(rows)
    supported = hasattr(os, 'pidfd_open') and hasattr(signal, 'pidfd_send_signal')
    if supported:
        fd = os.pidfd_open(root['pid'])
        try:
            if choose(get_rows('/proc')) != root:
                raise ValueError('process identity changed')
            # Intentionally send no signals, including signal zero.
        finally:
            os.close(fd)
    return dict(mode='SHADOW',live=False,switching_allowed=False,
                process_count=len(rows), root_pid=root['pid'], parent_pid=root['ppid'],
                pidfd_available=supported, pool_preflight_ok=True)


if __name__ == '__main__':
    try:
        print(json.dumps(probe()))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps(dict(live=False,switching_allowed=False,error=type(exc).__name__)))
        raise SystemExit(1)
