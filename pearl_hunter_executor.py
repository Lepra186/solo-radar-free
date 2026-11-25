"""Local advisory executor. Never issues HiveOS writes."""
import json
import os
import tempfile
from pathlib import Path
from pearl_hunter_plan import plan

def publish(directory, now, state, pool_sheet, solo_sheet):
    # Until a real durable reservation can be authenticated, only fallback is allowed.
    result=plan(now,state,pool_sheet,solo_sheet)
    result.update(timestamp=now,mode="SHADOW",live=False)
    directory=Path(directory)
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=directory)
    try:
        with os.fdopen(fd,"w") as f:
            json.dump(result,f,allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,directory/"advice.json")
        dfd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return result
