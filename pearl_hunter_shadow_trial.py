"""Prospective simulated reservation only, never a live permit."""
from pearl_hunter_prl_ledger import cycle


def trial(path, account, decision, economics, network, now, reserve=cycle):
    result=dict(mode='SHADOW',live=False,signal='POOL',switching_allowed=False,
                virtual_reservation_made=False,reason='no_indicative_opportunity')
    s=decision.get('strategy',{})
    if s.get('status')!='indicative_comparison' or s.get('indicative_opportunity') is not True:
        return result
    if (decision.get('live') is not False or decision.get('switching_allowed') is not False
            or decision.get('signal')!='POOL' or decision.get('local_pool_ok') is not True
            or decision.get('timestamp')!=now or decision.get('history_regime')!='legacy'
            or s.get('live') is not False or s.get('candidate') is not False
            or s.get('operationally_fresh') is not True or s.get('history_only') is not False
            or economics.get('live') is not False or economics.get('operationally_fresh') is not True):
        return dict(result,reason='shadow_inputs_unconfirmed')
    stamps=[economics.get(k) for k in ('wallet_timestamp','journal_timestamp','quote_timestamp')]
    if any(type(t) is not int or not 0<=now-t<=120 for t in stamps):
        return dict(result,reason='shadow_inputs_stale')
    c=decision.get('network_crosscheck',{})
    points=[p for p in network.get('sources',[]) if p.get('source')=='Peryn' and p.get('eligible') is True and p.get('unit')=='MAC/s']
    if (network.get('live') is not False or c.get('live') is not False
            or c.get('status')!='numerically_close' or len(points)!=1):
        return dict(result,reason='shadow_crosscheck_missing')
    p=points[0]
    if (type(p.get('provider_timestamp')) is not int or not 0<=now-p['provider_timestamp']<=120
            or type(p.get('height')) is not int or type(c.get('peryn_height')) is not int
            or abs(p['height']-c['peryn_height'])>2):
        return dict(result,reason='shadow_crosscheck_mismatch')
    daily=economics.get('daily_atoms')
    if type(daily) is not int or not 0<daily<2**62:
        return dict(result,reason='shadow_quote_invalid')
    if type(decision.get('indicative_window_seconds')) is not int or decision['indicative_window_seconds']<1800:
        return dict(result,reason='insufficient_shadow_reserve')
    r=reserve(path,account,now,daily_atoms=daily,candidate=True)
    made=r['reason']=='shadow_reserved'
    return dict(result,reason=r['reason'],virtual_reservation_made=made,
                remaining_shadow_atoms=r['remaining_shadow_atoms'],
                spent_shadow_atoms=r['spent_shadow_atoms'],window_seconds=r['window_seconds'],
                cost_atoms=r['cost_atoms'])
