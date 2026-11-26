"""Commission the real Hive launch hook in POOL-only mode; no SOLO authorization."""
import argparse
import os
import stat
import tempfile
from pathlib import Path

MINER = Path('/hive/miners/custom/onezerominer')
LAB = Path('/opt/pearl-hunter/executor-lab')
ORIGINAL = b'./onezerominer $(< ./$CUSTOM_NAME.conf) --api-port=${CUSTOM_API_PORT} --log-file=${CUSTOM_LOG_BASENAME}.log'
WRAPPER = b'''#!/usr/bin/env bash
# Pearl Hunter POOL-only commissioning hook.
if /usr/bin/python3 -B /opt/pearl-hunter/executor-lab/pearl_hunter_hive_hook.py gate; then
    . /hive/miners/custom/onezerominer/h-run.pearl-original.sh
else
    echo "Pearl Hunter: launch slot not confirmed; no second miner started" >&2
    exit 75
fi
'''


def original_ok(raw):
    lines = [x.strip() for x in raw.splitlines() if x.strip() and not x.strip().startswith(b'#')]
    if len(lines) != 2 or lines[0] != b'. h-manifest.conf':
        return False
    # Only normalize the exact variable spellings used by the stock script.
    # No generic shell normalization or arbitrary extra commands.
    command = lines[1]
    for name in (b'CUSTOM_NAME', b'CUSTOM_API_PORT', b'CUSTOM_LOG_BASENAME'):
        import re
        command = re.sub(rb'\


def read_file(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_size > 16384:
            raise ValueError('unexpected hook file')
        return f.read(16385), s


def atomic(path, raw, metadata):
    fd, name = tempfile.mkstemp(prefix='.pearl-hook-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            os.fchown(f.fileno(), metadata.st_uid, metadata.st_gid)
            os.fchmod(f.fileno(), stat.S_IMODE(metadata.st_mode))
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.replace(name, path)
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)
    finally:
        if os.path.exists(name): os.unlink(name)


def change(directory, action):
    hook = directory/'h-run.sh'
    backup = directory/'h-run.pearl-original.sh'
    raw, meta = read_file(hook)
    try: saved, saved_meta = read_file(backup)
    except FileNotFoundError: saved, saved_meta = None, None
    if saved is not None and not original_ok(saved):
        raise ValueError('backup not recognized')
    if raw == WRAPPER and saved is not None:
        if action == 'restore':
            atomic(hook, saved, saved_meta)
            return 'RESTORED'
        return 'POOL_ONLY_INSTALLED'
    if not original_ok(raw) or (saved is not None and saved != raw):
        raise ValueError('hook changed; refusing overwrite')
    if action == 'install':
        if saved is None: atomic(backup, raw, meta)
        if read_file(hook)[0] != raw: raise ValueError('hook changed during install')
        atomic(hook, WRAPPER, meta)
        return 'POOL_ONLY_INSTALLED'
    return 'STOCK_POOL_HOOK'


def gate(state=None, rows=None):
    if state is None:
        from pearl_hunter_hive_slot import unit_state
        state = unit_state
    if rows is None:
        from pearl_hunter_process_target import get_rows
        rows = lambda: get_rows('/proc')
    try:
        return state() in ('clear', 'absent') and not rows() and state() in ('clear', 'absent')
    except Exception:
        return False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['check','install','restore','gate'])
    a = p.parse_args()
    if a.action == 'gate':
        if gate():
            print('Pearl Hunter: POOL-only launch slot clear', flush=True)
            return 0
        return 2
    try:
        if a.action == 'install':
            for name in ('pearl_hunter_hive_slot.py','pearl_hunter_process_target.py'):
                if not (LAB/name).is_file(): raise ValueError('missing dependency')
        print(change(MINER,a.action))
        return 0
    except ValueError as exc:
        allowed = ('backup not recognized','hook changed; refusing overwrite','unexpected hook file','hook changed during install','missing dependency')
        print('HOOK BLOCKED: '+(str(exc) if str(exc) in allowed else 'ValueError'))
        return 2
    except OSError as exc:
        print('HOOK BLOCKED: '+type(exc).__name__)
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
+name+rb'(?![A-Za-z0-9_])',
                         lambda _: b'


def read_file(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_size > 16384:
            raise ValueError('unexpected hook file')
        return f.read(16385), s


def atomic(path, raw, metadata):
    fd, name = tempfile.mkstemp(prefix='.pearl-hook-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            os.fchown(f.fileno(), metadata.st_uid, metadata.st_gid)
            os.fchmod(f.fileno(), stat.S_IMODE(metadata.st_mode))
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.replace(name, path)
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)
    finally:
        if os.path.exists(name): os.unlink(name)


def change(directory, action):
    hook = directory/'h-run.sh'
    backup = directory/'h-run.pearl-original.sh'
    raw, meta = read_file(hook)
    try: saved, saved_meta = read_file(backup)
    except FileNotFoundError: saved, saved_meta = None, None
    if saved is not None and not original_ok(saved):
        raise ValueError('backup not recognized')
    if raw == WRAPPER and saved is not None:
        if action == 'restore':
            atomic(hook, saved, saved_meta)
            return 'RESTORED'
        return 'POOL_ONLY_INSTALLED'
    if not original_ok(raw) or (saved is not None and saved != raw):
        raise ValueError('hook changed; refusing overwrite')
    if action == 'install':
        if saved is None: atomic(backup, raw, meta)
        if read_file(hook)[0] != raw: raise ValueError('hook changed during install')
        atomic(hook, WRAPPER, meta)
        return 'POOL_ONLY_INSTALLED'
    return 'STOCK_POOL_HOOK'


def gate(state=None, rows=None):
    if state is None:
        from pearl_hunter_hive_slot import unit_state
        state = unit_state
    if rows is None:
        from pearl_hunter_process_target import get_rows
        rows = lambda: get_rows('/proc')
    try:
        return state() in ('clear', 'absent') and not rows() and state() in ('clear', 'absent')
    except Exception:
        return False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['check','install','restore','gate'])
    a = p.parse_args()
    if a.action == 'gate':
        if gate():
            print('Pearl Hunter: POOL-only launch slot clear', flush=True)
            return 0
        return 2
    try:
        if a.action == 'install':
            for name in ('pearl_hunter_hive_slot.py','pearl_hunter_process_target.py'):
                if not (LAB/name).is_file(): raise ValueError('missing dependency')
        print(change(MINER,a.action))
        return 0
    except (OSError,ValueError) as exc:
        print('HOOK BLOCKED: '+type(exc).__name__)
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
+b'{'+name+b'}', command)
    expected = ORIGINAL.replace(b'$CUSTOM_NAME.conf', b'


def read_file(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_size > 16384:
            raise ValueError('unexpected hook file')
        return f.read(16385), s


def atomic(path, raw, metadata):
    fd, name = tempfile.mkstemp(prefix='.pearl-hook-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            os.fchown(f.fileno(), metadata.st_uid, metadata.st_gid)
            os.fchmod(f.fileno(), stat.S_IMODE(metadata.st_mode))
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.replace(name, path)
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)
    finally:
        if os.path.exists(name): os.unlink(name)


def change(directory, action):
    hook = directory/'h-run.sh'
    backup = directory/'h-run.pearl-original.sh'
    raw, meta = read_file(hook)
    try: saved, saved_meta = read_file(backup)
    except FileNotFoundError: saved, saved_meta = None, None
    if saved is not None and not original_ok(saved):
        raise ValueError('backup not recognized')
    if raw == WRAPPER and saved is not None:
        if action == 'restore':
            atomic(hook, saved, saved_meta)
            return 'RESTORED'
        return 'POOL_ONLY_INSTALLED'
    if not original_ok(raw) or (saved is not None and saved != raw):
        raise ValueError('hook changed; refusing overwrite')
    if action == 'install':
        if saved is None: atomic(backup, raw, meta)
        if read_file(hook)[0] != raw: raise ValueError('hook changed during install')
        atomic(hook, WRAPPER, meta)
        return 'POOL_ONLY_INSTALLED'
    return 'STOCK_POOL_HOOK'


def gate(state=None, rows=None):
    if state is None:
        from pearl_hunter_hive_slot import unit_state
        state = unit_state
    if rows is None:
        from pearl_hunter_process_target import get_rows
        rows = lambda: get_rows('/proc')
    try:
        return state() in ('clear', 'absent') and not rows() and state() in ('clear', 'absent')
    except Exception:
        return False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['check','install','restore','gate'])
    a = p.parse_args()
    if a.action == 'gate':
        if gate():
            print('Pearl Hunter: POOL-only launch slot clear', flush=True)
            return 0
        return 2
    try:
        if a.action == 'install':
            for name in ('pearl_hunter_hive_slot.py','pearl_hunter_process_target.py'):
                if not (LAB/name).is_file(): raise ValueError('missing dependency')
        print(change(MINER,a.action))
        return 0
    except (OSError,ValueError) as exc:
        print('HOOK BLOCKED: '+type(exc).__name__)
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
+b'{CUSTOM_NAME}.conf')
    return command == expected


