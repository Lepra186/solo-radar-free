"""Persistent read-only Peryn history; never controls mining."""
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from pearl_peryn import get
from pearl_hunter_sources import Point, peryn_point, observation, positive

def record(path, point, now):
    if not 0 <= now-point.timestamp <= 120:
        raise ValueError("stale sample")
    if type(point.height) is not int or point.height <= 0:
        raise ValueError("invalid height")
    positive(point.network_macs)
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS points (source TEXT, ts INTEGER, height INTEGER, macs REAL, PRIMARY KEY(source,ts))")
        old=db.execute("SELECT height,macs FROM points WHERE source=? AND ts=?",(point.source,point.timestamp)).fetchone()
        if old is not None and old != (point.height,point.network_macs):
            raise ValueError("conflicting duplicate")
        db.execute("INSERT OR IGNORE INTO points VALUES (?,?,?,?)",(point.source,point.timestamp,point.height,point.network_macs))
        db.execute("DELETE FROM points WHERE ts < ?",(now-7*86400,))
        recent=db.execute("SELECT MAX(height) FROM points WHERE source=? AND ts BETWEEN ? AND ?",(point.source,point.timestamp-86400,point.timestamp-1)).fetchone()[0]
        if recent is not None and recent > point.height:
            return None
        row=db.execute("SELECT source,ts,height,macs FROM points WHERE source=? AND ts BETWEEN ? AND ? ORDER BY ts LIMIT 1",(point.source,point.timestamp-86400,point.timestamp-1800)).fetchone()
        if row is not None and point.height > row[2]:
            return observation(point,Point(*row))
        return None

def collect_once(path, fetch=lambda: get("/pool"), clock=time.time):
    data=fetch()
    now=int(clock())
    p=peryn_point(data,now)
    o=record(path,p,now)
    return dict(mode="SHADOW",live=False,signal="POOL",source=p.source,
                timestamp=p.timestamp,height=p.height,network_macs=p.network_macs,
                blocks_per_day=o.blocks_per_day if o else None,
                reason="needs_second_verified_source" if o else "history_warmup")

def main():
    path=Path.home()/".pearl-hunter-history.sqlite3"
    while True:
        try:
            result=collect_once(path)
        except Exception as exc:
            result=dict(mode="SHADOW",live=False,signal="POOL",error=type(exc).__name__)
        print(json.dumps(result),flush=True)
        time.sleep(60)

if __name__=="__main__":
    main()
