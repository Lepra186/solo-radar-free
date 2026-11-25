"""Audit archived observations without treating unverified rates as consensus."""
import argparse
import json
from collections import Counter
from pearl_hunter_archive import read

def audit(rows):
    counts=Counter()
    eligible=Counter()
    consensus_count=0
    previous=None
    gaps=0
    for row in rows:
        ts=row["timestamp"]
        if type(ts) is not int or (previous is not None and ts<=previous):
            raise ValueError("invalid chronology")
        if previous is not None and ts-previous>120:
            gaps+=1
        previous=ts
        valid=set()
        for s in row.get("sources",[]):
            name=s["source"]
            counts[name]+=1
            t=s.get("provider_timestamp")
            if s.get("eligible") is True and s.get("unit")=="MAC/s" and type(t) is int and 0<=ts-t<=120:
                valid.add(name)
        eligible.update(valid)
        if len(valid)>=2 and row.get("reason")=="consensus_ready_but_rig_and_income_unverified":
            consensus_count+=1
    return dict(snapshots=len(rows),gaps=gaps,source_counts=dict(counts),
                eligible_counts=dict(eligible),consensus_snapshots=consensus_count,
                replay_ready=False,reason="verified_rig_and_revenue_history_required",live=False)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("database")
    a=p.parse_args()
    print(json.dumps(audit(read(a.database)),indent=2))
