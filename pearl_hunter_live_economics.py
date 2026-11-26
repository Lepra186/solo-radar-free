"""Read-only economics and independent chain probe. No authorization or miner writes."""
import argparse
import hashlib
import json
import subprocess
import time
from decimal import Decimal, ROUND_CEILING
from pathlib import Path
from pearl_hunter_earnings import fetch, parse
from pearl_hunter_quote import peryn_pps_quote, decimal_positive
from pearl_hunter_readiness import latest
from pearl_hunter_session import estimate

POOL_URL='https://app.peryn.ai/api/v1/pool'
CHAIN_URL='https://pearlchain.live/api/explorer/stats'

def public_json(url):
    if url not in (POOL_URL,CHAIN_URL):
        raise ValueError('unknown endpoint')
    r=subprocess.run(['/usr/bin/curl','-q','-fsS','--proto','=https',
                      '--max-time','20','--max-filesize','2097152',
                      '--header','Cache-Control: no-cache',url],
                     capture_output=True,check=True,timeout=25)
    if len(r.stdout)>2097152: raise ValueError('oversized response')
    return json.loads(r.stdout)

def chain_probe(data):
    h=data['blockHeight']
    if type(h) is not int or h<=0: raise ValueError('invalid chain height')
    return dict(height=h,network_rate=str(decimal_positive(data['networkHashPs'])),
                provider_freshness_verified=False,units_verified=False,eligible=False)

def economics(wallet, address, pool, income, now):
    stamp,total=parse(wallet,address,now,max_age=600)
    if type(wallet.get('workersOnline')) is not int or wallet['workersOnline']!=1 or wallet.get('workersOffline')!=0:
        raise ValueError('wallet not single active worker')
    rate=max(decimal_positive(wallet['hashrate1h']),decimal_positive(wallet['hashrate24h']))
    quote=peryn_pps_quote(pool,now,rate)
    daily=int((Decimal(quote['estimated_net_prl_per_day'])*100000000).to_integral_value(rounding=ROUND_CEILING))
    if not income or not 0<=now-income[0]/1000<=600 or income[1]!=total or income[0]>stamp:
        raise ValueError('income journal not current')
    reserve=income[2]//10
    result=estimate(reserve,daily)
    result.update(wallet_timestamp=stamp//1000,
                  journal_timestamp=income[0]//1000,
                  quote_timestamp=quote['provider_timestamp'],
                  wallet_age_seconds=round(now-stamp/1000,3),
                  journal_age_seconds=round(now-income[0]/1000,3),
                  operationally_fresh=0<=now-stamp/1000<=120 and 0<=now-income[0]/1000<=120,
                  account_rate_macs=str(rate),estimated_daily_prl=quote['estimated_net_prl_per_day'],
                  indicative_reserve_prl=format(Decimal(reserve)/100000000,'.8f'),
                  budget_eligible=False,rig_units_verified=False,scheme='PPS+ quote, not verified account scheme')
    return result

def report(root):
    root=Path(root)
    result=dict(mode='SHADOW',live=False,signal='POOL',switching_allowed=False)
    chain=None
    chain_received=None
    try:
        chain=public_json(CHAIN_URL)
        chain_received=int(time.time())
        result['chain']=chain_probe(chain)
    except Exception as exc:
        result['chain']=dict(status='unavailable',error=type(exc).__name__)
    try:
        address=(root/'peryn.wallet').read_text().strip()
        wallet=fetch(address)
        pool=public_json(POOL_URL)
        now=int(time.time())
        from pearl_hunter_crosscheck import compare
        result['network_crosscheck']=compare(pool,chain,now,chain_received)
        account=hashlib.sha256(address.encode()).hexdigest()
        income=latest(root/'earnings.sqlite3','SELECT e.ts,e.total,COALESCE((SELECT SUM(delta) FROM earnings_events WHERE account=e.account AND start_ts>=? AND end_ts<=e.ts),0) FROM earnings e WHERE e.account=?',((now-604800)*1000,account))
        result['economics']=economics(wallet,address,pool,income,now)
    except Exception as exc:
        allowed={'stale or future snapshot','stale or future quote','income journal not current','wallet not single active worker','PPS+ unavailable'}
        result['economics']=dict(status='unavailable',error=type(exc).__name__,
                                 reason=str(exc) if str(exc) in allowed else 'validation_or_transport_failed')
        from pearl_hunter_earnings import SnapshotTimeError
        if isinstance(exc,SnapshotTimeError):
            result['economics']['wallet_age_seconds']=exc.age
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path('/opt/pearl-hunter'))
    a=p.parse_args()
    print(json.dumps(report(a.root),allow_nan=False))

if __name__=='__main__':
    main()
