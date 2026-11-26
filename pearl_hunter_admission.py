"""Read-only combined admission diagnostics; cannot authorize real mining."""
import math

def assess(decision, cap, now):
    result=dict(live=False,signal='POOL',switching_allowed=False,
                status='blocked',missing_atoms=None,minimum_atoms=None,
                remaining_atoms=None,conditions=[])
    def safe(x):
        return isinstance(x,dict) and x.get('live') is False and x.get('switching_allowed') is False and x.get('signal')=='POOL'
    if not safe(decision) or not safe(cap) or type(now) is not int:
        return dict(result,conditions=['invalid_observation'])
    stamp=decision.get('timestamp')
    if type(stamp) is not int or not 0<=now-stamp<=120:
        return dict(result,conditions=['stale_observation'])
    conditions=[]
    blockers=decision.get('blockers')
    if not isinstance(blockers,list) or any(not isinstance(b,str) for b in blockers):
        return dict(result,conditions=['invalid_observation'])
    conditions.extend(blockers)
    if decision.get('local_pool_ok') is not True:
        conditions.append('pool_not_confirmed')
    rate=cap.get('estimated_daily_upper_atoms')
    remaining=cap.get('remaining_atoms')
    if type(rate) is int and rate>0 and type(remaining) is int and remaining>=0:
        minimum=(rate*1800+86399)//86400
        result.update(minimum_atoms=minimum,remaining_atoms=remaining,missing_atoms=max(0,minimum-remaining))
    else:
        conditions.append('candidate_cap_unavailable')
    if cap.get('evidence_fresh') is not True:
        conditions.append('account_evidence_stale')
    window=cap.get('proposed_window_seconds')
    if type(window) is not int or not 1800<=window<=7200 or result['missing_atoms']!=0:
        conditions.append('candidate_window_unavailable')
    s=decision.get('strategy')
    if not isinstance(s,dict) or s.get('status')!='indicative_comparison':
        conditions.append('history_warmup')
    elif s.get('indicative_opportunity') is not True or s.get('operationally_fresh') is not True:
        conditions.append('no_fresh_opportunity')
    v=decision.get('strategy_validation')
    ratio=v.get('next_bucket_ratio') if isinstance(v,dict) else None
    if (not isinstance(v,dict) or v.get('status')!='indicative_comparison'
            or any(type(v.get(k)) is not int or v[k]<30 for k in ('selected_outcomes','ordinary_outcomes'))
            or type(ratio) not in (float,int) or not math.isfinite(ratio) or ratio<=1):
        conditions.append('strategy_advantage_unconfirmed')
    # The proxy comparison is not a matched-cost strategy validation.
    conditions.append('matched_cost_validation_missing')
    # No acceptance or production permit can be generated from advisory data.
    conditions.append('live_admission_not_implemented')
    return dict(result,conditions=list(dict.fromkeys(conditions)))
