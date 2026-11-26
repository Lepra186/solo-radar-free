"""Causal, equal modeled cost replay. Advisory only; no mining permits."""
import math
import sqlite3
import statistics
from contextlib import closing
from pathlib import Path

BUCKET = 900
MAX_WINDOW = 7200
TTL = 604800
BUDGET = 10_000_000  # 0.1 PRL per modeled session
OVERHEAD = 180


def replay(rows):
    points = {}
    for bucket, stamp, daily, expected in rows:
        if (type(bucket) is not int or type(stamp) is not int or bucket < 0
                or bucket % BUCKET or not bucket <= stamp < bucket+BUCKET
                or type(daily) is not int or not 0 < daily < 2**62
                or type(expected) not in (float,int) or not math.isfinite(expected)
                or not 0 < expected <= 1e9 or bucket in points):
            raise ValueError('invalid replay point')
        points[bucket] = (stamp,daily,expected)
    last_bucket = max(points,default=-1)
    prior = []
    groups = {True: [], False: []}
    missing = {True: 0, False: 0}
    capped = {True: 0, False: 0}
    pending = 0
    for bucket, (stamp,daily,expected) in sorted(points.items()):
        prior = [(t,s) for t,s in prior if t>=stamp-TTL]
        score = expected/daily
        ready = len(prior)>=48 and stamp-prior[0][0]>=86400
        # Fixed non-overlapping two-hour opportunities. Decide using only prior/current data.
        if ready and (bucket+BUCKET)%MAX_WINDOW==0:
            selected = score >= 1.15*statistics.median(s for _,s in prior)
            remaining = BUDGET*86400
            elapsed = 0.0
            intensity = 0.0
            for offset in range(BUCKET,MAX_WINDOW+1,BUCKET):
                point = points.get(bucket+offset)
                if point is None:
                    if bucket+offset>last_bucket:
                        pending += 1
                    else:
                        missing[selected] += 1
                    break
                _,rate,blocks = point
                used = min(BUCKET*rate,remaining)
                seconds = used/rate
                # Charge all downtime; model both switches at the beginning.
                productive = max(0,elapsed+seconds-OVERHEAD)-max(0,elapsed-OVERHEAD)
                intensity += blocks*productive/86400
                elapsed += seconds
                remaining -= used
                if remaining == 0:
                    groups[selected].append(intensity)
                    break
            else:
                capped[selected] += 1
        prior.append((stamp,score))
    a,b = groups[True],groups[False]
    # Match the number of completed sessions in chronological order, without sorting by outcome.
    n=min(len(a),len(b))
    x,y=sum(a[:n]),sum(b[:n])
    ready=n>=10 and not any(missing.values()) and not any(capped.values())
    return dict(live=False,switching_allowed=False,model_only=True,
                status='exploratory_comparison' if ready else 'insufficient_or_incomplete',
                pending_sessions=pending,samples=len(points),selected_complete=len(a),ordinary_complete=len(b),
                selected_missing=missing[True],ordinary_missing=missing[False],
                selected_capped=capped[True],ordinary_capped=capped[False],
                matched_sessions=n,matched_cost_atoms=n*BUDGET,
                selected_expected_blocks=x,ordinary_expected_blocks=y,
                efficiency_ratio=x/y if y>0 else None,
                assumptions='0.1 PRL fixed modeled cost per session; next bucket proxies; 180s overhead; no realized rewards')


def from_db(path):
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=3)) as db:
            rows=db.execute('SELECT bucket,stamp,daily,expected FROM matched_history ORDER BY bucket').fetchall()
        return replay(rows)
    except (OSError,sqlite3.Error,ValueError,OverflowError):
        return dict(live=False,switching_allowed=False,model_only=True,status='history_unavailable')
