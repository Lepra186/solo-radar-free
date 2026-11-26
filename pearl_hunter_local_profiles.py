"""Prepare private POOL/SOLO profiles only. Never write live config or run miners."""
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

POOL = b'st-petersburg.pool.peryn.ai:3333'
SOLO = b'ru.pearl.herominers.com:1200'
LIMIT = 16384


def make_solo(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= LIMIT or re.search(rb'[^\x20-\x7e\t\n]', raw):
        raise ValueError('invalid config format')
    tokens = list(re.finditer(rb'[^ \t\n]+', raw))
    replacements = []
    for name in (b'--pool', b'--wallet'):
        matches = [m for m in tokens if m.group() == name or m.group().startswith(name+b'=')]
        if len(matches) != 1 or not matches[0].group().startswith(name+b'='):
            raise ValueError('ambiguous config')
        m = matches[0]
        value = m.group().split(b'=', 1)[1]
        if name == b'--pool':
            if value not in (POOL, b'stratum+tcp://'+POOL):
                raise ValueError('unexpected pool')
            target = value.replace(POOL, SOLO)
        else:
            if not re.fullmatch(rb'prl1[a-z0-9]{20,100}(\.[A-Za-z0-9_-]+)?', value):
                raise ValueError('unexpected wallet')
            target = b'solo:'+value
        replacements.append((m.start(), m.end(), name+b'='+target))
    result = raw
    for start, end, target in sorted(replacements, reverse=True):
        result = result[:start]+target+result[end:]
    return result


def snapshot(source):
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        a = os.fstat(f.fileno())
        if not stat.S_ISREG(a.st_mode):
            raise ValueError('not a regular config')
        raw = f.read(LIMIT+1)
        b = os.fstat(f.fileno())
    if len(raw)>LIMIT or (a.st_size,a.st_mtime_ns)!=(b.st_size,b.st_mtime_ns):
        raise ValueError('unstable config')
    return raw


def stage(source, parent):
    original = snapshot(source)
    solo = make_solo(original)
    directory = Path(tempfile.mkdtemp(prefix='profiles-', dir=parent))
    for name, raw in (('pool.conf',original),('solo.conf',solo)):
        with os.fdopen(os.open(directory/name, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600),'wb') as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
    fd = os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)
    if snapshot(source)!=original:
        raise ValueError('live config changed during staging')
    return dict(mode='SHADOW',live=False,status='staged',directory=str(directory),
                changed_arguments=2,source_unchanged=True,
                pool_sha256=hashlib.sha256(original).hexdigest(),
                solo_sha256=hashlib.sha256(solo).hexdigest())


if __name__=='__main__':
    try:
        print(json.dumps(stage('/hive/miners/custom/onezerominer/onezerominer.conf','/opt/pearl-hunter')))
    except (OSError, ValueError) as exc:
        print(json.dumps(dict(mode='SHADOW',live=False,status='failed',error=type(exc).__name__)))
        raise SystemExit(1)
