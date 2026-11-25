"""Allowlisted public identity and freshness diagnostics; no secrets or mutations."""
import json
import time
import math
from concurrent.futures import ThreadPoolExecutor
from pearl_hunter_monitor import request,SOURCES

def scalar(v):
    if type(v) is str and len(v)<=60:
        return v
    if type(v) is int or type(v) is float and math.isfinite(v):
        return v
    return None

def diagnostic(name,d):
    if name=="Peryn":
        result={k:scalar(d.get(k)) for k in ("v","coin","algorithm","network","unit","updatedAt")}
        n=d.get("networkStats") or {}
        result.update(network_height=scalar(n.get("height")),network_rate=scalar(n.get("hashrate")))
    elif name=="Kryptex pool":
        result={k:scalar(d.get(k)) for k in ("ticker","algo","height","net_hashrate","block_time")}
    elif name=="HeroMiners":
        n=d.get("network") or {}
        last=d.get("lastblock") or {}
        result=dict(coin=scalar((d.get("config") or {}).get("coin")),
                    height=scalar(n.get("height")),network_rate=scalar(n.get("networkHashps")),
                    last_block_timestamp=scalar(last.get("timestamp")))
    elif name=="2Miners SOLO":
        nodes=d.get("nodes") or []
        result=dict(now=scalar(d.get("now")),pool_rate=scalar(d.get("hashrate")),
                    nodes=[{k:scalar(n.get(k)) for k in ("height","difficulty","lastBeat")} for n in nodes[:5] if isinstance(n,dict)])
    else:
        raise ValueError("unknown source")
    return result

def run(name):
    try:
        d=request(name)
        return {"source":name,"received_at":int(time.time()),"fields":diagnostic(name,d)}
    except Exception as e:
        return {"source":name,"error":type(e).__name__}

if __name__=="__main__":
    with ThreadPoolExecutor(max_workers=4) as pool:
        print(json.dumps({"live":False,"diagnostics":list(pool.map(run,SOURCES))},indent=2,allow_nan=False))
