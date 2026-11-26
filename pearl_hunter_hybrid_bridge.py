"""Candidate hybrid handoff. No CLI, miner commands or production enablement."""
import re
import secrets
from pathlib import Path
from pearl_hunter_hybrid import step, MIN, MAX, for_hybrid

ENTRY = 60
RETURN = 120


def safe(x):
    return (isinstance(x, dict) and x.get('live') is False
            and x.get('signal') == 'POOL' and x.get('switching_allowed') is False)


def identity(boot, plan, mono):
    return (isinstance(boot, str) and re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', boot)
            and isinstance(plan, str) and re.fullmatch(r'[0-9a-f]{64}', plan)
            and type(mono) is int and 0 <= mono < 2**53)


def claim(path, report, now, mono, boot, plan, draw=secrets.randbelow, *, manual_window=None):
    """Reserve a candidate window before arming; never use the shadow DB."""
    out = dict(live=False, signal='POOL', switching_allowed=False, permit=None,
               reason='inputs_unconfirmed')
    path = Path(path)
    if path.name != 'hybrid-execution.sqlite3' or path.is_symlink():
        raise ValueError('separate execution ledger required')
    if not identity(boot, plan, mono) or type(now) is not int or now < 0 or not safe(report):
        return out
    stamp = report.get('timestamp')
    d, e = report.get('supervisor'), report.get('account_evidence')
    if (report.get('status') != 'observed' or type(stamp) is not int or not 0 <= now-stamp <= 120
            or not safe(d) or not safe(e) or e.get('evidence_qualified') is not True
            or d.get('history_regime') != 'legacy'
            or d.get('history_regime_status') not in ('fork_height_not_configured', 'before_configured_fork')):
        return out
    d = for_hybrid(d,now)
    blockers = d.get('blockers')
    if not isinstance(blockers, list) or any(not isinstance(b, str) for b in blockers):
        return out
    allowed = {'automatic_executor_unaccepted', 'real_watchdog_unaccepted', 'network_unverified',
               'rig_units_unverified', 'budget_unverified', 'insufficient_indicative_reserve'}
    if set(blockers)-allowed:
        return out
    # Random timing does not depend on unverified network units. Analytical
    # priority remains disabled while either network/rig units are unverified.
    if {'network_unverified', 'rig_units_unverified'} & set(blockers):
        d = dict(d, strategy={})
    schedule = step(path, d, now, draw, manual_window=manual_window)
    if schedule.get('virtual_start') is not True:
        return dict(out, reason=schedule['reason'])
    window = schedule['window_seconds']
    permit = dict(kind='HYBRID', boot=boot, plan=plan, issued=mono,
                  expires=mono+ENTRY, hard_stop=mono+window-RETURN, window=window)
    return dict(out, reason=schedule['reason'], permit=permit, reserved_seconds=window)


def remaining(permit, boot, plan, mono, *, entry=True):
    if not identity(boot, plan, mono) or not isinstance(permit, dict):
        return 0
    if set(permit) != {'kind','boot','plan','issued','expires','hard_stop','window'}:
        return 0
    i,e,h,w = (permit[k] for k in ('issued','expires','hard_stop','window'))
    if (permit['kind'] != 'HYBRID' or permit['boot'] != boot or permit['plan'] != plan
            or any(type(x) is not int for x in (i,e,h,w)) or not 0 <= i <= mono
            or not MIN <= w <= MAX or e != i+ENTRY or h != i+w-RETURN
            or (entry and mono > e) or mono >= h):
        return 0
    # Leave 120s for recovery, and charge the full possible entry delay.
    return min(h-mono, w-ENTRY-RETURN)
