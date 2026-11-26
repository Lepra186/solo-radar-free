"""Read-only causal next-bucket validation of advisory scores, not realized profit."""
import math
import sqlite3
import statistics
from contextlib import closing
from pathlib import Path

BUCKET = 900
TTL = 604800


def validate(rows):
    prior = []
    chosen = []
    ordinary = []
    pending = None
    last = None
    for bucket, stamp, score in rows:
        if (type(bucket) is not int or type(stamp) is not int or bucket < 0
                or bucket % BUCKET or not bucket <= stamp < bucket + BUCKET
                or type(score) not in (float, int) or not math.isfinite(score) or score <= 0
                or (last is not None and bucket <= last)):
            raise ValueError('invalid history')
        # Score the prior decision with the next bucket only. Never bridge gaps.
        if pending is not None and bucket == pending[0] + BUCKET:
            (chosen if pending[1] else ordinary).append(score)
        prior = [(t, s) for t, s in prior if t >= stamp - TTL]
        ready = len(prior) >= 48 and stamp-prior[0][0] >= 86400
        pending = (bucket, score >= 1.15 * statistics.median(s for _, s in prior)) if ready else None
        prior.append((stamp, score))
        last = bucket
    a = statistics.mean(chosen) if chosen else None
    b = statistics.mean(ordinary) if ordinary else None
    return dict(live=False, switching_allowed=False, model_only=True,
                status='indicative_comparison' if len(chosen)>=30 and len(ordinary)>=30 else 'insufficient_outcomes',
                selected_outcomes=len(chosen), ordinary_outcomes=len(ordinary),
                selected_next_score=a, ordinary_next_score=b,
                next_bucket_ratio=a/b if a is not None and b is not None else None,
                interpretation='next-bucket score proxy; not realized returns or budget-matched replay')


def from_db(path):
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro', uri=True, timeout=3)) as db:
            rows=db.execute('SELECT bucket,stamp,score FROM strategy_history ORDER BY bucket').fetchall()
        return validate(rows)
    except (OSError, sqlite3.Error, ValueError, OverflowError):
        return dict(live=False, switching_allowed=False, model_only=True, status='history_unavailable')
