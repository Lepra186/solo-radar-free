"""Fixed owner-menu actions. Never executes a miner or arbitrary shell command."""
import os
import subprocess
from pearl_hunter_telegram import private_read, private_create

ENABLE='hybrid.enabled'
READY='hybrid.telegram-control'
HOLD='hybrid.hold'
ATTEMPT='hybrid.commissioning-attempted'
FULL='hybrid.full'
ACTIONS=('/auto_on','/auto_off','/pool')


def timer_active():
    try:
        return subprocess.run(['/usr/bin/systemctl','is-active','--quiet','pearl-hunter-controller.timer'],
                              timeout=5,check=False).returncode==0
    except (OSError,subprocess.SubprocessError):
        return False


def valid(root,name,value):
    try: return private_read(root/name)==value
    except (OSError,ValueError): return False


def sync(root):
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)


def status(root):
    if os.path.lexists(root/HOLD):
        return 'Управление: текущая сессия или защитная блокировка; возврат проверяется.'
    if valid(root,ENABLE,'HYBRID-10-PERCENT'):
        if os.path.lexists(root/ATTEMPT) and not valid(root,FULL,'HYBRID-FULL'):
            return 'Управление: испытательная попытка использована; нужна приёмка.'
        return 'Управление: автоматика разрешена; активный пул проверяется отдельно.'
    return 'Управление: автоматика выключена.'


def act(root,command,timer=timer_active):
    if command in ('/auto_off','/pool'):
        (root/ENABLE).unlink(missing_ok=True)
        sync(root)
        return ('Автоматика отключена. Если Hunter сейчас в SOLO, разрешение отозвано; '
                'ожидаем подтверждения возврата на Peryn. Ручной полётный лист HiveOS не меняется.')
    if command!='/auto_on':
        raise ValueError('unknown action')
    if not valid(root,READY,'TELEGRAM-CONTROL-READY'):
        return 'Включение с телефона пока не разрешено локальной настройкой.'
    if os.path.lexists(root/HOLD):
        return 'Включение заблокировано: сессия или аварийное состояние ещё не проверены.'
    if os.path.lexists(root/ATTEMPT) and not valid(root,FULL,'HYBRID-FULL'):
        return 'Испытательная попытка уже использована. Нужна приёмка.'
    if not timer():
        return 'Таймер Hunter не активен. Автоматика не включена.'
    if not valid(root,ENABLE,'HYBRID-10-PERCENT'):
        try: private_create(root/ENABLE,'HYBRID-10-PERCENT')
        except FileExistsError: return 'Файл разрешения уже существует, требуется проверка.'
        sync(root)
    return 'Автоматика разрешена. Hunter проверит условия и расписание; SOLO не запускается этой кнопкой немедленно.'
