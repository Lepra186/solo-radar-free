"""Read-only reporting from the real execution ledger; no mining commands."""
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path


def plan_text(root, now=None):
    now = int(time.time()) if now is None else now
    path = Path(root) / 'hybrid-execution.sqlite3'
    prefix = 'Реальное расписание Hunter: '
    if not path.is_file() or path.is_symlink():
        return prefix + 'ещё не создано.'
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=2)) as db:
            row = db.execute('SELECT slot,due,start,end,reason FROM hybrid_slots ORDER BY slot DESC LIMIT 1').fetchone()
        if row is None:
            return prefix+'нет окон.'
        slot,due,start,end,reason = row
        if type(slot) is not int or type(due) is not int or not slot <= due < slot+43200:
            raise ValueError('invalid schedule')
        if not slot <= now < slot+43200:
            return prefix+'новое окно ещё не создано.'
        if start is not None:
            return prefix+'окно зарезервировано; фактический запуск и возврат проверяются отдельно.'
        if now >= due:
            return prefix+'время входа наступило; ожидается выполнение условий.'
        utc = datetime.fromtimestamp(due, timezone.utc)
        local = utc.astimezone(timezone(timedelta(hours=5)))
        return prefix+local.strftime('%d.%m %H:%M:%S')+' по Тюмени ('+utc.strftime('%H:%M:%S')+' UTC). Вход только при выполнении условий.'
    except (OSError, sqlite3.Error, ValueError, TypeError, OverflowError):
        return prefix+'данные недоступны.'
