"""Read-only HiveOS telemetry; reported H/s is not verified network MAC/s."""
import json
import math
import os
import time
from pathlib import Path

LIMIT = 65536

def parse(data, timestamp, now):
    if not all(math.isfinite(x) for x in (timestamp, now)) or not 0 <= now-timestamp <= 120:
        raise ValueError('stale or future local statistics')
    p = data['params']
    s = p['miner_stats']
    if isinstance(s, str):
        s = json.loads(s)
    if isinstance(s, list):
        if len(s) != 1:
            raise ValueError('ambiguous miner')
        s = s[0]
    if p['miner'] != 'custom' or s['algo'] != 'pearlhash' or s['hs_units'] != 'khs':
        raise ValueError('unexpected miner or units')
    rates = s['hs']
    if not isinstance(rates, list) or len(rates) != 2 or any(type(x) not in (int,float) or not math.isfinite(x) or x <= 0 for x in rates):
        raise ValueError('expected two active GPUs')
    total = p['total_khs']
    if type(total) not in (int,float) or not math.isfinite(total) or total <= 0 or abs(sum(rates)-total)/total > .05:
        raise ValueError('inconsistent total')
    return dict(mode='SHADOW', live=False, signal='POOL', algorithm='pearlhash',
                observed_at=int(timestamp), gpu_ths=[round(x/1e9,6) for x in rates],
                total_ths=round(sum(rates)/1e9,6), network_units_verified=False,
                budget_eligible=False)

def read(path='/run/hive/last_stat.json', clock=time.time):
    with Path(path).open('rb') as f:
        before=os.fstat(f.fileno())
        raw=f.read(LIMIT+1)
        after=os.fstat(f.fileno())
    if len(raw)>LIMIT or before.st_mtime_ns != after.st_mtime_ns or before.st_size != after.st_size:
        raise ValueError('unstable or oversized statistics')
    return parse(json.loads(raw), after.st_mtime, clock())

if __name__ == '__main__':
    try:
        print(json.dumps(read(), allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        print(json.dumps(dict(mode='SHADOW',live=False,signal='POOL',error=type(exc).__name__)))
        raise SystemExit(1)
