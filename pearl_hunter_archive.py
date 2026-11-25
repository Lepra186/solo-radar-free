"""Persist public monitoring snapshots for later causal replay; no rig access."""
import json
import sqlite3
import time
from pathlib import Path
from contextlib import closing
from pearl_hunter_monitor import cycle

def save(path, report):
    if report.get("live") is not False or report.get("signal")!="POOL":
        raise ValueError("only public shadow reports")
    ts=report["timestamp"]
    if type(ts) is not int or ts<0:
        raise ValueError("invalid timestamp")
    payload=json.dumps(report,allow_nan=False,sort_keys=True)
    with closing(sqlite3.connect(path,timeout=5)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS snapshots (ts INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        old=db.execute("SELECT payload FROM snapshots WHERE ts=?",(ts,)).fetchone()
        if old and old[0]!=payload:
            raise ValueError("conflicting snapshot")
        db.execute("INSERT OR IGNORE INTO snapshots VALUES (?,?)",(ts,payload))
        db.execute("DELETE FROM snapshots WHERE ts<?",(ts-7*86400,))

def read(path):
    with closing(sqlite3.connect(path)) as db:
        return [json.loads(r[0]) for r in db.execute("SELECT payload FROM snapshots ORDER BY ts")]

def collect(directory, monitor=cycle):
    directory=Path(directory)
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    report=monitor(directory/"points.sqlite3")
    save(directory/"snapshots.sqlite3",report)
    return report

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory",type=Path,default=Path.home()/".pearl-hunter")
    p.add_argument("--once",action="store_true")
    a=p.parse_args()
    while True:
        start=time.monotonic()
        try:
            print(json.dumps(collect(a.directory),allow_nan=False),flush=True)
        except Exception as e:
            print(json.dumps(dict(live=False,signal="POOL",error=type(e).__name__)),flush=True)
            if a.once:
                raise SystemExit(1)
        if a.once:
            break
        time.sleep(max(0,60-(time.monotonic()-start)))
