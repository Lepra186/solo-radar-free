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

def parse(data,address,now):
    if (type(data.get('v')) is not int or data['v']!=1 or data.get('network')!='mainnet'
            or data.get('unit')!='MAC/s' or data.get('address')!=address):
        raise ValueError('invalid identity')
    stamp=datetime.fromisoformat(data['updatedAt'].replace('Z','+00:00'))
    if stamp.tzinfo is None or not 0<=now-stamp.timestamp()<=120:
        raise ValueError('stale or future snapshot')
    b=data['balance']
    total=atoms(b['paidPrl'])+atoms(b['owedPrl'])
    if total>2**63-1: raise ValueError('amount out of range')
    return int(stamp.timestamp()*1000),total

def record(path,account,stamp,total):
    with closing(sqlite3.connect(path,timeout=5)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS earnings (account TEXT PRIMARY KEY, ts INTEGER, total INTEGER, baseline INTEGER)')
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
            db.execute('UPDATE earnings SET ts=?,total=? WHERE account=?',(stamp,total,account))
    fmt=lambda n: format(Decimal(n)/100000000,'.8f')
    return dict(status=status,matured_total_prl=fmt(total),delta_prl=fmt(delta),
                since_baseline_prl=fmt(total-baseline),budget_eligible=False,live=False,signal='POOL')

def fetch(address, runner=subprocess.run):
    if not re.fullmatch(r'prl1[a-z0-9]{20,100}',address):
        raise ValueError('invalid address')
    result=runner(['/usr/bin/curl','-q','--fail','--silent','--show-error',
                   '--proto','=https','--max-time','20','--max-filesize','2097152',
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
        stamp,total=parse(fetch(address),address,time.time())
        print(json.dumps(record(a.db,hashlib.sha256(address.encode()).hexdigest(),stamp,total)))
    except Exception as exc:
        print(json.dumps(dict(status='unavailable',error=type(exc).__name__,budget_eligible=False,live=False,signal='POOL')))
        return 1
    return 0

if __name__=='__main__':
    raise SystemExit(main())
