"""Uninstalled candidate for exclusive Hive launch-slot handoff.
No CLI or integration with the live service. Caller owns the launch slot.
"""
import subprocess


def handoff(pool_args, solo_args, permit, deadline, *, owns_slot, stopped,
            solo_runner=None, pool_runner=subprocess.call):
    from pearl_hunter_child_executor import run_slot
    if solo_runner is None:
        solo_runner = run_slot
    if not pool_args or not solo_args or pool_args[0] != solo_args[0]:
        raise ValueError('invalid launch plans')
    if owns_slot() is not True:
        return {'status': 'blocked', 'reason': 'slot_not_owned'}
    if stopped():
        return {'status': 'stopped', 'reason': 'operator_stop'}
    # The SOLO executor must return only after its process group is gone.
    # Exceptions (including UnsafeStop) deliberately propagate: no second miner.
    target, reason = solo_runner(pool_args, solo_args, permit, deadline,
                                 stopped=stopped)
    if target == 'STOP' or stopped():
        return {'status': 'stopped', 'reason': 'operator_stop'}
    if target != 'POOL' or owns_slot() is not True:
        return {'status': 'blocked', 'reason': 'handoff_not_safe'}
    code = pool_runner(pool_args)
    return {'status': 'pool_exited', 'reason': reason, 'pool_exit_code': code}
