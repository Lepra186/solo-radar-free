"""Atomic, single-use commissioning ticket prototype. Never a live permit.
Not imported by the service or the real executor. Use only a disposable DB.
"""
import hashlib
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from pearl_hunter_cost_cap import evaluate, OVERHEAD


def identity(account, boot, plan, now):
    if (not isinstance(account,str) or not re.fullmatch(r'[0-9a-f]{64}',account)
            or not isinstance(plan,str) or not re.fullmatch(r'[0-9a-f]{64}',plan)
            or not isinstance(boot,str) or not re.fullmatch(r'[0-9a-f-]{36}',boot)
            or type(now) is not int or not 0<=now<2**53):
        raise ValueError('invalid ticket identity')


def issue(path, account, boot, plan, now, daily_atoms):
    identity(account,boot,plan,now)
    token=secrets.token_hex(32)
    digest=hashlib.sha256(token.encode()).hexdigest()
    def attach(db,start,end,cost):
        db.execute('CREATE TABLE IF NOT EXISTS commissioning_tickets (digest TEXT PRIMARY KEY, account TEXT, boot TEXT, plan TEXT, issued INTEGER, deadline INTEGER, cost INTEGER, consumed INTEGER NOT NULL DEFAULT 0, UNIQUE(account,issued))')
        db.execute('INSERT INTO commissioning_tickets VALUES (?,?,?,?,?,?,?,0)',(digest,account,boot,plan,start,end,cost))
    report=evaluate(path,account,now,daily_atoms,reserve=True,on_reserve=attach)
    return dict(report,kind='LAB_ONLY',ticket=token if report['candidate_reserved'] else None)


def consume(path, token, account, boot, plan, now):
    identity(account,boot,plan,now)
    result=dict(kind='LAB_ONLY',live=False,signal='POOL',switching_allowed=False,accepted=False,productive_seconds=0)
    if not isinstance(token,str) or not re.fullmatch(r'[0-9a-f]{64}',token):
        return result
    digest=hashlib.sha256(token.encode()).hexdigest()
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=rw',uri=True,timeout=5)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT account,boot,plan,issued,deadline,cost,consumed FROM commissioning_tickets WHERE digest=?',(digest,)).fetchone()
        if row is None or row[6]!=0:
            return result
        a,b,p,issued,end,cost,_=row
        # Every presented ticket is consumed, including a rejected one.
        db.execute('UPDATE commissioning_tickets SET consumed=1 WHERE digest=?',(digest,))
        reservation=db.execute('SELECT end,cost FROM candidate_costs WHERE account=? AND start=?',(a,issued)).fetchone()
        if (a,b,p)!=(account,boot,plan) or not 0<=now-issued<=60 or reservation!=(end,cost) or end-now<=OVERHEAD:
            return result
        return dict(result,accepted=True,productive_seconds=end-now-OVERHEAD,deadline=end,cost_atoms=cost)
