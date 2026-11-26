"""Read-only local preflight. No changes to mining files or processes."""
import argparse
import json
from pathlib import Path
from pearl_hunter_local_profiles import snapshot, make_solo

def inspect(source, profiles, proc):
    profiles=Path(profiles)
    pool=snapshot(profiles/'pool.conf')
    solo=snapshot(profiles/'solo.conf')
    active=snapshot(source)
    if make_solo(pool)!=solo:
        raise ValueError('staged SOLO does not match POOL')
    mode='POOL' if active==pool else 'SOLO' if active==solo else 'UNKNOWN'
    counts=dict(pool=0,solo=0,unknown=0)
    for entry in Path(proc).iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            if (entry/'comm').read_text().strip()!='onezerominer':
                continue
            args=(entry/'cmdline').read_bytes().rstrip(b'\x00').split(b'\x00')[1:]
        except (FileNotFoundError,ProcessLookupError):
            continue
        def matches(raw):
            expected=raw.split()
            return args[:len(expected)]==expected and len(args)==len(expected)+2 and args[-2].startswith(b'--api-port=') and args[-1].startswith(b'--log-file=')
        key='pool' if matches(pool) else 'solo' if matches(solo) else 'unknown'
        counts[key]+=1
    return dict(mode='SHADOW',live=False,active_config=mode,profiles_match=True,
                processes=counts,reported_pool_arguments_match=mode=='POOL' and counts['pool']>0 and counts['solo']==0 and counts['unknown']==0,
                switching_allowed=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profiles',type=Path)
    a=p.parse_args()
    try:
        profiles=a.profiles
        if profiles is None:
            candidates=list(Path('/opt/pearl-hunter').glob('profiles-*'))
            if len(candidates)!=1:
                raise ValueError('select exactly one profile directory')
            profiles=candidates[0]
        print(json.dumps(inspect('/hive/miners/custom/onezerominer/onezerominer.conf',profiles,'/proc')))
    except (OSError,ValueError) as exc:
        print(json.dumps(dict(mode='SHADOW',live=False,error=type(exc).__name__,switching_allowed=False)))
        return 1
    return 0

if __name__=='__main__':
    raise SystemExit(main())
