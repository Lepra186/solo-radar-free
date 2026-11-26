"""Filesystem-only rollback rehearsal. Never starts or stops a miner."""
import argparse
import json
import os
import tempfile
from pathlib import Path


def atomic_write(path, content):
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def rehearse(pool, solo):
    if not pool or not solo or pool == solo:
        raise ValueError('invalid profiles')
    with tempfile.TemporaryDirectory(prefix='pearl-lab-') as directory:
        root = Path(directory)
        active, marker = root/'active.conf', root/'armed'
        atomic_write(active, pool)
        atomic_write(marker, b'armed')
        atomic_write(active, solo)
        entered = active.read_bytes() == solo
        # Simulate a fresh recovery process using the durable marker.
        if marker.exists():
            atomic_write(active, pool)
        restored = active.read_bytes() == pool
        if not restored:
            raise ValueError('rollback failed')
        # A repeated recovery must leave exactly the same POOL bytes.
        atomic_write(active, pool)
        repeated = active.read_bytes() == pool
        return dict(live=False, simulated_solo=entered, restored_pool=restored,
                    repeat_restore_ok=repeated, real_restart_tested=False)


def main():
    from pearl_hunter_local_profiles import snapshot, make_solo
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profiles', type=Path, required=True)
    a = p.parse_args()
    pool = snapshot(a.profiles/'pool.conf')
    solo = snapshot(a.profiles/'solo.conf')
    if make_solo(pool) != solo:
        raise ValueError('profiles mismatch')
    print(json.dumps(rehearse(pool, solo)))


if __name__ == '__main__':
    main()
