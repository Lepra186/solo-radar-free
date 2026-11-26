"""Offline synthetic strategy comparison. No network, commands or credentials.
Both policies use the same ledger and fixed 120-minute decision windows.
The entire SOLO window, including two switching delays, is charged to budget.
Synthetic constant revenue quote is known at window start; not live evidence.
"""
from dataclasses import dataclass
from copy import deepcopy
from statistics import median
import json
import math
from pearl_hunter_budget import Ledger, blocks_per_micro

MINUTE=60
WINDOW=120
DAY=1440
DAILY_MICRO=86400000
RIG_MACS=388e12

@dataclass(frozen=True)
class Minute:
    network_macs: float
    blocks_per_day: float
    healthy: bool=True


def synthetic_week():
    # Deliberately artificial: rotating two-hour favorable windows.
    return [Minute(5e19 if (m//WINDOW)%12==(d+3)%12 else 1e20,1440,
                   not (d==3 and 600<=m<660))
            for d in range(7) for m in range(DAY)]


def replay(trace, policy, switch_seconds=45):
    if policy not in ('fixed','adaptive') or type(switch_seconds) is not int or not 0<=switch_seconds<=WINDOW*30:
        raise ValueError('invalid replay configuration')
    if len(trace)%WINDOW:
        raise ValueError('incomplete window')
    ledger=Ledger()
    history=[]
    expected=0.0
    solo_minutes=pool_minutes=offline_minutes=windows=0
    earned=0
    productive_seconds=0
    for i in range(0,len(trace),WINDOW):
        current=trace[i]
        score=blocks_per_micro(RIG_MACS,current.network_macs,current.blocks_per_day,DAILY_MICRO)
        prior=history[-7*DAY:]
        want=current.healthy and (i%DAY==DAY-WINDOW if policy=='fixed' else
                    len(prior)>=60 and score>=1.15*median(prior))
        trial=deepcopy(ledger) if want else None
        if want:
            for j in range(i,i+WINDOW):
                if not trial.reserve_solo(j*MINUTE,(j+1)*MINUTE,DAILY_MICRO):
                    want=False
                    break
        if want:
            ledger=trial
            windows+=1
        aborted=False
        for j in range(i,i+WINDOW):
            s=trace[j]
            history.append(blocks_per_micro(RIG_MACS,s.network_macs,s.blocks_per_day,DAILY_MICRO))
            if want:
                solo_minutes+=1
                # Count overlap of this minute with productive SOLO time.
                a=(j-i)*MINUTE
                productive=max(0,min(a+MINUTE,WINDOW*MINUTE-switch_seconds)-max(a,switch_seconds))
                if not s.healthy:
                    aborted=True
                    offline_minutes+=1
                if not aborted:
                    productive_seconds+=productive
                    expected+=RIG_MACS/s.network_macs*s.blocks_per_day*productive/86400
            else:
                ledger.record_pool(j*MINUTE,(j+1)*MINUTE,DAILY_MICRO,s.healthy)
                if s.healthy:
                    pool_minutes+=1
                    earned+=DAILY_MICRO//DAY
                else:
                    offline_minutes+=1
        assert ledger.spent*9<=earned, 'budget exceeded'
    return {'policy':policy,'solo_minutes_charged':solo_minutes,'pool_minutes':pool_minutes,
            'offline_minutes':offline_minutes,'switches':windows*2,
            'switch_seconds':windows*2*switch_seconds,'spent_micro':ledger.spent,
            'pool_earned_micro':earned,'remaining_micro':ledger.available(len(trace)*MINUTE),
            'productive_solo_seconds':productive_seconds,'expected_blocks':expected,'probability_at_least_one':-math.expm1(-expected),
            'expected_blocks_per_usdt':expected*1e6/ledger.spent if ledger.spent else None}

if __name__=='__main__':
    print(json.dumps([replay(synthetic_week(),p) for p in ('fixed','adaptive')],indent=2))
