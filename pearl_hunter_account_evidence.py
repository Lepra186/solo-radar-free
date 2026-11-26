"""Prospective account evidence journal; never creates a live permit."""
import hashlib
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

TTL=604800
MAX_GAP=180
MAX_AGE=600

def observe(path, account, identity, stamp, total, now, qualified):
    if not all(type(x) is int and 0<=x<2**62 for x in (stamp,total,now)):
        raise ValueError('invalid observation')
    if type(qualified) is not bool or not isinstance(identity,str) or not isinstance(account,str):
        raise ValueError('invalid identity')
    qualified=qualified and 0<=now*1000-stamp<=MAX_AGE*1000
    with closing(sqlite3.connect(path,timeout=5)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS evidence_head(account TEXT PRIMARY KEY, identity TEXT, stamp INTEGER, total INTEGER, seen INTEGER, ok INTEGER)')
        db.execute('CREATE TABLE IF NOT EXISTS evidence_credit(account TEXT, start INTEGER, end INTEGER, delta INTEGER, PRIMARY KEY(account,end))')
        old=db.execute('SELECT identity,stamp,total,seen,ok FROM evidence_head WHERE account=?',(account,)).fetchone()
        delta=0
        if old:
            ident,prev,amount,seen,ok=old
            if now<seen or stamp<prev or total<amount or (stamp==prev and total!=amount):
                raise ValueError('nonmonotonic evidence')
            if (qualified and ok and ident==identity and 0<now-seen<=MAX_GAP
                    and prev<stamp and stamp-prev<=MAX_AGE*1000
                    and prev>= (seen-MAX_AGE)*1000):
                delta=total-amount
                if delta:
                    db.execute('INSERT INTO evidence_credit VALUES (?,?,?,?)',(account,prev,stamp,delta))
            # An invalid duplicate permanently breaks continuity until a new provider timestamp.
            if stamp==prev:
                qualified=qualified and bool(ok) and ident==identity and now-seen<=MAX_GAP
        db.execute('INSERT OR REPLACE INTO evidence_head VALUES (?,?,?,?,?,?)',(account,identity,stamp,total,now,int(qualified)))
        db.execute('DELETE FROM evidence_credit WHERE account=? AND start<?',(account,(now-TTL)*1000))
        gross=db.execute('SELECT COALESCE(SUM(delta),0) FROM evidence_credit WHERE account=? AND start>=? AND end<=?',(account,(now-TTL)*1000,now*1000)).fetchone()[0]
    return dict(live=False,signal='POOL',switching_allowed=False,budget_eligible=False,
                evidence_qualified=qualified,observed_delta_atoms=delta,observed_gross_atoms=gross,
                indicative_10pct_atoms=gross//10,reason='prospective_sampled_account_evidence')

def collect(root,address,data,stamp,total):
    from pearl_hunter_account_check import assess
    from pearl_hunter_process_target import choose,get_rows
    root=Path(root)
    now=int(time.time())
    identity='unconfirmed'
    qualified=False
    try:
        row=choose(get_rows('/proc'))
        args=(Path('/proc')/str(row['pid'])/'cmdline').read_bytes().rstrip(bytes([0])).decode('ascii').split(chr(0))[1:]
        report=assess(args,address,data,now)
        age=now-stamp/1000
        # Do not attribute provider snapshots preceding this miner process.
        process_age=time.monotonic()-row['start']/os.sysconf('SC_CLK_TCK')
        qualified=all(report[k] is True for k in ('local_peryn','pps_default_config','api_account_match','single_worker_visible','worker_match','recent_pool_share')) and 0<=age<=MAX_AGE and age+2<=process_age
        if choose(get_rows('/proc'))!=row: qualified=False
        boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        identity=hashlib.sha256((boot+':'+str(row['pid'])+':'+str(row['start'])+':'+str(args)).encode()).hexdigest()
    except (OSError,ValueError,TypeError,KeyError):
        qualified=False
    return observe(root/'account-evidence.sqlite3',hashlib.sha256(address.encode()).hexdigest(),identity,stamp,total,now,qualified)