def read_file(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_size > 16384:
            raise ValueError('unexpected hook file')
        return f.read(16385), s


def atomic(path, raw, metadata):
    fd, name = tempfile.mkstemp(prefix='.pearl-hook-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            os.fchown(f.fileno(), metadata.st_uid, metadata.st_gid)
            os.fchmod(f.fileno(), stat.S_IMODE(metadata.st_mode))
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.replace(name, path)
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)
    finally:
        if os.path.exists(name): os.unlink(name)


def change(directory, action):
    hook = directory/'h-run.sh'
    backup = directory/'h-run.pearl-original.sh'
    raw, meta = read_file(hook)
    try: saved, saved_meta = read_file(backup)
    except FileNotFoundError: saved, saved_meta = None, None
    if saved is not None and not original_ok(saved):
        raise ValueError('backup not recognized')
    if raw == WRAPPER and saved is not None:
        if action == 'restore':
            atomic(hook, saved, saved_meta)
            return 'RESTORED'
        return 'POOL_ONLY_INSTALLED'
    if not original_ok(raw) or (saved is not None and saved != raw):
        raise ValueError('hook changed; refusing overwrite')
    if action == 'install':
        if saved is None: atomic(backup, raw, meta)
        if read_file(hook)[0] != raw: raise ValueError('hook changed during install')
        atomic(hook, WRAPPER, meta)
        return 'POOL_ONLY_INSTALLED'
    return 'STOCK_POOL_HOOK'


def gate(state=None, rows=None):
    if state is None:
        from pearl_hunter_hive_slot import unit_state
        state = unit_state
    if rows is None:
        from pearl_hunter_process_target import get_rows
        rows = lambda: get_rows('/proc')
    try:
        return state() in ('clear', 'absent') and not rows() and state() in ('clear', 'absent')
    except Exception:
        return False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['check','install','restore','gate'])
    a = p.parse_args()
    if a.action == 'gate':
        if gate():
            print('Pearl Hunter: POOL-only launch slot clear', flush=True)
            return 0
        return 2
    try:
        if a.action == 'install':
            for name in ('pearl_hunter_hive_slot.py','pearl_hunter_process_target.py'):
                if not (LAB/name).is_file(): raise ValueError('missing dependency')
        print(change(MINER,a.action))
        return 0
    except (OSError,ValueError) as exc:
        print('HOOK BLOCKED: '+type(exc).__name__)
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
