"""Candidate accounting cap. No miner control or live authorization."""
import sqlite3
from contextlib import closing
from pathlib import Path

DAY = 86400
TTL = 7 * DAY
MAX_WINDOW = 7200
MIN_WINDOW = 1800
OVERHEAD = 180


def evaluate(path, account, now, daily_atoms, *, reserve=False, on_reserve=None):
    if (type(now) is not int or not 0 <= now < 2**53 or
            type(daily_atoms) is not int or not 0 < daily_atoms < 2**62 or
            type(reserve) is not bool or not isinstance(account, str) or not account
            or (on_reserve is not None and (not reserve or not callable(on_reserve)))):
        raise ValueError('invalid input')
    # A 25% margin is an estimate, not a guarantee of actual lost revenue.
    rate = (daily_atoms * 5 + 3) // 4
    uri = Path(path).resolve().as_uri() + ('?mode=rw' if reserve else '?mode=ro')
    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db, db:
        if reserve:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS candidate_costs(account TEXT, start INTEGER, end INTEGER, cost INTEGER, PRIMARY KEY(account,start))')
        head = db.execute('SELECT stamp,seen,ok FROM evidence_head WHERE account=?',(account,)).fetchone()
        fresh = bool(head and head[2] == 1 and 0 <= now-head[0]/1000 <= 120 and 0 <= now-head[1] <= 180)
        # Count only credit that survives the maximum proposed session.
        gross = db.execute('SELECT COALESCE(SUM(delta),0) FROM evidence_credit WHERE account=? AND start>=? AND end<=?',(account,(now+MAX_WINDOW-TTL)*1000,now*1000)).fetchone()[0]
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='candidate_costs'").fetchone()
        spent, active, last = (0, 0, None)
        if exists:
            spent,active = db.execute('SELECT COALESCE(SUM(cost),0),COALESCE(MAX(end),0) FROM candidate_costs WHERE account=? AND end>?',(account,now-TTL)).fetchone()
            last = db.execute('SELECT MAX(start) FROM candidate_costs WHERE account=?',(account,)).fetchone()[0]
        if last is not None and now < last:
            raise ValueError('clock reversed')
        cap = gross // 10
        available = max(0, cap-spent)
        window = min(MAX_WINDOW, available*DAY//rate) if fresh and active<=now else 0
        if window < MIN_WINDOW: window = 0
        cost = (rate*window+DAY-1)//DAY
        reserved = bool(reserve and window)
        if reserved:
            db.execute('INSERT INTO candidate_costs VALUES (?,?,?,?)',(account,now,now+window,cost))
            if on_reserve is not None:
                on_reserve(db,now,now+window,cost)
            spent += cost
            available -= cost
        reason = 'account_evidence_stale' if not fresh else 'reservation_active' if active>now else 'candidate_reserved' if reserved else 'estimate_only' if window else 'insufficient_candidate_cap'
        return dict(live=False, switching_allowed=False, budget_eligible=False, signal='POOL',
                    reason=reason, evidence_fresh=fresh, cap_atoms=cap, charged_atoms=spent,
                    remaining_atoms=available, proposed_window_seconds=window,
                    productive_seconds=max(0,window-OVERHEAD), cost_atoms=cost,
                    candidate_reserved=reserved, estimated_daily_upper_atoms=rate)
