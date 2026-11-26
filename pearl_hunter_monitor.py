"""Unified read-only pool monitor. Unverified units never enter consensus."""
import argparse
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import urllib.request
from pearl_hunter_probe import ENDPOINTS, LIMIT
from pearl_hunter_sources import peryn_point, positive
from pearl_hunter_collect import record
from pearl_hunter_engine import consensus
from pearl_hunter_quote import peryn_pps_quote

SOURCES = ("HeroMiners","2Miners SOLO","Kryptex pool","Peryn")

def request(name):
    req=urllib.request.Request(ENDPOINTS[name],headers={"Accept":"application/json","User-Agent":"PearlHunter/0.1"})
    with urllib.request.urlopen(req,timeout=12) as response:
        raw=response.read(LIMIT+1)
    if len(raw)>LIMIT:
        raise ValueError("oversized response")
    data=json.loads(raw)
    if not isinstance(data,dict):
        raise ValueError("expected object")
    return data

def height(value):
    if type(value) is not int or value <= 0:
        raise ValueError("invalid height")
    return value

def parse(name,data,now):
    """Report raw measurements without silently assigning units or timestamps."""
    report={"source":name,"eligible":False,"unit":None,"provider_timestamp":None}
    if name=="Peryn":
        p=peryn_point(data,now)
        report.update(unit="MAC/s",provider_timestamp=p.timestamp,height=p.height,
                      network_rate=p.network_macs,status="validated_point")
        return report,p
    if name=="HeroMiners":
        if data.get("config",{}).get("coin") != "pearl":
            raise ValueError("unexpected coin")
        n=data["network"]
        report.update(height=height(n["height"]),network_rate=positive(n["networkHashps"]),
                      status="units_and_freshness_unverified")
    elif name=="Kryptex pool":
        if data.get("ticker") not in ("PRL","prl"):
            raise ValueError("unexpected coin")
        report.update(height=height(data["height"]),network_rate=positive(data["net_hashrate"]),
                      status="units_and_freshness_unverified")
    elif name=="2Miners SOLO":
        report.update(pool_rate=positive(data["hashrate"]),status="pool_rate_only")
        if type(data.get("now")) is int:
            report["raw_provider_now"]=data["now"]
        # Nodes may have network difficulty but their schema and units are not verified.
        nodes=data.get("nodes")
        if isinstance(nodes,list) and nodes and isinstance(nodes[0],dict):
            report["node_field_names"]=sorted(k for k in nodes[0] if k in
                ("height","difficulty","timestamp","lastBeat","hashrate","networkHashrate","networkHashps"))
    else:
        raise ValueError("unknown source")
    return report,None

def cycle(db,fetch=request,clock=time.time,rig_macs=None):
    def fetch_safe(name):
        try:
            return name,fetch(name),None
        except Exception as exc:
            return name,None,type(exc).__name__
    with ThreadPoolExecutor(max_workers=4) as pool:
        raw=list(pool.map(fetch_safe,SOURCES))
    now=int(clock())
    reports=[]
    observations=[]
    for name,data,error in raw:
        try:
            if error:
                reports.append(dict(source=name,status="unavailable",error=error,eligible=False))
                continue
            report,p=parse(name,data,now)
            if name=='Peryn' and rig_macs is not None:
                try:
                    report['indicative_quote']=peryn_pps_quote(data,now,rig_macs)
                except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):
                    report['quote_status']='unavailable'
            if p is not None:
                o=record(db,p,now)
                if o is not None:
                    observations.append(o)
                    report.update(eligible=True,blocks_per_day=o.blocks_per_day)
            reports.append(report)
        except Exception as exc:
            reports.append(dict(source=name,status="invalid",error=type(exc).__name__,eligible=False))
    result=dict(mode="SHADOW",live=False,signal="POOL",timestamp=now,sources=reports)
    try:
        n,b=consensus(observations,now)
        result.update(network_macs=n,blocks_per_day=b,reason="consensus_ready_but_rig_and_income_unverified")
    except ValueError:
        result["reason"]="insufficient_verified_sources"
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=Path.home()/".pearl-hunter-history.sqlite3")
    parser.add_argument("--once",action="store_true")
    args=parser.parse_args()
    while True:
        start=time.monotonic()
        try:
            result=cycle(args.db)
        except Exception as exc:
            result=dict(mode="SHADOW",live=False,signal="POOL",error=type(exc).__name__)
        print(json.dumps(result,allow_nan=False),flush=True)
        if args.once:
            return int("error" in result)
        time.sleep(max(0,60-(time.monotonic()-start)))

if __name__=="__main__":
    raise SystemExit(main())
