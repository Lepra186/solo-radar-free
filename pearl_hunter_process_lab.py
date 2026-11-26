"""Exercise actual child process replacement using synthetic profiles only."""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from pearl_hunter_local_lab import atomic_write

CHILD = r"""
import sys,time
from pathlib import Path
mode=Path(sys.argv[1]).read_text()
assert mode in ('POOL','SOLO')
print(mode,flush=True)
while True: time.sleep(1)
"""

def launch(path):
    return subprocess.Popen([sys.executable,'-u','-c',CHILD,str(path)],
                            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            text=True)

def stop(child):
    if child is None: return
    if child.poll() is None:
        child.terminate()
        try: child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            child.kill(); child.wait(timeout=3)
    if child.stdout is not None: child.stdout.close()

def observed(child, timeout=3):
    import select
    if not select.select([child.stdout],[],[],timeout)[0]:
        raise TimeoutError('child not ready')
    line=child.stdout.readline().strip()
    if line not in ('POOL','SOLO') or child.poll() is not None:
        raise RuntimeError('invalid child state')
    return line

def rehearse():
    with tempfile.TemporaryDirectory(prefix='pearl-process-lab-') as d:
        path=Path(d)/'active.conf'
        child=None
        history=[]
        try:
            for mode in ('POOL','SOLO','POOL'):
                atomic_write(path,mode.encode())
                stop(child)
                child=launch(path)
                history.append(observed(child))
            if history!=['POOL','SOLO','POOL']:
                raise RuntimeError('transition mismatch')
        finally:
            stop(child)
        return dict(live=False,lab_only=True,transitions=history,
                    dummy_process_stopped=child is not None and child.poll() is not None,
                    real_miner_restart_tested=False)

if __name__=='__main__':
    print(json.dumps(rehearse()))
