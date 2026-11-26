"""Read-only restart measurement. Operator restarts miner separately."""
import argparse
import json
import math
import time
from pathlib import Path


def evaluate(before, root, rig, pool_ok, now):
    if not pool_ok or (root['pid'], root['start']) == tuple(before['identity']):
        return False
    if not before['at'] < rig['observed_at'] <= now or now-rig['observed_at'] > 120:
        return False
    rates=rig['gpu_ths']
    return len(rates)==2 and all(math.isfinite(x) and x>=0.9*y for x,y in zip(rates,before['gpu_ths']))


def capture(profiles):
    from pearl_hunter_local_preflight import inspect
    from pearl_hunter_process_target import choose, get_rows
    from pearl_hunter_telemetry import read
    state=inspect('/hive/miners/custom/onezerominer/onezerominer.conf',profiles,'/proc')
    root=choose(get_rows('/proc'))
    rig=read()
    return root,rig,state['reported_pool_arguments_match']


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['before','after'])
    p.add_argument('--profiles',type=Path,required=True)
    p.add_argument('--file',type=Path,required=True)
    a=p.parse_args()
    if a.action=='before':
        root,rig,ok=capture(a.profiles)
        if not ok or any(x<150 for x in rig['gpu_ths']):
            raise SystemExit('POOL baseline not healthy')
        before=dict(at=time.time(),identity=[root['pid'],root['start']],gpu_ths=rig['gpu_ths'])
        from pearl_hunter_local_lab import atomic_write
        atomic_write(a.file,json.dumps(before).encode())
        print(json.dumps(dict(status='baseline',**before,live=False)))
        return 0
    before=json.loads(a.file.read_text())
    end=time.monotonic()+240
    previous=None
    while time.monotonic()<end:
        try:
            root,rig,ok=capture(a.profiles)
            now=time.time()
            if evaluate(before,root,rig,ok,now):
                stamp=rig['observed_at']
                identity=(root['pid'],root['start'])
                if previous and previous[0]==identity and stamp>previous[1]:
                    print(json.dumps(dict(status='pool_recovered',elapsed_upper_seconds=round(now-before['at'],1),gpu_ths=rig['gpu_ths'],live=False,solo_switch_tested=False)))
                    return 0
                if not previous or previous[0]!=identity:
                    previous=(identity,stamp)
            else:
                previous=None
        except (OSError,ValueError,KeyError,TypeError,IndexError):
            previous=None
        time.sleep(5)
    print(json.dumps(dict(status='recovery_not_confirmed',live=False,solo_switch_tested=False)))
    return 2

if __name__=='__main__':
    raise SystemExit(main())
