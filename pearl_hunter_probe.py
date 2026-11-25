"""Read-only public endpoint diagnostics, never a trusted mining signal."""
import json
import re
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor

ENDPOINTS = {
    "HeroMiners": "https://pearl.herominers.com/api/stats",
    "2Miners SOLO": "https://solo-prl.2miners.com/api/stats",
    "Kryptex network": "https://pool.kryptex.com/api/v1/net/stats/prl",
    "Kryptex pool": "https://pool.kryptex.com/prl/api/v1/pool/info",
    "Peryn": "https://app.peryn.ai/api/v1/pool",
}
LIMIT = 2*1024*1024

def schema(value, prefix="", depth=0):
    if depth >= 4 or not isinstance(value, dict):
        return {prefix or "$": type(value).__name__}
    result = {}
    for key, item in sorted(value.items())[:80]:
        # Do not expose arbitrary wallet identifiers or raw response values.
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,39}", key):
            continue
        result.update(schema(item, (prefix+"." if prefix else "")+key, depth+1))
    return result

def probe(item, opener=urllib.request.urlopen):
    name, url = item
    try:
        req = urllib.request.Request(url, headers={"Accept":"application/json","User-Agent":"PearlHunter/0.1"})
        with opener(req, timeout=12) as response:
            raw = response.read(LIMIT+1)
        if len(raw)>LIMIT:
            raise ValueError("response too large")
        data=json.loads(raw)
        if not isinstance(data,dict):
            raise ValueError("expected JSON object")
        return dict(source=name,status="json_received",eligible=False,schema=schema(data))
    except urllib.error.HTTPError as exc:
        return dict(source=name,status="http_error",code=exc.code,eligible=False)
    except Exception as exc:
        return dict(source=name,status="unavailable",error=type(exc).__name__,eligible=False)

def main():
    with ThreadPoolExecutor(max_workers=5) as executor:
        results=list(executor.map(probe,ENDPOINTS.items()))
    print(json.dumps({"live":False,"purpose":"schema_diagnostics_only","sources":results},indent=2))

if __name__=="__main__":
    main()
