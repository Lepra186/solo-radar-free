"""In-memory HiveOS emulator only: no network, subprocesses or real commands."""
from dataclasses import dataclass, field
from pearl_hunter_plan import State, Lease, plan

@dataclass
class VirtualRig:
    sheet: int = 1
    delay: int = 15
    online: bool = True
    stuck: bool = False
    reject: bool = False
    pending: object = None
    commands: list = field(default_factory=list)

    def poll(self, now):
        if not self.online:
            raise ConnectionError('virtual rig unreachable')
        if self.pending and not self.stuck and now >= self.pending[1]:
            self.sheet = self.pending[0]
            self.pending = None
        return State(self.sheet, now, self.pending is None, True)

    def request(self, target, now):
        self.commands.append((now, target))
        if not self.online or self.reject:
            return False
        self.pending = (target, now + self.delay)
        return True

class VirtualExecutor:
    def __init__(self, rig, pool=1, solo=2, timeout=30):
        if type(rig) is not VirtualRig or pool == solo or timeout <= 0:
            raise ValueError('virtual configuration only')
        self.rig, self.pool, self.solo, self.timeout = rig, pool, solo, timeout
        self.pending = None
        self.recovery = True
        self.last = -1
        self.revoked_until = -1

    def tick(self, now, lease=None, candidate=False, cost=0, block=False):
        def report(status):
            return {'status': status, 'live': False, 'sheet': self.rig.sheet}
        def revoke():
            self.recovery = True
            if isinstance(lease, Lease) and type(lease.expires_at) is int:
                self.revoked_until = max(self.revoked_until, lease.expires_at)
        if type(now) is not int or now < 0 or now <= self.last:
            revoke()
            return report('invalid_clock')
        if self.last == -1 and isinstance(lease, Lease) and type(lease.issued_at) is int and lease.issued_at < now:
            revoke()
        self.last = now
        if block:
            revoke()
        try:
            state = self.rig.poll(now)
        except ConnectionError:
            revoke()
            return report('unreachable')
        if state.sheet_id not in (self.pool, self.solo):
            revoke()
            return report('unknown_sheet')
        # A pending transition is not an unhealthy mining fault by itself.
        eligibility = State(state.sheet_id, now, True, True)
        desired = plan(now, eligibility, self.pool, self.solo, lease, candidate, cost, block)
        want = (desired.get('target_sheet') == self.solo and
                lease.issued_at >= self.revoked_until)
        if self.pending:
            target, since = self.pending
            if state.sheet_id == target and state.healthy:
                self.pending = None
            elif now-since >= self.timeout or (target == self.solo and not want):
                revoke()
                self.pending = None
            else:
                return report('awaiting_confirmation')
        if self.recovery:
            if state.sheet_id == self.pool and state.healthy:
                self.recovery = False
                return report('pool_confirmed')
            target = self.pool
        else:
            target = self.solo if want and state.healthy else self.pool
            if state.sheet_id == target and state.healthy:
                return report('solo_confirmed' if target == self.solo else 'pool_confirmed')
        if self.rig.request(target, now):
            self.pending = (target, now)
            return report('command_pending')
        revoke()
        return report('command_rejected')
