"""Peryn public API adapter; not a verified SOLO destination."""
import json
import math
import urllib.request

BASE = "https://app.peryn.ai/api/v1"

def get(path):
    with urllib.request.urlopen(BASE + path, timeout=12) as response:
        data = json.load(response)
    if data.get("v") != 1:
        raise ValueError("Unsupported Peryn API version")
    return data

def snapshot():
    data = get("/pool")
    if data.get("coin") != "PRL" or data.get("network") != "mainnet" or data.get("unit") != "MAC/s":
        raise ValueError("Unexpected network or unit")
    net = data.get("networkStats") or {}
    pps = (data.get("fees") or {}).get("fpps") or {}
    difficulty = float(net["difficulty"])
    if not math.isfinite(difficulty) or difficulty <= 0:
        raise ValueError("Invalid difficulty")
    return {"source": "Peryn", "difficulty": difficulty,
            "height": net.get("height"), "updated_at": data.get("updatedAt"),
            "network_macs": net.get("hashrate"),
            "pool_macs": (data.get("pool") or {}).get("hashrate10m"),
            "pps_prl_per_ph_day": pps.get("prlPerPhDay") if pps.get("open") else None,
            "solo_verified": False}

if __name__ == "__main__":
    print(json.dumps(snapshot(), ensure_ascii=False))
