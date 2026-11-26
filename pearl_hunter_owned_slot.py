"""Uninstalled owner-bound systemd worker; no live permit issuer."""
import os
import select
from pathlib import Path


def proc_start(pid, proc=Path('/proc')):
    raw=(proc/str(pid)/'stat').read_text()
    head, sep, tail=raw.rpartition(') ')
    if not sep or int(head.split(' ',1)[0])!=pid:
        raise ValueError('invalid process identity')
    return int(tail.split()[19])


def open_owner(pid, start, boot_id, *, proc=Path('/proc'), opener=os.pidfd_open):
    if type(pid) is not int or pid<=1 or type(start) is not int or start<0:
        raise ValueError('invalid owner identity')
    if not isinstance(boot_id,str) or not boot_id or (proc/'sys/kernel/random/boot_id').read_text().strip()!=boot_id:
        raise ValueError('boot mismatch')
    if proc_start(pid,proc)!=start:
        raise ValueError('owner changed')
    fd=opener(pid)
    try:
        if proc_start(pid,proc)!=start:
            raise ValueError('owner changed during open')
        poll=select.poll()
        poll.register(fd,select.POLLIN|select.POLLHUP|select.POLLERR)
        if poll.poll(0):
            raise ValueError('owner already exited')
        return fd
    except BaseException:
        os.close(fd)
        raise


def run(pid, start, boot_id, args, seconds):
    from pearl_hunter_hive_slot import launch_command
    from pearl_hunter_owner_guard import run_owned
    # Reuse the exact SOLO endpoint and runtime checks. Do not execute the
    # generated systemd command from inside its own worker.
    launch_command(args,seconds)
    fd=open_owner(pid,start,boot_id)
    try:
        return run_owned(fd,args,seconds)
    finally:
        os.close(fd)


def command(pid, start, boot_id, args, seconds):
    """Build, but do not submit, the owner-bound transient service."""
    from pearl_hunter_hive_slot import launch_command
    fd=open_owner(pid,start,boot_id)
    try:
        base=launch_command(args,seconds)
        split=base.index('--')
        worker=str(Path(__file__).resolve())
        return base[:split+1]+['/usr/bin/python3','-B',worker,str(pid),str(start),boot_id,str(seconds),'--',*args]
    finally:
        os.close(fd)


def in_candidate_unit(raw):
    from pearl_hunter_hive_slot import UNIT
    return any(UNIT in line.rsplit(':',1)[-1].split('/') for line in raw.splitlines())


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('pid',type=int)
    p.add_argument('start',type=int)
    p.add_argument('boot_id')
    p.add_argument('seconds',type=int)
    p.add_argument('args',nargs=argparse.REMAINDER)
    a=p.parse_args()
    # Never execute this worker from an interactive shell or the shadow timer.
    if not in_candidate_unit(Path('/proc/self/cgroup').read_text()):
        return 2
    args=a.args[1:] if a.args[:1]==['--'] else a.args
    try:
        run(a.pid,a.start,a.boot_id,args,a.seconds)
        return 0
    except (OSError,ValueError,RuntimeError):
        return 2


if __name__=='__main__':
    raise SystemExit(main())
