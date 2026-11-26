"""Prospective single-source shadow strategy; never authorizes or reserves."""
import math
import sqlite3
import statistics
from contextlib import closing

TTL=604800
BUCKET=900


def observe(path, network, economics, now):
    result=dict(live=False,signal='POOL',switching_allowed=False,
                status='missing_comparable_data',candidate=False)
    if type(now) is not int or now<0:
        raise ValueError('invalid time')
    try:
        if network.get('live') is not False or economics.get('live') is not False:
            return result
        points=[s for s in network['sources'] if s.get('source')=='Peryn' and s.get('eligible') is True and s.get('unit')=='MAC/s']
        if len(points)!=1:
            return dict(result,reason='peryn_history_or_network_missing')
        if economics.get('operationally_fresh') is not True:
            # Only advisory history may use delayed account estimates.
            # Require explicit absolute timestamps, never infer age from arrival.
            stamps=[economics.get(k) for k in ('wallet_timestamp','journal_timestamp','quote_timestamp')]
            if any(type(t) is not int for t in stamps) or not all(0<=now-t<=limit for t,limit in zip(stamps,(600,600,120))):
                return dict(result,reason='account_or_quote_not_fresh_enough')
        elif 'quote_timestamp' in economics and (type(economics['quote_timestamp']) is not int or not 0<=now-economics['quote_timestamp']<=120):
            return dict(result,reason='quote_not_fresh')
        p=points[0]; stamp=p['provider_timestamp']
        if type(stamp) is not int or not 0<=now-stamp<=120:
            return result
        daily=economics['daily_atoms']
        if type(daily) is not int or daily<=0:
            return result
        rate=float(economics['account_rate_macs']); net=float(p['network_rate']); blocks=float(p['blocks_per_day'])
        if not all(math.isfinite(x) for x in (rate,net,blocks)) or not 0<rate<=net or blocks<=0:
            return result
        expected=rate/net*blocks
        score=expected/(daily/100000000)
        if not math.isfinite(score) or score<=0:
            return result
    except (KeyError,TypeError,ValueError,OverflowError,AttributeError):
        return result
    bucket=stamp//BUCKET*BUCKET
    with closing(sqlite3.connect(path,timeout=5)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS strategy_history (bucket INTEGER PRIMARY KEY, stamp INTEGER, score REAL)')
        latest=db.execute('SELECT MAX(stamp) FROM strategy_history').fetchone()[0]
        if latest is not None and stamp<latest:
            return dict(result,status='clock_or_source_reversed')
        db.execute('DELETE FROM strategy_history WHERE stamp<?',(stamp-TTL,))
        history=db.execute('SELECT stamp,score FROM strategy_history WHERE bucket<? ORDER BY stamp',(bucket,)).fetchall()
        db.execute('INSERT OR IGNORE INTO strategy_history VALUES (?,?,?)',(bucket,stamp,score))
        db.execute('CREATE TABLE IF NOT EXISTS matched_history (bucket INTEGER PRIMARY KEY, stamp INTEGER, daily INTEGER, expected REAL)')
        db.execute('DELETE FROM matched_history WHERE stamp<?',(stamp-TTL,))
        db.execute('INSERT OR IGNORE INTO matched_history VALUES (?,?,?,?)',(bucket,stamp,daily,expected))
    baseline=statistics.median(s for _,s in history) if history else None
    ready=len(history)>=48 and stamp-history[0][0]>=86400
    ratio=score/baseline if baseline and baseline>0 else None
    return dict(result,status='indicative_comparison' if ready else 'history_warmup',
                history_samples=len(history),baseline_blocks_per_prl=baseline,
                operationally_fresh=economics.get('operationally_fresh') is True,
                history_only=economics.get('operationally_fresh') is not True,
                expected_blocks_per_prl=score,relative_efficiency=ratio,
                probability_30m=-math.expm1(-expected*1620/86400),
                probability_2h=-math.expm1(-expected*7020/86400),
                indicative_opportunity=bool(ready and ratio is not None and ratio>=1.15),
                assumptions='Peryn account rate proxy; PPS+ quote; 180s overhead; one source only')
