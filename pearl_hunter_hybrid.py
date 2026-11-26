"""Persistent hybrid SHADOW scheduler. No miner commands or live permits."""
import math
import secrets
import sqlite3
from contextlib import closing

DAY = 86400
HALF = DAY // 2
MAX = 4320
MIN = 1800
OVERHEAD = 180


def for_hybrid(decision, now):
    """Independent forecast gate: delayed accounting can only enable random timing."""
    if not isinstance(decision,dict) or 'hybrid_forecast' not in decision:
        return decision
    blockers=decision.get('blockers')
    if not isinstance(blockers,list) or any(not isinstance(b,str) for b in blockers):
        return decision
    f=decision['hybrid_forecast']
    def fresh(k,limit):
        v=f.get(k)
        return type(v) in (int,float) and math.isfinite(v) and 0<=now-v<=limit
    ok=(type(now) is int and isinstance(f,dict)
        and type(f.get('daily_atoms')) is int and 0<f['daily_atoms']<10**15
        and f['daily_atoms']==decision.get('estimated_daily_atoms')
        and fresh('quote_timestamp',120) and fresh('guard_timestamp',120)
        and fresh('wallet_timestamp',600) and fresh('journal_timestamp',600)
        and f['journal_timestamp']<=f['wallet_timestamp'])
    if not ok:
        return dict(decision,blockers=list(dict.fromkeys(blockers+['income_stale_or_missing'])),strategy={})
    if 'income_stale_or_missing' in blockers:
        return dict(decision,blockers=[b for b in blockers if b!='income_stale_or_missing'],strategy={})
    return decision


def step(path, decision, now, draw=secrets.randbelow, *, manual_window=None):
    out = dict(live=False, signal='POOL', switching_allowed=False, mode='SHADOW',
               strategy='HYBRID', reason='inputs_unconfirmed', virtual_start=False)
    if type(now) is not int or now < 0 or not isinstance(decision, dict):
        return out
    if manual_window is not None and (type(manual_window) is not int or manual_window not in (1980, 3780)):
        return dict(out,reason='invalid_manual_window')
    decision = for_hybrid(decision,now)
    stamp, daily = decision.get('timestamp'), decision.get('estimated_daily_atoms')
    if (decision.get('live') is not False or decision.get('switching_allowed') is not False
            or decision.get('signal') != 'POOL' or decision.get('local_pool_ok') is not True
            or type(stamp) is not int or not 0 <= now-stamp <= 120
            or type(daily) is not int or not 0 < daily < 10**15
            or not isinstance(decision.get('blockers'), list)
            or 'income_stale_or_missing' in decision['blockers']):
        return out
    day, slot = now//DAY*DAY, now//HALF*HALF
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS hybrid_days(day INTEGER PRIMARY KEY, daily INTEGER)')
        db.execute('CREATE TABLE IF NOT EXISTS hybrid_slots(slot INTEGER PRIMARY KEY, due INTEGER, start INTEGER, end INTEGER, cost INTEGER, reason TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS hybrid_clock(id INTEGER PRIMARY KEY, seen INTEGER)')
        last = db.execute('SELECT seen FROM hybrid_clock WHERE id=1').fetchone()
        if last and now < last[0]: return dict(out, reason='clock_reversed')
        db.execute('INSERT OR REPLACE INTO hybrid_clock VALUES (1,?)',(now,))
        db.execute('INSERT OR IGNORE INTO hybrid_days VALUES (?,?)',(day,daily))
        reference = db.execute('SELECT daily FROM hybrid_days WHERE day=?',(day,)).fetchone()[0]
        limit = min(reference,daily)//10
        spent = db.execute('SELECT COALESCE(SUM(cost),0) FROM hybrid_slots WHERE start>=? AND start<?',(day,day+DAY)).fetchone()[0]
        recent = db.execute('SELECT COALESCE(SUM(end-start),0),COALESCE(MAX(end),0) FROM hybrid_slots WHERE end>?',(now-DAY,)).fetchone()
        duration = min(MAX, max(0,8640-recent[0]), max(0,min(limit//2,limit-spent))*DAY//daily)
        if manual_window is not None:
            if duration < manual_window:
                return dict(out,reason='manual_budget_unavailable')
            duration = manual_window
        out.update(daily_limit_atoms=limit, modeled_used_atoms=spent, window_seconds=duration,
                   rolling_charged_seconds=recent[0])
        existing = db.execute('SELECT due,start,end,reason FROM hybrid_slots WHERE slot=?',(slot,)).fetchone()
        if existing is None:
            latest = slot+HALF-(manual_window if manual_window is not None else MAX)
            if now > latest: return dict(out,reason='slot_too_late')
            due = now if manual_window is not None else now + draw(latest-now+1)
            if type(due) is not int or not now<=due<=latest: raise ValueError('invalid random draw')
            db.execute('INSERT INTO hybrid_slots VALUES (?,?,NULL,NULL,NULL,NULL)',(slot,due))
            existing = (due,None,None,None)
        due,start,end,reason = existing
        out.update(random_due=due)
        if start is not None: return dict(out,reason='virtual_active' if now<end else 'slot_used',virtual_end=end)
        if recent[1]>now: return dict(out,reason='virtual_active',virtual_end=recent[1])
        s,m = decision.get('strategy'),decision.get('matched_replay')
        ratio = m.get('efficiency_ratio') if isinstance(m,dict) else None
        analytical = (isinstance(s,dict) and s.get('indicative_opportunity') is True
                      and s.get('operationally_fresh') is True and isinstance(m,dict)
                      and m.get('status')=='exploratory_comparison' and type(ratio) in (int,float)
                      and math.isfinite(ratio) and ratio>1.15)
        if manual_window is None and not analytical and now<due: return dict(out,reason='waiting_random')
        if duration<MIN: return dict(out,reason='daily_or_rolling_limit')
        if now+duration>slot+HALF:
            if manual_window is not None: return dict(out,reason='slot_too_late')
            duration=slot+HALF-now
            if duration<MIN: return dict(out,reason='slot_too_late')
            out['window_seconds']=duration
        cost = (daily*duration+DAY-1)//DAY
        if cost>min(limit//2,limit-spent): raise ValueError('cost overflow')
        reason = 'manual' if manual_window is not None else 'analytical' if analytical else 'random'
        db.execute('UPDATE hybrid_slots SET start=?,end=?,cost=?,reason=? WHERE slot=?',(now,now+duration,cost,reason,slot))
        return dict(out,reason=reason,virtual_start=True,virtual_end=now+duration,
                    modeled_used_atoms=spent+cost,rolling_charged_seconds=recent[0]+duration,
                    productive_seconds=duration-OVERHEAD)
