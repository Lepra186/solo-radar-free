"""Read-only Peryn adapter. Schema: https://docs.peryn.ai/ section 10."""
from dataclasses import dataclass
from datetime import datetime
import math
from pearl_hunter_engine import Observation

def positive(value):
    if isinstance(value, bool):
        raise ValueError("boolean measurement")
    n = float(value)
    if not math.isfinite(n) or n <= 0:
        raise ValueError("invalid measurement")
    return n

@dataclass(frozen=True)
class Point:
    source: str
    timestamp: int
    height: int
    network_macs: float

def peryn_point(data, now):
    if (type(data.get("v")) is not int or data["v"] != 1 or
        data.get("coin") not in ("PRL", "PEARL") or data.get("network") != "mainnet" or
        data.get("algorithm") != "pearlhash" or data.get("unit") != "MAC/s"):
        raise ValueError("unexpected provider schema")
    dt = datetime.fromisoformat(data["updatedAt"].replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("missing timezone")
    t = int(dt.timestamp())
    if not 0 <= now-t <= 120:
        raise ValueError("stale or future sample")
    n = data["networkStats"]
    if type(n["height"]) is not int or n["height"] <= 0:
        raise ValueError("invalid height")
    return Point("Peryn", t, n["height"], positive(n["hashrate"]))

def observation(current, previous):
    elapsed = current.timestamp - previous.timestamp
    blocks = current.height - previous.height
    if current.source != previous.source or not 1800 <= elapsed <= 86400 or blocks <= 0:
        raise ValueError("insufficient comparable chain history")
    return Observation(current.source, current.timestamp,
                       positive(current.network_macs), blocks*86400/elapsed)
