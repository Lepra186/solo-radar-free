"""One bounded observation cycle for systemd. No miner commands or live authorization."""
import argparse
import fcntl
import hashlib
import json
import time
from pathlib import Path


def observe(root, profiles, network, earnings, supervisor):
    result = dict(mode='SHADOW', live=False, signal='POOL', switching_allowed=False)
    root = Path(root)
    with (root/'shadow-cycle.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return dict(result, status='busy')
        stages = {}
        for name, fn, args in (('network', network, (root,)),
                               ('earnings', earnings, (root,)),
                               ('supervisor', supervisor, (root, profiles))):
            try:
                value = fn(*args)
                if not isinstance(value, dict) or value.get('live') is not False or value.get('signal') != 'POOL' or value.get('switching_allowed', False) is not False:
                    raise ValueError('unsafe report')
                stages[name] = value
            except Exception as exc:
                stages[name] = dict(live=False, signal='POOL', error=type(exc).__name__)
        decision = stages['supervisor']
        try:
            from pearl_hunter_cost_cap import evaluate
            account = hashlib.sha256((root/'peryn.wallet').read_text().strip().encode()).hexdigest()
            cap = evaluate(root/'account-evidence.sqlite3',account,int(time.time()),decision['estimated_daily_atoms'])
            if decision.get('local_pool_ok') is not True or 'income_stale_or_missing' in decision.get('blockers',[]):
                cap['proposed_window_seconds']=0
                cap['productive_seconds']=0
                cap['cost_atoms']=0
                cap['reason']='operational_inputs_unconfirmed'
        except Exception as exc:
            cap = dict(live=False,budget_eligible=False,reason='candidate_cap_unavailable',error=type(exc).__name__)
        from pearl_hunter_admission import assess
        admission = assess(decision,cap,int(time.time()))
        try:
            from pearl_hunter_hybrid import step as hybrid_step
            hybrid = hybrid_step(root/'hybrid-shadow.sqlite3',decision,int(time.time()))
        except Exception as exc:
            hybrid = dict(live=False,signal='POOL',switching_allowed=False,reason='hybrid_unavailable',error=type(exc).__name__)
        return dict(result, status='observed', timestamp=int(time.time()), candidate_cost_cap=cap, admission=admission, hybrid=hybrid,
                    network_status=stages['network'].get('reason', stages['network'].get('error')),
                    earnings_status=stages['earnings'].get('status', stages['earnings'].get('error')),
                    account_evidence=stages['earnings'].get('account_evidence'),
                    supervisor=decision)


def collect_network(root):
    from pearl_hunter_rig_shadow import step
    return step(root/'rig-data')


def collect_earnings(root):
    from pearl_hunter_earnings import fetch, parse, record
    address = (root/'peryn.wallet').read_text().strip()
    data = fetch(address)
    stamp, total = parse(data, address, time.time(), max_age=600)
    result = record(root/'earnings.sqlite3', hashlib.sha256(address.encode()).hexdigest(), stamp, total)
    try:
        from pearl_hunter_account_evidence import collect
        result['account_evidence']=collect(root,address,data,stamp,total)
    except Exception as exc:
        result['account_evidence']=dict(live=False,budget_eligible=False,error=type(exc).__name__)
    return result


def main():
    from pearl_hunter_supervisor import step
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=Path('/opt/pearl-hunter'))
    p.add_argument('--profiles', type=Path, required=True)
    a = p.parse_args()
    try:
        result = observe(a.root, a.profiles, collect_network, collect_earnings, step)
        print(json.dumps(result, allow_nan=False), flush=True)
    except Exception as exc:
        print(json.dumps(dict(mode='SHADOW', live=False, signal='POOL', switching_allowed=False, error=type(exc).__name__)), flush=True)
        return 1
    return 0 if result['status']=='observed' else 2


if __name__ == '__main__':
    raise SystemExit(main())
