"""Offline execution planner. All output is advisory; cannot change a rig."""
from dataclasses import dataclass
from pearl_hunter_budget import integer

@dataclass(frozen=True)
class State:
    sheet_id: int
    observed_at: int
    healthy: bool
    telemetry_verified: bool

@dataclass(frozen=True)
class Lease:
    issued_at: int
    expires_at: int
    reserved_micro: int
    durable: bool

def plan(now,state,pool_sheet,solo_sheet,lease=None,candidate=False,
         cost_micro=0,block_found=False):
    integer(now)
    integer(pool_sheet,1)
    integer(solo_sheet,1)
    if pool_sheet==solo_sheet:
        raise ValueError("identical flight sheets")
    # Unknown sheets are never changed, even in a proposed action.
    if state.sheet_id not in (pool_sheet,solo_sheet):
        return {"action":"HOLD","reason":"unknown_sheet","live":False}
    healthy=(state.healthy is True and state.telemetry_verified is True
             and type(state.observed_at) is int and 0<=now-state.observed_at<=120)
    valid=(isinstance(lease,Lease) and lease.durable is True
           and type(lease.issued_at) is int and type(lease.expires_at) is int
           and lease.issued_at<=now<lease.expires_at
           and 0<lease.expires_at-lease.issued_at<=120
           and type(lease.reserved_micro) is int and type(cost_micro) is int
           and 0<cost_micro<=lease.reserved_micro)
    want=healthy and valid and candidate is True and block_found is False
    target=solo_sheet if want else pool_sheet
    action="HOLD" if target==state.sheet_id else ("PROPOSE_SOLO" if want else "PROPOSE_POOL")
    return {"action":action,"target_sheet":target,"live":False,
            "reason":"verified_lease" if want else "pool_fallback"}
