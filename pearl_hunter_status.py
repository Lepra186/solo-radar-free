"""Read-only human-readable status of the installed shadow service."""
import hashlib
import json
import math
import sqlite3
import subprocess
import time
from contextlib import closing
from pathlib import Path

BLOCKERS = {
    'automatic_executor_unaccepted': 'Исполнитель не принят',
    'real_watchdog_unaccepted': 'Реальный аварийный возврат не принят',
    'network_unverified': 'Нет подтверждённого сетевого консенсуса',
    'rig_units_unverified': 'Единицы хешрейта рига не подтверждены',
    'income_stale_or_missing': 'Доходность устарела или недоступна',
    'budget_unverified': 'Реальный бюджет не подтверждён',
    'insufficient_indicative_reserve': 'Недостаточно виртуального резерва',
    'pool_not_confirmed': 'Работа Peryn не подтверждена',
    'session_quote_unavailable': 'Расчёт сессии недоступен',
}


def latest_report(lines):
    for line in reversed(lines.splitlines()):
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict) and value.get('mode') == 'SHADOW':
            return value
    return {}


def history(root):
    try:
        account = hashlib.sha256((root/'peryn.wallet').read_text().strip().encode()).hexdigest()
        path = root/('strategy-'+account+'.sqlite3')
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=3)) as db:
            count, oldest, newest = db.execute('SELECT COUNT(*), MIN(stamp), MAX(stamp) FROM strategy_history').fetchone()
        return count, oldest, newest
    except (OSError, sqlite3.Error, ValueError):
        return None, None, None


