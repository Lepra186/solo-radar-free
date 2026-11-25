"""Pure, conservative shadow budget. All monetary values are integer micro-USDT.

Credit only confirmed ordinary-pool intervals. One ninth of ordinary revenue
permits at most one tenth of combined pool + SOLO opportunity cost.
Reserve SOLO cost before a simulated interval; never refund unused reservation.
No API or mining side effects. Persisting this ledger is a separate task.
"""
from dataclasses import dataclass, field
import math

TTL = 7 * 86400
MAX_INTERVAL = 120

def integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError("expected nonnegative integer")
    return value

@dataclass
class Ledger:
    last_end: int = 0
    credits: list = field(default_factory=list)
    spent: int = 0

    def __post_init__(self):
        integer(self.last_end)
        integer(self.spent)
        previous = 0
        for t, amount in self.credits:
            integer(t)
            integer(amount, 1)
            if t < previous or t > self.last_end:
                raise ValueError("invalid credit chronology")
            previous = t
        self.credits = [tuple(c) for c in self.credits]

    def _interval(self, start, end):
        integer(start)
        integer(end)
        if start < self.last_end or not 0 < end-start <= MAX_INTERVAL:
            raise ValueError("overlap, reversed clock or oversized interval")

    def available(self, now):
        integer(now)
        if now < self.last_end:
            raise ValueError("clock reversed")
        return sum(a for t,a in self.credits if now-t < TTL)

    def record_pool(self, start, end, daily_micro, verified=False):
        self._interval(start, end)
        integer(daily_micro)
        if type(verified) is not bool:
            raise ValueError("verified must be boolean")
        self.credits = [(t,a) for t,a in self.credits if end-t < TTL]
        self.last_end = end
        if verified:
            credit = daily_micro * (end-start) // (86400*9)
            if credit:
                self.credits.append((end,credit))
        return self.available(end)

    def reserve_solo(self, start, end, daily_micro):
        self._interval(start,end)
        integer(daily_micro,1)
        cost = (daily_micro*(end-start)+86399)//86400
        # Expiring credits cannot fund a lease extending beyond expiry.
        valid = [(t,a) for t,a in self.credits if end-t < TTL]
        if sum(a for t,a in valid) < cost:
            return False
        remaining = cost
        new = []
        for t,a in valid:
            used = min(a,remaining)
            remaining -= used
            if a-used:
                new.append((t,a-used))
        self.credits = new
        self.last_end = end
        self.spent += cost
        return True

def block_probability(rig_macs, network_macs, blocks_per_day, seconds):
    """Poisson approximation, matching MAC/s units only; no difficulty conversion."""
    vals = [float(v) for v in (rig_macs,network_macs,blocks_per_day,seconds)]
    if not all(math.isfinite(v) for v in vals):
        raise ValueError("nonfinite input")
    r,n,b,s = vals
    if not (0 < r <= n and b > 0 and s >= 0):
        raise ValueError("invalid probability inputs")
    return -math.expm1(-r/n*b*s/86400)

def blocks_per_micro(rig_macs, network_macs, blocks_per_day, daily_micro):
    """Expected blocks per foregone micro-USDT, not a forecast of profit."""
    integer(daily_micro,1)
    block_probability(rig_macs,network_macs,blocks_per_day,0)
    return float(rig_macs)/float(network_macs)*float(blocks_per_day)/daily_micro
