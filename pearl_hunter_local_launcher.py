"""Build a local OneZeroMiner launch plan; no process creation or live writes."""
import argparse
import json
from pathlib import Path

EXE = '/hive/miners/custom/onezerominer/onezerominer'


def build(generated, pool, solo, api_port, log_file, candidate=False):
    from pearl_hunter_local_profiles import make_solo
    if generated != pool or make_solo(pool) != solo:
        raise ValueError('profile drift')
    if type(api_port) is not int or not 1 <= api_port <= 65535:
        raise ValueError('invalid API port')
    if not isinstance(log_file, str) or not log_file.startswith('/') or any(c.isspace() or ord(c)<32 for c in log_file):
        raise ValueError('invalid log path')
    suffix = [f'--api-port={api_port}', f'--log-file={log_file}']
    def argv(raw):
        args = raw.decode('ascii').split()
        if any(x.split('=',1)[0] in ('--api-port','--log-file') for x in args):
            raise ValueError('duplicate launch option')
        return [EXE, *args, *suffix]
    pool_args, solo_args = argv(pool), argv(solo)
    if len(pool_args)!=len(solo_args) or sum(a!=b for a,b in zip(pool_args,solo_args))!=2:
        raise ValueError('unexpected launch difference')
    return pool_args, solo_args if candidate is True else pool_args


def from_running(generated, pool, solo, args):
    expected=pool.decode('ascii').split()
    if len(args)!=len(expected)+2 or args[:-2]!=expected:
        raise ValueError('running arguments differ')
    if not args[-2].startswith('--api-port=') or not args[-1].startswith('--log-file='):
        raise ValueError('unexpected launch suffix')
    port=args[-2].split('=',1)[1]
    if not port.isascii() or not port.isdecimal():
        raise ValueError('invalid API port')
    return build(generated,pool,solo,int(port),args[-1].split('=',1)[1],True)


def main():
    from pearl_hunter_local_profiles import snapshot
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profiles', type=Path, required=True)
    a=p.parse_args()
    try:
        from pearl_hunter_process_target import get_rows, choose
        root=choose(get_rows('/proc'))
        args=(Path('/proc')/str(root['pid'])/'cmdline').read_bytes().rstrip(b'\x00').decode('ascii').split('\x00')[1:]
        if choose(get_rows('/proc'))!=root:
            raise ValueError('process identity changed')
        pool, proposal=from_running(snapshot(Path(EXE).with_suffix('.conf')),
                            snapshot(a.profiles/'pool.conf'), snapshot(a.profiles/'solo.conf'),args)
        print(json.dumps(dict(mode='SHADOW',live=False,active='POOL',proposed='SOLO',
                              changed_arguments=sum(x!=y for x,y in zip(pool,proposal)),
                              switching_allowed=False,process_started=False)))
    except (OSError,ValueError,TypeError) as exc:
        print(json.dumps(dict(mode='SHADOW',live=False,switching_allowed=False,error=type(exc).__name__)))
        return 1
    return 0

if __name__=='__main__':
    raise SystemExit(main())
