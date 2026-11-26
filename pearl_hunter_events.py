"""Read-only journal notifications; never touches mining permits or profiles."""
import json
import re
import sqlite3
import subprocess
import time
from contextlib import closing
from pathlib import Path

CANDIDATE='pearl-hunter-solo-candidate.service'
CONTROLLER='pearl-hunter-controller.service'
RECOVERY='pearl-hunter-recovery.service'
SGR=re.compile(r'\x1b\[[0-9;:]*m')
SHARE=re.compile(r'\[pearlhash\]\s+GPU\s+[01]\s+Share accepted\s*\(',re.I)
FAILURES={'restart_unconfirmed','recovery_unconfirmed','restore_unconfirmed','solo_unconfirmed','controller_error'}


def message(value):
    if isinstance(value,list):
        if len(value)>16384 or any(type(x) is not int or not 0<=x<=255 for x in value): return ''
        try: value=bytes(value).decode('utf-8')
        except UnicodeError: return ''
    return SGR.sub('',value) if isinstance(value,str) and len(value)<=16384 else ''


def events(rows, since, now):
    found={}
    for row in rows:
        if not isinstance(row,dict): continue
        inv=row.get('_SYSTEMD_INVOCATION_ID')
        if not isinstance(inv,str) or not re.fullmatch(r'[0-9a-f]{32}',inv) or inv=='0'*32: continue
        try: stamp=int(row['__REALTIME_TIMESTAMP'])/1e6
        except (KeyError,TypeError,ValueError,OverflowError): continue
        if not since<=stamp<=now: continue
        unit=row.get('_SYSTEMD_UNIT'); msg=message(row.get('MESSAGE'))
        if unit==CANDIDATE and SHARE.search(msg):
            kind='solo'; text='🎯 HeroMiners SOLO: получена принятая шара. Сессия подтверждена по журналу.'
        elif unit==CONTROLLER:
            try: result=json.loads(msg)
            except ValueError: continue
            if not isinstance(result,dict): continue
            outcome=result.get('controller')
            if outcome=='pool_recovered':
                kind='return'; text='✅ Peryn: контроллер подтвердил восстановление майнинга и успешную SOLO-сессию.'
            elif isinstance(outcome,str) and outcome in FAILURES:
                kind='warning'; text='⚠️ Hunter: проверка сессии не пройдена ('+outcome+'). Следующий запуск заблокирован; проверь риг.'
            else: continue
        elif unit==RECOVERY:
            try: result=json.loads(msg)
            except ValueError: continue
            if not isinstance(result,dict): continue
            outcome=result.get('emergency_recovery')
            if outcome=='pool_verified':
                kind='emergency_return'; text='✅ Аварийное восстановление: майнинг Peryn подтверждён. Автоматика выключена.'
            elif isinstance(outcome,str) and (outcome in ('restore_unconfirmed','pool_unconfirmed') or outcome.startswith('recovery_error_')):
                kind='emergency_warning'; text='⚠️ Аварийный возврат не подтверждён. Проверь риг. Автоматика заблокирована.'
            else: continue
        else: continue
        key=inv+':'+kind
        if key not in found or stamp<found[key][0]: found[key]=(stamp,text)
    return sorted((stamp,key,text) for key,(stamp,text) in found.items())


def read_journal(since):
    r=subprocess.run(['/usr/bin/journalctl','-b','--since=@'+str(int(since)), '-u',CANDIDATE,'-u',CONTROLLER,'-u',RECOVERY,'-o','json','--no-pager','-n','3000'],capture_output=True,text=True,timeout=10,check=True)
    if len(r.stdout)>8_000_000: raise ValueError('journal oversized')
    return [json.loads(line) for line in r.stdout.splitlines()]


def poll(path, send, read=read_journal, clock=time.time):
    now=int(clock())
    with closing(sqlite3.connect(path,timeout=3)) as db:
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY, since INTEGER)')
            db.execute('CREATE TABLE IF NOT EXISTS sent(key TEXT PRIMARY KEY, stamp REAL)')
            db.execute('INSERT OR IGNORE INTO settings VALUES (1,?)',(now,))
        start=db.execute('SELECT since FROM settings WHERE id=1').fetchone()[0]
        if now<start: return 0
        count=0
        for stamp,key,text in events(read(max(start,now-7200)),max(start,now-7200),now):
            with db:
                db.execute('BEGIN IMMEDIATE')
                if db.execute('SELECT 1 FROM sent WHERE key=?',(key,)).fetchone(): continue
                send(text)
                db.execute('INSERT INTO sent VALUES (?,?)',(key,stamp))
                count+=1
        with db: db.execute('DELETE FROM sent WHERE stamp<?',(now-86400,))
    return count


def main():
    from pearl_hunter_telegram import ROOT,TOKEN,CHAT,private_read,api
    token=private_read(ROOT/TOKEN); chat=private_read(ROOT/CHAT)
    if not re.fullmatch(r'[1-9][0-9]{0,15}',chat): raise ValueError('invalid chat')
    def send(text): api(token,'sendMessage',{'chat_id':int(chat),'text':text})
    print('EVENTS SENT:',poll(Path('/var/lib/pearl-hunter-events/events.sqlite3'),send))

if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('EVENTS UNAVAILABLE:',type(exc).__name__)
        raise SystemExit(1)
