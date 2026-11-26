"""Local rig + public network shadow snapshots; no mining writes or credentials."""
import argparse
import json
import time
from pathlib import Path
from pearl_hunter_archive import save
from pearl_hunter_monitor import cycle
from pearl_hunter_telemetry import read

def step(directory, monitor=cycle, telemetry=read):
    directory=Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        report=monitor(directory/'points.sqlite3')
        if report.get('live') is not False or report.get('signal')!='POOL':
            raise ValueError('unsafe network report')
    except Exception as exc:
        return dict(mode='SHADOW',live=False,signal='POOL',error=type(exc).__name__)
    try:
        local=telemetry()
        if local.get('live') is not False or local.get('signal')!='POOL':
            raise ValueError('unsafe telemetry')
        if not 0<=local['observed_at']-report['timestamp']<=120 and not 0<=report['timestamp']-local['observed_at']<=120:
            raise ValueError('snapshot times disagree')
        rig={k:local[k] for k in ('observed_at','algorithm','gpu_ths','total_ths')}
        rig.update(status='reported',network_units_verified=False,budget_eligible=False)
    except Exception as exc:
        rig=dict(status='unavailable',error=type(exc).__name__,network_units_verified=False,budget_eligible=False)
    report={**report,'rig':rig,'budget_eligible':False,'solo_eligible':False}
    try:
        save(directory/'rig_snapshots.sqlite3',report)
    except Exception as exc:
        return dict(mode='SHADOW',live=False,signal='POOL',error=type(exc).__name__)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',type=Path,required=True)
    p.add_argument('--once',action='store_true')
    a=p.parse_args()
    while True:
        start=time.monotonic()
        report=step(a.directory)
        print(json.dumps(report,allow_nan=False),flush=True)
        if a.once:
            return int('error' in report or report.get('rig',{}).get('status')!='reported')
        time.sleep(max(0,60-(time.monotonic()-start)))

if __name__=='__main__':
    raise SystemExit(main())
