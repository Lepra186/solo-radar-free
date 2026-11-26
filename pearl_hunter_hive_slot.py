"""Uninstalled candidate: supervise a dedicated SOLO cgroup inside Hive's launch slot.
No CLI, no live authorization. Hive must retain its ordinary POOL config.
"""
import subprocess
import time

UNIT = 'pearl-hunter-solo-candidate.service'
EXE = '/hive/miners/custom/onezerominer/onezerominer'


def run_command(args, timeout):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                          check=False)


def unit_state(run=run_command):
    r = run(['/usr/bin/systemctl', 'show', UNIT, '--property=LoadState,ActiveState,MainPID,ControlGroup'], 10)
    fields = dict(line.split('=', 1) for line in r.stdout.splitlines() if '=' in line)
    if r.returncode != 0 and fields.get('LoadState') != 'not-found':
        raise RuntimeError('cannot inspect unit')
    if fields.get('LoadState') == 'not-found' and fields.get('ActiveState') == 'inactive' and fields.get('MainPID') == '0' and not fields.get('ControlGroup'):
        return 'absent'
    if fields.get('ActiveState') in ('inactive', 'failed') and fields.get('MainPID') == '0' and not fields.get('ControlGroup'):
        return 'clear'
    if fields.get('ActiveState') in ('activating', 'active', 'deactivating', 'reloading'):
        return 'busy'
    raise RuntimeError('ambiguous unit state')


def launch_command(args, seconds):
    if not args or args[0] != EXE or type(seconds) is not int or not 1 <= seconds <= 7110:
        raise ValueError('invalid SOLO command')
    pools = [x for x in args[1:] if x.startswith('--pool=')]
    wallets = [x for x in args[1:] if x.startswith('--wallet=')]
    if len(pools) != 1 or pools[0] not in ('--pool=ru.pearl.herominers.com:1200', '--pool=stratum+tcp://ru.pearl.herominers.com:1200') or len(wallets) != 1 or not wallets[0].startswith('--wallet=solo:prl1'):
        raise ValueError('unexpected SOLO target')
    return ['/usr/bin/systemd-run', '--unit='+UNIT, '--no-block',
            '--property=Type=exec', '--property=KillMode=control-group',
            '--property=TimeoutStopSec=5s', '--property=SendSIGKILL=yes',
            '--property=Restart=no', '--property=RuntimeMaxSec='+str(seconds)+'s',
            '--property=WorkingDirectory=/hive/miners/custom/onezerominer',
            '--', *args]


def clear_slot(run=run_command):
    state = unit_state(run)
    if state == 'busy':
        r = run(['/usr/bin/systemctl', 'stop', UNIT], 20)
        if r.returncode != 0:
            raise RuntimeError('stop not confirmed')
        state = unit_state(run)
    if state not in ('clear', 'absent'):
        raise RuntimeError('slot not clear')
    return True


def handoff_ready(run=run_command):
    """Fail closed. Does not start POOL; the existing Hive loop owns that action."""
    try:
        return clear_slot(run)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        return False
