"""Peryn matured earnings observation, not authorization to spend."""
import argparse
import hashlib
import json
import re
import sqlite3
import time
import subprocess
from contextlib import closing
from datetime import datetime
from decimal import Decimal
from pathlib import Path

def atoms(value):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{1,20}(\.[0-9]{1,8})?',value):
        raise ValueError('invalid PRL amount')
    n=int(Decimal(value)*100000000)
    if n>2**62-1:
        raise ValueError('amount out of range')
    return n

class SnapshotTimeError(ValueError):
    def __init__(self, age):
        super().__init__('stale or future snapshot')
        self.age = age

def parse(data,address,now,*,max_age=120):
    if type(max_age) is not int or not 1<=max_age<=600:
        raise ValueError('invalid age limit')
    if (type(data.get('v')) is not int or data['v']!=1 or data.get('network')!='mainnet'
            or data.get('unit')!='MAC/s' or data.get('address')!=address):
        raise ValueError('invalid identity')
    stamp=datetime.fromisoformat(data['updatedAt'].replace('Z','+00:00'))
    if stamp.tzinfo is None:
        raise SnapshotTimeError(None)
    age=now-stamp.timestamp()
    if not 0<=age<=max_age:
        raise SnapshotTimeError(round(age,3))
    b=data['balance']
    total=atoms(b['paidPrl'])+atoms(b['owedPrl'])
    if total>2**63-1: raise ValueError('amount out of range')
    return int(stamp.timestamp()*1000),total

WINDOW_MS=7*86400*1000

def safe_reason(exc):
    allowed={'invalid PRL amount','amount out of range','invalid identity',
             'stale or future snapshot','nonmonotonic earnings snapshot',
             'invalid address','oversized response'}
    return str(exc) if isinstance(exc,ValueError) and str(exc) in allowed else type(exc).__name__

def record(path,account,stamp,total):
    if type(stamp) is not int or not 0<=stamp<2**63 or type(total) is not int or not 0<=total<2**63:
        raise ValueError('amount out of range')
    with closing(sqlite3.connect(path,timeout=5)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS earnings (account TEXT PRIMARY KEY, ts INTEGER, total INTEGER, baseline INTEGER)')
        db.execute('CREATE TABLE IF NOT EXISTS earnings_events (account TEXT, start_ts INTEGER, end_ts INTEGER, delta INTEGER, PRIMARY KEY(account,end_ts))')
        old=db.execute('SELECT ts,total,baseline FROM earnings WHERE account=?',(account,)).fetchone()
        if old is None:
            db.execute('INSERT INTO earnings VALUES (?,?,?,?)',(account,stamp,total,total))
            delta=0; baseline=total; status='baseline'
        else:
            ts,previous,baseline=old
            if stamp<ts or total<previous or (stamp==ts and total!=previous):
                raise ValueError('nonmonotonic earnings snapshot')
            delta=total-previous
            status='duplicate' if stamp==ts else 'observed'
            if delta:
                db.execute('INSERT INTO earnings_events VALUES (?,?,?,?)',(account,ts,stamp,delta))
            db.execute('UPDATE earnings SET ts=?,total=? WHERE account=?',(stamp,total,account))
        # Keep only complete observation intervals inside the trailing window.
        # This is observed matured account revenue, not verified rig earnings.
        cutoff=stamp-WINDOW_MS
        db.execute('DELETE FROM earnings_events WHERE account=? AND start_ts<?',(account,cutoff))
        observed=db.execute('SELECT COALESCE(SUM(delta),0) FROM earnings_events WHERE account=? AND start_ts>=? AND end_ts<=?',(account,cutoff,stamp)).fetchone()[0]
    fmt=lambda n: format(Decimal(n)/100000000,'.8f')
    return dict(status=status,matured_total_prl=fmt(total),delta_prl=fmt(delta),
                since_baseline_prl=fmt(total-baseline),observed_7d_prl=fmt(observed),
                indicative_10pct_prl=fmt(observed//10),budget_eligible=False,live=False,signal='POOL')

def fetch(address, runner=subprocess.run):
    if not re.fullmatch(r'prl1[a-z0-9]{20,100}',address):
        raise ValueError('invalid address')
    result=runner(['/usr/bin/curl','-q','--fail','--silent','--show-error',
                   '--proto','=https','--max-time','20','--max-filesize','2097152',
                   '--header','Cache-Control: no-cache',
                   'https://app.peryn.ai/api/v1/miner/'+address],
                  capture_output=True,timeout=25,check=True)
    if len(result.stdout)>2097152:
        raise ValueError('oversized response')
    return json.loads(result.stdout)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--wallet-file',type=Path,required=True)
    p.add_argument('--db',type=Path,required=True)
    a=p.parse_args()
    try:
        address=a.wallet_file.read_text().strip()
        if not re.fullmatch(r'prl1[a-z0-9]{20,100}',address):
            raise ValueError('invalid address')
        stamp,total=parse(fetch(address),address,time.time(),max_age=600)
        result=record(a.db,hashlib.sha256(address.encode()).hexdigest(),stamp,total)
        result['snapshot_age_seconds']=round(time.time()-stamp/1000,3)
        result['operationally_fresh']=0<=result['snapshot_age_seconds']<=120
        print(json.dumps(result))
    except SnapshotTimeError as exc:
        print(json.dumps(dict(status='skipped',reason=safe_reason(exc),
                              snapshot_age_seconds=exc.age,budget_eligible=False,live=False,signal='POOL')))
        return 1
    except Exception as exc:
        print(json.dumps(dict(status='unavailable',error=type(exc).__name__,reason=safe_reason(exc),budget_eligible=False,live=False,signal='POOL')))
        return 1
    return 0

if __name__=='__main__':
    raise SystemExit(main())
