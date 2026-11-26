"""Owner-only Telegram menu. Fixed control actions, one poller, persistent offset."""
import fcntl
import os
import re
import time
from pathlib import Path
from pearl_hunter_telegram import ROOT, TOKEN, CHAT, private_read, api, status_text

from pearl_hunter_phone_control import ACTIONS, act, status as control_status
from pearl_hunter_execution_status import plan_text

BUTTONS = {'🟢 Включить авто': '/auto_on', '🔴 Выключить авто': '/auto_off',
           '⛏ Peryn POOL': '/pool', '📊 Статистика': '/status', '💰 Бюджет': '/budget',
           '🎯 Шанс блока': '/chance', '📈 История': '/history',
           '🛡 Защита': '/guard', '🖥 Риг': '/rig', '🕒 План SOLO': '/plan'}
KEYBOARD = {'keyboard': [[{'text': k} for k in list(BUTTONS)[i:i+2]]
                         for i in range(0, len(BUTTONS), 2)],
            'resize_keyboard': True, 'is_persistent': True}


def select_update(updates, owner, offset, now):
    if not isinstance(updates, list):
        raise ValueError('invalid updates')
    selected = None
    stop = None
    control = None
    for u in sorted((u for u in updates if isinstance(u, dict) and
                     type(u.get('update_id')) is int and 0 <= u['update_id'] < 2**53),
                    key=lambda u: u['update_id']):
        if u['update_id'] < offset:
            continue
        offset = u['update_id'] + 1
        m = u.get('message')
        if not isinstance(m, dict): continue
        c, s = m.get('chat'), m.get('from')
        if not isinstance(c, dict) or not isinstance(s, dict): continue
        if c.get('type') != 'private' or c.get('id') != owner or s.get('id') != owner or s.get('is_bot') is not False: continue
        stamp, text = m.get('date'), m.get('text')
        if type(stamp) is not int or not 0 <= now-stamp <= 600 or not isinstance(text, str): continue
        command = BUTTONS.get(text, text)
        if command in ('/auto_off','/pool'):
            stop = command
        elif command == '/auto_on':
            if now-stamp <= 60: control = command
        elif command in ('/start', '/help', *BUTTONS.values()):
            selected = command
    # A stop request wins over start and statistics in the same batch.
    return offset, stop or control or selected


def reply(root, command, report=status_text, telemetry=None):
    if command in ACTIONS:
        return act(root,command)
    if command in ('/start', '/help'):
        return '💎 Pearl SOLO Hunter\n'+control_status(root)+'\nВыбери раздел. Ручной SOLO пока недоступен.'
    if command == '/plan':
        return control_status(root)+'\n'+plan_text(root)
    if command == '/rig':
        try:
            if telemetry is None:
                from pearl_hunter_telemetry import read
                telemetry = read
            d = telemetry()
            rates = d['gpu_ths']
            return '🖥 Риг | показания HiveOS\n' + '\n'.join(f'GPU {i}: {v:.2f} TH/s' for i,v in enumerate(rates)) + f"\nВсего: {d['total_ths']:.2f} TH/s\nЕдиницы сети не подтверждены."
        except Exception:
            return 'Свежая телеметрия рига недоступна.'
    full = report(root)
    if command == '/status': return control_status(root)+'\n'+plan_text(root)+'\n\nСправочный отчёт SHADOW:\n'+full
    prefixes = {'/budget': ('Виртуальный резерв:', 'Расчётный доход', 'Расчётное окно:', 'Резерв по новому журналу', 'Минимум для сессии', 'Не хватает до минимума', 'Финансовый допуск:', 'Гибрид'),
                '/chance': ('Шанс блока', 'Преимущество стратегии'),
                '/history': ('История:', 'Охват истории:', 'Проверенные следующие', 'Преимущество стратегии'),
                '/guard': ('Peryn:', '• ', 'Автоматический SOLO')}
    lines = [line for line in full.splitlines() if line.startswith(prefixes.get(command, ('\x00',)))]
    if not lines or 'Возраст отчёта:' not in full:
        return full
    return '💎 Pearl Hunter | SHADOW\n' + '\n'.join(lines)


def poll(root, request=api, renderer=reply, clock=time.time):
    token, raw = private_read(root/TOKEN), private_read(root/CHAT)
    if not re.fullmatch(r'[1-9][0-9]{0,15}', raw): raise ValueError('invalid chat')
    owner = int(raw)
    with (root/'telegram-menu.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = root/'telegram-menu.offset'
        try:
            value = private_read(path)
            if not re.fullmatch(r'[0-9]{1,16}', value): raise ValueError('invalid offset')
            offset = int(value)
        except FileNotFoundError:
            offset = 0
        updates = request(token, 'getUpdates', {'offset':offset,'limit':100,'timeout':0,'allowed_updates':['message']})
        next_offset, command = select_update(updates,owner,offset,int(clock()))
        if next_offset != offset:
            # Persist before sending: at most one reply per batch, no replay after crash.
            import tempfile
            fd, temp = tempfile.mkstemp(dir=root, prefix='.telegram-offset-')
            try:
                with os.fdopen(fd,'w') as f:
                    f.write(str(next_offset)); f.flush(); os.fsync(f.fileno())
                os.replace(temp,path)
                directory = os.open(root,os.O_RDONLY|os.O_DIRECTORY)
                try: os.fsync(directory)
                finally: os.close(directory)
            finally:
                if os.path.exists(temp): os.unlink(temp)
        if command is not None:
            request(token,'sendMessage',{'chat_id':owner,'text':renderer(root,command),'reply_markup':KEYBOARD})
        return command is not None


if __name__ == '__main__':
    try:
        poll(ROOT)
    except Exception:
        print('Pearl menu: poll unavailable', flush=True)
        raise SystemExit(1)
