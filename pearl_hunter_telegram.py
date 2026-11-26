"""Opt-in Telegram status delivery. No miner control or existing bot changes."""
import argparse
import getpass
import json
import os
import re
import secrets
import stat
import subprocess
import time
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path('/opt/pearl-hunter')
TOKEN = 'telegram.token'
CHAT = 'telegram.chat'

class TelegramError(RuntimeError):
    pass

class PairError(RuntimeError):
    pass

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def private_read(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'r') as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid != os.geteuid() or s.st_mode & 0o077:
            raise ValueError('private file required')
        value = f.read(4097).strip()
    if not value or len(value) > 4096:
        raise ValueError('invalid private value')
    return value


def private_create(path, value):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), 'w') as f:
        f.write(value+'\n'); f.flush(); os.fsync(f.fileno())


def api(token, method, payload, opener=None):
    if not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]{20,}', token) or method not in ('getUpdates','sendMessage','getMe','getWebhookInfo'):
        raise ValueError('invalid API request')
    req = urllib.request.Request('https://api.telegram.org/bot'+token+'/'+method,
        data=json.dumps(payload).encode(), headers={'Content-Type':'application/json'}, method='POST')
    try:
        if opener is None:
            opener = urllib.request.build_opener(NoRedirect()).open
        with opener(req, timeout=15) as response:
            raw = response.read(1048577)
        if len(raw) > 1048576:
            raise ValueError('oversized response')
        d = json.loads(raw)
        if not isinstance(d,dict) or d.get('ok') is not True:
            raise ValueError('rejected')
        return d['result']
    except urllib.error.HTTPError as exc:
        code = exc.code if type(exc.code) is int and 100 <= exc.code <= 599 else 0
        raise TelegramError(f'Telegram HTTP {code} ({method})') from None
    except Exception:
        raise TelegramError('Telegram API unavailable or rejected') from None


def paired_chat(updates, code):
    if not isinstance(updates,list):
        raise ValueError('invalid updates')
    ids=set()
    for update in updates:
        if not isinstance(update,dict): continue
        m=update.get('message',{})
        if not isinstance(m,dict) or m.get('text') != '/pair '+code: continue
        chat=m.get('chat',{}); sender=m.get('from',{})
        if (isinstance(chat,dict) and isinstance(sender,dict) and chat.get('type')=='private'
                and type(chat.get('id')) is int and chat['id']>0 and sender.get('id')==chat['id']
                and sender.get('is_bot') is False):
            ids.add(chat['id'])
    if len(ids)!=1: raise ValueError('pairing not confirmed')
    return ids.pop()


def bot_identity(token, request=api):
    if not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]{20,}', token):
        raise PairError('Неверный формат токена.')
    bot = request(token,'getMe',{})
    name = bot.get('username') if isinstance(bot,dict) else None
    if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_]{1,64}',name):
        raise PairError('Не удалось подтвердить имя бота.')
    webhook = request(token,'getWebhookInfo',{})
    if not isinstance(webhook,dict) or not isinstance(webhook.get('url'),str):
        raise PairError('Не удалось проверить webhook.')
    if webhook['url']:
        raise PairError('У бота включён webhook. Проверь, что токен принадлежит новому боту; webhook не изменён.')
    return name


def pair(root):
    if (root/TOKEN).exists() or (root/CHAT).exists():
        raise PairError('Локальные файлы доступа уже существуют; не перезаписываю их.')
    token=getpass.getpass('Token нового бота (ввод скрыт): ').strip()
    name=bot_identity(token)
    print('Открой https://t.me/'+name+' и нажми START.', flush=True)
    code=secrets.token_hex(8)
    print('Отправь новому боту в личном чате: /pair '+code, flush=True)
    input('После отправки нажми Enter: ')
    for attempt in range(4):
        updates=api(token,'getUpdates',{'limit':100,'timeout':0,'allowed_updates':['message']})
        try:
            chat=paired_chat(updates,code)
            break
        except ValueError:
            if attempt==3:
                raise PairError('Код не найден в личном чате нового бота. Нажми START и отправь новый код при повторной привязке.') from None
            time.sleep(2)
    api(token,'sendMessage',{'chat_id':chat,'text':'Pearl Hunter: подключение подтверждено. Режим SHADOW.'})
    private_create(root/TOKEN,token)
    private_create(root/CHAT,str(chat))


def status_text(root):
    from pearl_hunter_status import latest_report, render, history
    try:
        r=subprocess.run(['/usr/bin/journalctl','-u','pearl-hunter-shadow.service','-n','200','-o','cat','--no-pager'], capture_output=True,text=True,timeout=10,check=True)
        report=latest_report(r.stdout)
    except (OSError,subprocess.SubprocessError):
        report={}
    return render(report,int(time.time()),history(root))


def deliver(root, text_fn=status_text, request=api):
    token=private_read(root/TOKEN)
    chat=private_read(root/CHAT)
    if not re.fullmatch(r'[1-9][0-9]{0,15}',chat):
        raise ValueError('invalid chat')
    return request(token,'sendMessage',{'chat_id':int(chat),'text':text_fn(root)})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['pair','send'])
    a=p.parse_args()
    try:
        if a.action=='pair': pair(ROOT)
        else: deliver(ROOT)
        print('TELEGRAM OK')
        return 0
    except (TelegramError, PairError) as exc:
        print('TELEGRAM ERROR: '+str(exc))
        return 1
    except Exception:
        print('TELEGRAM ERROR: проверь подключение, личный чат и локальные файлы доступа.')
        return 1

if __name__=='__main__':
    raise SystemExit(main())
