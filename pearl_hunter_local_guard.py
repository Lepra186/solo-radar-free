"""Read-only local guard, suitable for an independent systemd service.
Does not restart miners, modify profiles or grant permission to switch.
"""
import argparse
import json
import time
from pathlib import Path


def check(profiles, inspect, telemetry, clock=time.time):
    result = dict(mode='SHADOW', live=False, switching_allowed=False,
                  status='blocked', checked_at=int(clock()))
    try:
        state = inspect('/hive/miners/custom/onezerominer/onezerominer.conf', profiles, '/proc')
        result['active_config'] = state['active_config']
        if (state.get('live') is not False or state.get('switching_allowed') is not False
                or state.get('profiles_match') is not True
                or state.get('reported_pool_arguments_match') is not True):
            result['reason'] = 'pool_configuration_or_process_mismatch'
            return result
        rig = telemetry()
        if (rig.get('live') is not False or rig.get('signal') != 'POOL'
                or rig.get('algorithm') != 'pearlhash'
                or type(rig.get('observed_at')) is not int
                or not 0 <= clock()-rig['observed_at'] <= 120):
            result['reason'] = 'invalid_or_stale_telemetry'
            return result
        result.update(status='monitoring', reason='pool_arguments_and_telemetry_ok',
                      total_ths=rig['total_ths'])
    except Exception as exc:
        result.update(reason='read_failed', error=type(exc).__name__)
    return result


def main():
    from pearl_hunter_local_preflight import inspect
    from pearl_hunter_telemetry import read
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profiles', type=Path, required=True)
    a = p.parse_args()
    result = check(a.profiles, inspect, read)
    print(json.dumps(result, allow_nan=False))
    return 0 if result['status'] == 'monitoring' else 2


if __name__ == '__main__':
    raise SystemExit(main())
