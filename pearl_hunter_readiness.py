"""Read-only acceptance summary; never authorizes mining writes."""
import json
import sqlite3
import time
from contextlib import closing
from decimal import Decimal
from pathlib import Path


def latest(path, sql, params=()):
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro', uri=True, timeout=3)) as db:
        return db.execute(sql, params).fetchone()


def summarize(network, income, guard, now):
    blockers=['automated_local_switch_untested','real_watchdog_untested','spendable_budget_unverified']
    age=now-network['timestamp'] if network else None
    fresh=age is not None and 0<=age<=120
    if not fresh or network.get('reason')!='consensus_ready_but_rig_and_income_unverified':
        blockers.append('network_consensus_unverified')
    if not fresh or network.get('rig',{}).get('network_units_verified') is not True:
        blockers.append('rig_network_units_unverified')
    if guard.get('status')!='monitoring' or guard.get('active_config')!='POOL':
        blockers.append('local_pool_preflight_failed')
    income_age=now-income[0]/1000 if income else None
    if income_age is None or not 0<=income_age<=120:
        blockers.append('earnings_snapshot_stale_or_missing')
    cap=income[1]//10 if income and income_age is not None and 0<=income_age<=120 else None
    return dict(mode='SHADOW',live=False,switching_allowed=False,signal='POOL',
                network_age_seconds=age,income_age_seconds=round(income_age,1) if income_age is not None else None,
                indicative_reserve_prl=format(Decimal(cap)/100000000,'.8f') if cap is not None else None,
                historical_indicative_reserve_prl=format(Decimal(income[1]//10)/100000000,'.8f') if income and income_age is not None and income_age>=0 else None,
                local_pool_ok=guard.get('status')=='monitoring' and guard.get('active_config')=='POOL',
                blockers=blockers)


def main():
    import argparse
    import hashlib
    from pearl_hunter_local_guard import check
    from pearl_hunter_local_preflight import inspect
    from pearl_hunter_telemetry import read
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profiles',type=Path,required=True)
    args=parser.parse_args()
    root=Path('/opt/pearl-hunter')
    now=int(time.time())
    try:
        row=latest(root/'rig-data/rig_snapshots.sqlite3','SELECT payload FROM snapshots ORDER BY ts DESC LIMIT 1')
        network=json.loads(row[0]) if row else None
    except (OSError,ValueError,sqlite3.Error):
        network=None
    try:
        account=hashlib.sha256((root/'peryn.wallet').read_text().strip().encode()).hexdigest()
        income=latest(root/'earnings.sqlite3','SELECT e.ts, COALESCE((SELECT SUM(delta) FROM earnings_events WHERE account=e.account AND start_ts>=? AND end_ts<=e.ts),0) FROM earnings e WHERE e.account=?',((now-7*86400)*1000,account))
    except (OSError,ValueError,sqlite3.Error):
        income=None
    guard=check(args.profiles,inspect,read)
    print(json.dumps(summarize(network,income,guard,now),allow_nan=False))

if __name__=='__main__':
    main()
