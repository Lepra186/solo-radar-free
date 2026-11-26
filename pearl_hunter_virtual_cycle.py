"""Integrated offline virtual rig. Never talks to HiveOS or uses tokens.
Pool credits and revenue quotes are explicitly synthetic inputs here.
Reserve 120 seconds before entry, stop SOLO after 90 seconds, leaving
30 seconds for fallback. A failed return is reported, not hidden.
"""
import math
from pearl_hunter_budget import blocks_per_micro, integer
from pearl_hunter_engine import consensus
from pearl_hunter_plan import Lease
from pearl_hunter_store import transaction
from pearl_hunter_virtual_executor import VirtualExecutor, VirtualRig

class VirtualCycle:
    def __init__(self, directory, rig):
        self.directory = directory
        self.executor = VirtualExecutor(rig)
        self.lease = None
        self.reserved_end = None
        self.pool_confirmed = False
        self.overrun = False

    def credit_pool(self, start, end, daily_micro, verified):
        # Caller supplies verified synthetic interval, not a live estimate.
        with transaction(self.directory) as ledger:
            ledger.record_pool(start, end, daily_micro,
                               verified is True and self.pool_confirmed
                               and end == self.executor.last
                               and self.executor.rig.online
                               and self.executor.rig.pending is None
                               and self.executor.rig.sheet == self.executor.pool)

    def tick(self, now, samples, history, daily_micro, quote_at, block=False):
        candidate = False
        try:
            integer(now)
            integer(daily_micro, 1)
            if type(quote_at) is not int or not 0 <= now-quote_at <= 120:
                raise ValueError('stale revenue quote')
            net, blocks = consensus(samples, now)
            score = blocks_per_micro(388e12, net, blocks, daily_micro)
            prior = {}
            for t, s in history:
                if type(t) is int and now-604800 <= t < now and math.isfinite(s) and s > 0:
                    if t in prior and prior[t] != s:
                        raise ValueError('conflicting history')
                    prior[t] = s
            values = sorted(prior.values())
            candidate = len(values) >= 60 and score >= 1.15*values[len(values)//2]
        except (ValueError, TypeError, AttributeError, OverflowError):
            pass
        rig = self.executor.rig
        if self.lease is not None and candidate:
            candidate = (daily_micro*120+86399)//86400 <= self.lease.reserved_micro
        if self.reserved_end is not None and now > self.reserved_end and not self.pool_confirmed:
            self.overrun = True
        if (self.lease is None and candidate and not block and self.pool_confirmed
                and not self.overrun and now > self.executor.last and rig.online and rig.pending is None
                and rig.sheet == self.executor.pool):
            try:
                with transaction(self.directory) as ledger:
                    cost = (daily_micro*120+86399)//86400
                    reserved = ledger.reserve_solo(now, now+120, daily_micro)
                if reserved:
                    self.lease = Lease(now, now+90, cost, True)
                    self.reserved_end = now+120
            except (OSError, ValueError, TypeError):
                candidate = False
        result = self.executor.tick(now, self.lease, candidate,
                                    self.lease.reserved_micro if self.lease else 0, block)
        self.pool_confirmed = result['status'] == 'pool_confirmed'
        self.overrun = self.overrun or (self.reserved_end is not None and now >= self.reserved_end
                                       and not self.pool_confirmed)
        if self.pool_confirmed and self.lease is not None:
            self.lease = None
            self.reserved_end = None
        return {**result, 'budget_overrun': self.overrun,
                'reservation_active': self.lease is not None}
