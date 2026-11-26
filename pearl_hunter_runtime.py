"""Offline end-to-end shadow cycle. No network or mining writes.
Input observations and revenue must be independently verified by caller.
"""
from dataclasses import dataclass
from pearl_hunter_engine import tick
from pearl_hunter_budget import integer

@dataclass(frozen=True)
class Interval:
    start:int
    end:int
    rig_macs:float
    daily_micro:int
    pool_verified:bool
    observed_at:int

def run_interval(directory, interval, samples, prior_scores):
    try:
        start=integer(interval.start)
        end=integer(interval.end)
        integer(interval.daily_micro)
        if not 0<end-start<=120:
            raise ValueError("invalid interval")
        verified=(interval.pool_verified is True and
                  type(interval.observed_at) is int and
                  interval.observed_at == end)
        # A shadow decision cannot use observations from after interval start.
        causal=[s for s in samples if s.timestamp<=start]
        # Only distinct, timestamped historical scores within the retention window.
        history={}
        for t,v in prior_scores:
            if type(t) is int and start-7*86400<=t<start:
                if t in history and history[t]!=v:
                    raise ValueError('conflicting historical score')
                history[t]=v
        scores=list(history.values())
        result=tick(directory,start,end,causal,interval.rig_macs,
                    interval.daily_micro,verified,scores)
        return {**result,"signal":"POOL","live":False}
    except (OSError,ValueError,TypeError,AttributeError,OverflowError):
        return {"mode":"POOL","signal":"POOL","live":False,
                "reason":"invalid_interval_or_ledger_unavailable"}
