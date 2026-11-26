"""Shadow launch/return contract; never invokes a miner or grants live access."""
import argparse
import json
import time
from pathlib import Path

MAX_WINDOW = 7200
HEARTBEAT = 30
RETURN_MARGIN = 90


def decide(mode, lease, boot_id, now, *, profile_ok, controller_ok):
    def report(target, reason):
        return dict(mode='SHADOW', live=False, switching_allowed=False,
                    observed_mode=mode, proposed_profile=target, reason=reason,
                    return_required=mode=='SOLO' and target=='POOL')
    if mode not in ('POOL','SOLO') or profile_ok is not True:
        return report('HOLD','unknown_or_changed_profile')
    if controller_ok is not True or type(now) is not int or now<0:
        return report('POOL','controller_unavailable')
    if type(lease) is not dict or set(lease)!={'boot_id','issued','deadline','heartbeat','reserved_atoms','cost_atoms','shadow_only'}:
        return report('POOL','missing_or_invalid_lease')
    if not boot_id or lease['boot_id']!=boot_id or lease['shadow_only'] is not True:
        return report('POOL','boot_or_scope_mismatch')
    issued,deadline,heartbeat,reserved,cost=(lease[k] for k in ('issued','deadline','heartbeat','reserved_atoms','cost_atoms'))
    if any(type(x) is not int for x in (issued,deadline,heartbeat,reserved,cost)):
        return report('POOL','invalid_lease_values')
    if not (0<=issued<=heartbeat<=now<deadline and 0<deadline-issued<=MAX_WINDOW and 0<cost<=reserved):
        return report('POOL','invalid_or_expired_lease')
    if now-heartbeat>=HEARTBEAT:
        return report('POOL','heartbeat_expired')
    if deadline-now<=RETURN_MARGIN:
        return report('POOL','return_margin_reached')
    return report('SOLO','shadow_lease_valid')


def main():
    from pearl_hunter_local_preflight import inspect
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profiles',type=Path,required=True)
    a=p.parse_args()
    try:
        state=inspect('/hive/miners/custom/onezerominer/onezerominer.conf',a.profiles,'/proc')
        mode=state['active_config']
        counts=state['processes']
        ok=state['profiles_match'] is True and mode in ('POOL','SOLO') and counts[mode.lower()]>0 and counts['unknown']==0 and counts['solo' if mode=='POOL' else 'pool']==0
        boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        # No accepted live controller or lease exists. Never infer one from income.
        result=decide(mode,None,boot,int(time.monotonic()),profile_ok=ok,controller_ok=False)
    except (OSError,ValueError,TypeError,KeyError):
        result=decide('UNKNOWN',None,'',0,profile_ok=False,controller_ok=False)
    print(json.dumps(result))
    return int(result['proposed_profile']=='HOLD')


if __name__=='__main__':
    raise SystemExit(main())
