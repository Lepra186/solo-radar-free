"""Atomic PRL shadow reservation journal. Never authorizes real mining."""
import argparse
import hashlib
import json
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

TTL = 604800
MAX_WINDOW = 7200
MIN_WINDOW = 1800


def cycle(path, account, now, daily_atoms=None, candidate=False):
    if (type(now) is not int or not 0 <= now < 2**53 or
            not isinstance(account, str) or not re.fullmatch(r'[0-9a-f]{64}', account) or
            type(candidate) is not bool):
        raise ValueError('invalid input')
    if candidate and (type(daily_atoms) is not int or not 0 < daily_atoms < 2**62):
        raise ValueError('invalid rate')
    # The income collector and this journal share the same SQLite transaction lock.
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=rw', uri=True, timeout=5)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS shadow_prl_reservations (account TEXT, start INTEGER, end INTEGER, cost INTEGER, PRIMARY KEY(account,start))')
        last=db.execute('SELECT MAX(start) FROM shadow_prl_reservations WHERE account=?',(account,)).fetchone()[0]
        if last is not None and now<last:
            raise ValueError('clock reversed')
        row=db.execute('SELECT ts FROM earnings WHERE account=?',(account,)).fetchone()
        age=now-row[0]/1000 if row else None
        fresh=age is not None and 0<=age<=120
        # Full intervals must still be within seven days at the end of the longest session.
        # Keep charges for seven days after their end: conservative, no premature reuse.
        # Actual POOL income overlapping a simulated SOLO window is not
        # credited to the counterfactual budget (discard the entire overlap).
        credit=db.execute('SELECT COALESCE(SUM(e.delta),0) FROM earnings_events e WHERE e.account=? AND e.start_ts>=? AND e.end_ts<=? AND NOT EXISTS (SELECT 1 FROM shadow_prl_reservations s WHERE s.account=e.account AND s.start*1000<e.end_ts AND s.end*1000>e.start_ts)',(account,(now+MAX_WINDOW-TTL)*1000,now*1000)).fetchone()[0]//10
        spent,active=db.execute('SELECT COALESCE(SUM(cost),0), COALESCE(MAX(end),0) FROM shadow_prl_reservations WHERE account=? AND end>?',(account,now-TTL)).fetchone()
        available=max(0,credit-spent)
        window=0; cost=0; reason='observe_only'
        if candidate:
            if not fresh: reason='stale_income'
            elif active>now: reason='reservation_active'
            else:
                window=min(MAX_WINDOW,available*86400//daily_atoms)
                if window<MIN_WINDOW:
                    window=0; reason='insufficient_reserve'
                else:
                    cost=(daily_atoms*window+86399)//86400
                    db.execute('INSERT INTO shadow_prl_reservations VALUES (?,?,?,?)',(account,now,now+window,cost))
                    available-=cost; spent+=cost; reason='shadow_reserved'
        return dict(mode='SHADOW',live=False,signal='POOL',switching_allowed=False,
                    reason=reason,credit_atoms=credit,spent_shadow_atoms=spent,
                    remaining_shadow_atoms=available,window_seconds=window,cost_atoms=cost,
                    income_age_seconds=age,operationally_fresh=fresh)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path('/opt/pearl-hunter'))
    a=p.parse_args()
    try:
        account=hashlib.sha256((a.root/'peryn.wallet').read_text().strip().encode()).hexdigest()
        # No CLI option for candidate: the live strategy has not passed acceptance.
        print(json.dumps(cycle(a.root/'earnings.sqlite3',account,int(time.time()))))
    except (OSError,ValueError,sqlite3.Error) as exc:
        print(json.dumps(dict(mode='SHADOW',live=False,signal='POOL',switching_allowed=False,error=type(exc).__name__)))
        return 1
    return 0

if __name__=='__main__':
    raise SystemExit(main())
