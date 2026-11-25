"""Causal shadow replay; no live operations. Input JSON rows must be pre-normalized.
Each row represents a decision at start using only observations available then.
Results are model estimates, not actual returns or evidence of predictive edge.
"""
import argparse
import json
import math
import statistics
from pearl_hunter_budget import Ledger, blocks_per_micro, block_probability, integer

def replay(rows, rig_macs, strategy):
    if strategy not in ("adaptive","fixed"):
        raise ValueError("unknown strategy")
    ledger=Ledger()
    history=[]
    expected=0.0
    solo_seconds=0
    pool_micro=0
    intervals=0
    for row in rows:
        start=integer(row["start"])
        end=integer(row["end"])
        daily=integer(row["daily_micro"])
        verified=row["verified"]
        if type(verified) is not bool:
            raise ValueError("invalid telemetry")
        ledger._interval(start,end)
        seconds=end-start
        score=None
        if verified and row.get("unit")=="MAC/s" and type(row.get("observed_at")) is int and 0<=start-row["observed_at"]<=120:
            try:
                score=blocks_per_micro(rig_macs,row["network_macs"],row["blocks_per_day"],daily)
            except (ValueError,TypeError,KeyError,OverflowError):
                score=None
        history=[(t,s) for t,s in history if t>=start-86400]
        # Fixed policy targets first 144 minutes of each UTC day; both policies
        # share identical credit accounting and start without any credit.
        wanted=(start%86400 < 8640) if strategy=="fixed" else (
            len(history)>=60 and score is not None and score>=1.15*statistics.median(s for _,s in history))
        if score is not None and wanted and ledger.reserve_solo(start,end,daily):
            # Expected work computed from the same decision-time snapshot.
            expected += rig_macs/row["network_macs"]*row["blocks_per_day"]*seconds/86400
            solo_seconds+=seconds
        else:
            ledger.record_pool(start,end,daily,verified)
            if verified:
                pool_micro+=daily*seconds//86400
        if score is not None:
            history.append((start,score))
        intervals+=1
    total=pool_micro+ledger.spent
    return dict(strategy=strategy,intervals=intervals,solo_seconds=solo_seconds,
                spent_micro=ledger.spent,pool_micro=pool_micro,
                spent_fraction=ledger.spent/total if total else 0,
                expected_blocks=expected,probability_at_least_one=-math.expm1(-expected),
                expected_blocks_per_usdt=expected*1e6/ledger.spent if ledger.spent else None,
                remaining_micro=ledger.available(ledger.last_end),live=False)

def compare(rows,rig_macs):
    rows=list(rows)
    return {"model_only":True,"adaptive":replay(rows,rig_macs,"adaptive"),
            "fixed":replay(rows,rig_macs,"fixed")}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",help="JSON array of verified decision-time observations")
    p.add_argument("--rig-macs",type=float,required=True)
    args=p.parse_args()
    with open(args.input) as f:
        rows=json.load(f)
    print(json.dumps(compare(rows,args.rig_macs),indent=2,allow_nan=False))
