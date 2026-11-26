"""Read-only account attribution. Does not establish a live spending permit."""
import json
import time
from datetime import datetime
from pathlib import Path


def assess(args, address, data, now):
    def values(key):
        found = []
        for i, item in enumerate(args):
            if item == key:
                found.append(args[i+1] if i+1 < len(args) else None)
            elif item.startswith(key+'='):
                found.append(item.split('=',1)[1])
        return found
    wallets, pools, passwords = (values(key) for key in ('--wallet','--pool','--pass'))
    wallet = wallets[0] if len(wallets)==1 else None
    worker = wallet[len(address)+1:] if isinstance(wallet,str) and wallet.startswith(address+'.') else ''
    matching = data.get('address')==address and data.get('network')=='mainnet' and data.get('unit')=='MAC/s' and type(data.get('v')) is int and data['v']==1
    rows = data.get('workers')
    one = isinstance(rows,list) and len(rows)==1 and data.get('next') is None and type(data.get('workersOnline')) is int and data['workersOnline']==1 and type(data.get('workersOffline')) is int and data['workersOffline']==0
    match = bool(worker and one and isinstance(rows[0],dict) and rows[0].get('name')==worker and rows[0].get('online') is True)
    def fresh(value, limit):
        try:
            t=datetime.fromisoformat(value.replace('Z','+00:00'))
            return t.tzinfo is not None and 0 <= now-t.timestamp() <= limit
        except (ValueError,TypeError,AttributeError,OverflowError):
            return False
    snapshot_ok = fresh(data.get('updatedAt'),120)
    share_ok = match and fresh(rows[0].get('lastShare'),360)
    pool_ok = len(pools)==1 and pools[0] in ('st-petersburg.pool.peryn.ai:3333','stratum+tcp://st-petersburg.pool.peryn.ai:3333')
    default_pps = passwords==['x']
    return dict(live=False,signal='POOL',switching_allowed=False,budget_eligible=False,
                local_peryn=pool_ok,pps_default_config=default_pps,
                api_account_match=matching,single_worker_visible=one,worker_match=match,
                fresh_snapshot=snapshot_ok,recent_pool_share=share_ok,
                current_attribution_ok=all((pool_ok,default_pps,matching,one,match,snapshot_ok,share_ok)))


def main():
    from pearl_hunter_earnings import fetch
    from pearl_hunter_process_target import choose,get_rows
    root=Path('/opt/pearl-hunter')
    address=(root/'peryn.wallet').read_text().strip()
    row=choose(get_rows('/proc'))
    args=(Path('/proc')/str(row['pid'])/'cmdline').read_bytes().rstrip(b'\x00').decode('ascii').split('\x00')[1:]
    data=fetch(address)
    if choose(get_rows('/proc'))!=row:
        raise ValueError('process changed')
    print(json.dumps(assess(args,address,data,time.time())))

if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps(dict(live=False,signal='POOL',budget_eligible=False,error=type(exc).__name__)))
        raise SystemExit(1)
