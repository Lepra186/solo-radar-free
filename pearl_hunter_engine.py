"""Fail-closed shadow decision and durable accounting; no mining commands."""
from dataclasses import dataclass
import math
from pearl_hunter_budget import blocks_per_micro, block_probability
from pearl_hunter_store import shadow_interval

@dataclass(frozen=True)
class Observation:
    source: str
    timestamp: int
    network_macs: float
    blocks_per_day: float
    unit: str = "MAC/s"

def consensus(samples, now):
    valid = {}
    for s in samples:
        if (s.unit == "MAC/s" and type(s.timestamp) is int
            and 0 <= now-s.timestamp <= 120
            and math.isfinite(s.network_macs) and s.network_macs > 0
            and math.isfinite(s.blocks_per_day) and s.blocks_per_day > 0):
            valid[s.source] = s
    if len(valid) < 2:
        raise ValueError("need two fresh sources")
    n = [s.network_macs for s in valid.values()]
    b = [s.blocks_per_day for s in valid.values()]
    if max(n)/min(n) > 1.2 or max(b)/min(b) > 1.2:
        raise ValueError("sources disagree")
    return max(n), min(b)

def tick(directory, start, end, samples, rig_macs, daily_micro,
         verified_pool, baseline_scores):
    """Baseline scores must be prior, comparable observations, not future data.
    Verified pool means independently verified interval telemetry and revenue.
    Missing network data prevents SOLO but does not invalidate verified pool work.
    """
    candidate = False
    score = probability = None
    reason = "warmup"
    try:
        network, blocks = consensus(samples, end)
        score = blocks_per_micro(rig_macs, network, blocks, daily_micro)
        probability = block_probability(rig_macs, network, blocks, end-start)
        history = sorted(v for v in baseline_scores if math.isfinite(v) and v > 0)
        if len(history) >= 60:
            candidate = score >= 1.15 * history[len(history)//2]
            reason = "better_expected_blocks_per_cost" if candidate else "ordinary_pool"
    except (ValueError, TypeError, OverflowError, ZeroDivisionError):
        reason = "invalid_or_missing_network_data"
    result = shadow_interval(directory,start,end,daily_micro,candidate,verified_pool)
    return {**result,"reason":reason,"score":score,"probability":probability,
            "candidate":candidate}