def render(report, now, samples=(None, None, None)):
    lines = ['Pearl SOLO Hunter | SHADOW', 'Автоматический SOLO не принят и не разрешён.']
    stamp = report.get('timestamp')
    if (report.get('live') is not False or report.get('switching_allowed') is not False
            or report.get('signal') != 'POOL' or report.get('status') != 'observed'
            or type(stamp) is not int or not 0 <= now-stamp <= 240):
        lines.append('Свежий безопасный отчёт отсутствует; текущий режим майнера неизвестен.')
        return '\n'.join(lines)
    d = report.get('supervisor')
    if not isinstance(d, dict) or d.get('live') is not False or d.get('switching_allowed') is not False or d.get('signal') != 'POOL':
        lines.append('Решение контроллера отсутствует или некорректно.')
        return '\n'.join(lines)
    lines.append(f'Возраст отчёта: {now-stamp} сек.')
    lines.append('Peryn: подтверждён' if d.get('local_pool_ok') is True else 'Peryn: не подтверждён')
    for key, label in [('remaining_shadow_atoms','Виртуальный резерв'),('estimated_daily_atoms','Расчётный доход в сутки')]:
        v = d.get(key)
        lines.append(f'{label}: {v//100000000}.{v%100000000:08d} PRL' if type(v) is int and v >= 0 else f'{label}: нет данных')
    hybrid = report.get('hybrid')
    if isinstance(hybrid,dict) and hybrid.get('live') is False and hybrid.get('switching_allowed') is False and hybrid.get('signal')=='POOL':
        lines.append('Гибрид: 10% расчётного дохода; только симуляция')
        for key,label in (('daily_limit_atoms','Гибрид — лимит упущенного дохода'),('modeled_used_atoms','Гибрид — смоделированная упущенная выгода')):
            v=hybrid.get(key)
            lines.append(f'{label}: {v//100000000}.{v%100000000:08d} PRL' if type(v) is int and v>=0 else f'{label}: нет данных')
        seconds=hybrid.get('rolling_charged_seconds')
        if type(seconds) is int and seconds>=0:
            lines.append(f'Гибрид — учтено за 24 ч: {seconds//60} из 144 мин.')
        reasons={'waiting_random':'ожидание случайного времени','random':'виртуальная случайная сессия','analytical':'виртуальная аналитическая сессия','virtual_active':'виртуальная сессия идёт','slot_used':'сессия этой половины суток уже учтена','daily_or_rolling_limit':'достигнут лимит','inputs_unconfirmed':'нет свежих данных','slot_too_late':'окно пропущено','clock_reversed':'изменилось системное время','hybrid_unavailable':'планировщик недоступен'}
        lines.append('Гибрид — состояние: '+reasons.get(hybrid.get('reason'),'неизвестно'))
        due=hybrid.get('random_due')
        if hybrid.get('reason')=='waiting_random' and type(due) is int and due>=now:
            lines.append('Гибрид — случайный вход не ранее: '+time.strftime('%H:%M UTC',time.gmtime(due)))
        lines.append('Старый накопительный бюджет ниже — справочное сравнение.')
    admission = report.get('admission')
    if isinstance(admission,dict) and admission.get('live') is False and admission.get('switching_allowed') is False:
        for key,label in (('remaining_atoms','Резерв по новому журналу (оценка)'),('minimum_atoms','Минимум для сессии (оценка)'),('missing_atoms','Не хватает до минимума')):
            v=admission.get(key)
            lines.append(f'{label}: {v//100000000}.{v%100000000:08d} PRL' if type(v) is int and v>=0 else f'{label}: нет данных')
        lines.append('Финансовый допуск: не разрешён')
        conditions=admission.get('conditions',[])
        if 'history_warmup' in conditions: lines.append('Стратегия: накопление истории')
        if 'matched_cost_validation_missing' in conditions: lines.append('Стратегия: сравнение с равным бюджетом ещё не выполнено')
    window = d.get('indicative_window_seconds')
    lines.append(f'Расчётное окно: {window//60} мин. (не разрешение)' if type(window) is int and window >= 0 else 'Расчётное окно: нет данных')
    count, oldest, newest = samples
    if type(count) is int and count >= 0:
        lines.append(f'История: {count} замеров; минимум 48 и 24 часа для сравнения')
        if count and type(oldest) is int and type(newest) is int and 0 <= oldest <= newest <= now:
            lines.append(f'Охват истории: {(newest-oldest)/3600:.1f} ч.; последний замер {now-newest} сек. назад')
    else:
        lines.append('История: база ещё не создана или недоступна')
    s = d.get('strategy')
    if isinstance(s, dict):
        p = s.get('probability_30m')
        if type(p) in (int,float) and math.isfinite(p) and 0 <= p <= 1:
            lines.append(f'Шанс блока за 30 мин. (справочно): {p*100:.5f}%')
    v = d.get('strategy_validation')
    if isinstance(v, dict):
        a,b = v.get('selected_outcomes'),v.get('ordinary_outcomes')
        if type(a) is int and type(b) is int and a >= 0 and b >= 0:
            lines.append(f'Проверенные следующие интервалы: выбранных {a}, обычных {b}')
        if v.get('status') != 'indicative_comparison':
            lines.append('Преимущество стратегии: пока не подтверждено')
        else:
            lines.append('Есть сравнительная оценка; прибыльность не доказана')
    m = d.get('matched_replay')
    if isinstance(m,dict) and m.get('live') is False and m.get('switching_allowed') is False:
        n,a,b=m.get('samples'),m.get('selected_complete'),m.get('ordinary_complete')
        if all(type(x) is int and x>=0 for x in (n,a,b)):
            lines.append(f'Сравнение при равных затратах: {n} замеров; сессии {a}/{b}')
            ratio=m.get('efficiency_ratio')
            if m.get('status')=='exploratory_comparison' and type(ratio) in (int,float) and math.isfinite(ratio) and ratio>=0:
                lines.append(f'Модельная эффективность: {ratio:.3f}x; прибыльность не доказана')
            else:
                lines.append('Модельная эффективность: недостаточно полных данных')
    blockers = d.get('blockers')
    if isinstance(blockers, list):
        lines.extend('• '+BLOCKERS.get(b,'Неизвестное ограничение') for b in blockers if isinstance(b,str))
    return '\n'.join(lines)


def main():
    try:
        r = subprocess.run(['/usr/bin/journalctl','-u','pearl-hunter-shadow.service','-n','200','-o','cat','--no-pager'], capture_output=True,text=True,timeout=10,check=True)
        report = latest_report(r.stdout)
    except (OSError,subprocess.SubprocessError):
        report = {}
    print(render(report,int(time.time()),history(Path('/opt/pearl-hunter'))))


if __name__ == '__main__':
    main()
