"""Read-only Pearl monitoring prototype. Never controls mining."""
import json, time, math, statistics, urllib.request
from pathlib import Path
URL = "https://pearl.herominers.com/api/stats"
STATE = Path.home() / ".pearl-hunter-shadow.json"
def positive(x):
    n = float(x)
    if not math.isfinite(n) or n <= 0: raise ValueError("invalid difficulty")
    return n
def decision(history, current):
    if len(history) < 60: return "WARMUP"
    baseline = statistics.median(history)
    return "SOLO_CANDIDATE" if current <= baseline * .85 else "POOL"
def sample():
    with urllib.request.urlopen(URL, timeout=12) as r:
        data = json.load(r)
    return positive(data["network"]["difficulty"])
def main():
    while True:
        try:
            now = time.time()
            state = json.loads(STATE.read_text()) if STATE.exists() else []
            history = [(t,d) for t,d in state if now-86400 <= t < now and math.isfinite(d) and d > 0]
            current = sample()
            mode = decision([d for t,d in history], current)
            history.append((now,current))
            tmp = STATE.with_suffix(".tmp")
            tmp.write_text(json.dumps(history))
            tmp.replace(STATE)
            print(json.dumps({"time":now,"difficulty":current,"signal":mode,"mode":"SHADOW","risk_fraction":0.10,"budget_enforced":False}),flush=True)
        except Exception as e:
            print(json.dumps({"mode":"SHADOW","signal":"POOL","error":str(e)}),flush=True)
        time.sleep(60)
if __name__ == "__main__":
    main()
