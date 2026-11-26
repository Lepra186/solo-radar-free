"""Shadow session sizing in atomic PRL (1e-8 PRL). No mining commands."""
import argparse
import json
from decimal import Decimal

DAY = 86400
ATOMS = 100000000


def estimate(reserve_atoms, daily_atoms, switch_seconds=90):
    if any(type(x) is not int for x in (reserve_atoms,daily_atoms,switch_seconds)):
        raise ValueError('integer inputs required')
    if reserve_atoms<0 or daily_atoms<=0 or not 1<=switch_seconds<=360:
        raise ValueError('invalid inputs')
    overhead=2*switch_seconds
    minimum=10*overhead  # switching must be <=10% of reserved window
    affordable=min(7200,reserve_atoms*DAY//daily_atoms)
    window=affordable if affordable>=minimum else 0
    cost=(daily_atoms*window+DAY-1)//DAY
    return dict(mode='SHADOW',live=False,switching_allowed=False,
                reason='indicative_session_only' if window else 'insufficient_indicative_reserve',
                reserve_atoms=reserve_atoms,daily_atoms=daily_atoms,
                switch_overhead_seconds=overhead,minimum_window_seconds=minimum,
                window_seconds=window,productive_seconds=max(0,window-overhead),
                cost_atoms=cost)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reserve-prl',required=True)
    p.add_argument('--daily-prl',required=True)
    a=p.parse_args()
    from decimal import ROUND_FLOOR, ROUND_CEILING
    def convert(raw,rounding):
        v=Decimal(raw)
        if not v.is_finite() or not 0<=v<=Decimal('1000000000'):
            raise ValueError('invalid amount')
        return int((v*ATOMS).to_integral_value(rounding=rounding))
    print(json.dumps(estimate(convert(a.reserve_prl,ROUND_FLOOR),
                              convert(a.daily_prl,ROUND_CEILING))))

if __name__=='__main__':
    main()
