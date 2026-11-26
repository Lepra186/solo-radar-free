"""Integrated shadow supervisor: consumes real observations; never changes mining."""
import argparse
import hashlib
import json
import math
import sqlite3
import time
from pathlib import Path

def combine(network, economy, ledger, guard, now):
    blockers=['automatic_executor_unaccepted','real_watchdog_unaccepted']
    def safe(obj):
        return isinstance(obj,dict) and obj.get('live') is False
    n=network if safe(network) else {}
    e=economy if safe(economy) else {}
    l=ledger if safe(ledger) else {}
    g=guard if safe(guard) else {}
    def fresh(stamp,limit):
        return type(stamp) in (int,float) and math.isfinite(stamp) and 0<=now-stamp<=limit
    if not fresh(n.get('timestamp'),120) or n.get('reason')!='consensus_ready_but_rig_and_income_unverified':
        blockers.append('network_unverified')
    if n.get('rig',{}).get('network_units_verified') is not True:
        blockers.append('rig_units_unverified')
    if not fresh(g.get('checked_at'),120) or g.get('status')!='monitoring' or g.get('active_config')!='POOL':
        blockers.append('pool_not_confirmed')
    if e.get('operationally_fresh') is not True or l.get('operationally_fresh') is not True:
        blockers.append('income_stale_or_missing')
    if e.get('budget_eligible') is not True:
        blockers.append('budget_unverified')
    session=None
    reserve=l.get('remaining_shadow_atoms')
    daily=e.get('daily_atoms')
    if type(reserve) is int and reserve>=0 and type(daily) is int and daily>0:
        from pearl_hunter_session import estimate
        session=estimate(reserve,daily)
        if not session['window_seconds']:
            blockers.append('insufficient_indicative_reserve')
    else:
        blockers.append('session_quote_unavailable')
    return dict(mode='SHADOW',live=False,signal='POOL',switching_allowed=False,
                timestamp=now,local_pool_ok='pool_not_confirmed' not in blockers,
                remaining_shadow_atoms=reserve,estimated_daily_atoms=daily,
                indicative_window_seconds=session['window_seconds'] if session else None,
                blockers=blockers,virtual_reservation_made=False,
                hybrid_forecast=dict(daily_atoms=daily, quote_timestamp=e.get('quote_timestamp'),
                    wallet_timestamp=e.get('wallet_timestamp'), journal_timestamp=e.get('journal_timestamp'),
                    guard_timestamp=g.get('checked_at')))

def step(root, profiles):
    from pearl_hunter_readiness import latest
    from pearl_hunter_live_economics import report
    from pearl_hunter_prl_ledger import cycle
    from pearl_hunter_local_guard import check
    from pearl_hunter_local_preflight import inspect
    from pearl_hunter_telemetry import read
    root=Path(root)
    # Fetch indicative economics, then take the local observations close to decision time.
    crosscheck={}
    try:
        full_report=report(root)
        economics=full_report.get('economics',{})
        crosscheck=full_report.get('network_crosscheck',{})
    except Exception:
        economics={}
    try:
        row=latest(root/'rig-data/rig_snapshots.sqlite3',
                   'SELECT payload FROM snapshots ORDER BY ts DESC LIMIT 1')
        network=json.loads(row[0]) if row else {}
    except (OSError,ValueError,sqlite3.Error):
        network={}
    account=None
    try:
        account=hashlib.sha256((root/'peryn.wallet').read_text().strip().encode()).hexdigest()
        ledger=cycle(root/'earnings.sqlite3',account,int(time.time()),candidate=False)
    except (OSError,ValueError,sqlite3.Error):
        ledger={}
    guard=check(profiles,inspect,read)
    now=int(time.time())
    decision=combine(network,economics,ledger,guard,now)
    decision['network_crosscheck']=crosscheck
    from pearl_hunter_regime import history_gate, history_path
    regime, regime_status=history_gate(root,network,now)
    decision['history_regime']=regime
    decision['history_regime_status']=regime_status
    if regime is None:
        decision['strategy']={'status':regime_status,'candidate':False}
        decision['strategy_validation']={'status':'fork_history_suspended','live':False,'switching_allowed':False}
        return decision
    try:
        from pearl_hunter_strategy_history import observe
        if account is None or not decision['local_pool_ok']:
            decision['strategy']={'status':'local_pool_or_account_unconfirmed','candidate':False}
        else:
            decision['strategy']=observe(history_path(root,account,regime),network,economics,now)
    except Exception as exc:
        decision['strategy']={'status':'unavailable','error':type(exc).__name__,'candidate':False}
    # Validate historical decisions against the subsequent observed bucket.
    # Keep validation available even when this cycle has no fresh score.
    try:
        from pearl_hunter_strategy_validation import from_db
        if account is not None:
            decision['strategy_validation']=from_db(history_path(root,account,regime))
    except Exception as exc:
        decision['strategy_validation']={'status':'unavailable','error':type(exc).__name__,
                                         'live':False,'switching_allowed':False}
    try:
        from pearl_hunter_matched import from_db as matched
        if account is not None:
            decision['matched_replay']=matched(history_path(root,account,regime))
    except Exception as exc:
        decision['matched_replay']=dict(live=False,switching_allowed=False,model_only=True,status='history_unavailable',error=type(exc).__name__)
    # Prospective simulation only: no process control and no live permit.
    try:
        from pearl_hunter_shadow_trial import trial
        if account is not None:
            simulated=trial(root/'earnings.sqlite3',account,decision,economics,network,now)
            decision['shadow_trial']=simulated
            decision['virtual_reservation_made']=simulated['virtual_reservation_made']
            if 'remaining_shadow_atoms' in simulated:
                decision['remaining_shadow_atoms']=simulated['remaining_shadow_atoms']
                from pearl_hunter_session import estimate
                decision['indicative_window_seconds']=estimate(simulated['remaining_shadow_atoms'],economics['daily_atoms'])['window_seconds']
    except Exception as exc:
        decision['shadow_trial']={'live':False,'switching_allowed':False,'reason':'trial_unavailable','error':type(exc).__name__}
    return decision

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path('/opt/pearl-hunter'))
    p.add_argument('--profiles',type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(step(a.root,a.profiles),allow_nan=False))

if __name__=='__main__':
    main()
