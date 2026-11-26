"""Linux-only durable shadow ledger. Never issues mining commands."""
import json
import os
import fcntl
import tempfile
from pathlib import Path
from dataclasses import asdict
from contextlib import contextmanager
from pearl_hunter_budget import Ledger

@contextmanager
def transaction(directory):
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(directory / "ledger.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = directory / "ledger.json"
        if path.exists():
            data = json.loads(path.read_text())
            if (type(data) is not dict or
                set(data) != {"version", "last_end", "credits", "spent"} or
                type(data["version"]) is not int or data["version"] != 1 or
                type(data["credits"]) is not list):
                raise ValueError("invalid ledger schema")
            data.pop("version")
            ledger = Ledger(**data)
        else:
            ledger = Ledger()
        yield ledger
        fd, tmp = tempfile.mkstemp(dir=directory)
        try:
            with os.fdopen(fd, "w") as stream:
                json.dump({"version": 1, **asdict(ledger)}, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, path)
            dfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

def shadow_interval(directory, start, end, daily_micro, candidate, verified_pool):
    """Only simulated intervals; caller must verify ordinary-pool telemetry.
    Return after durable commit, not before. Missing telemetry earns nothing.
    """
    with transaction(directory) as ledger:
        if candidate and verified_pool and daily_micro > 0 and ledger.reserve_solo(start,end,daily_micro):
            mode = "SIMULATED_SOLO"
        else:
            ledger.record_pool(start,end,daily_micro,verified_pool)
            mode = "POOL"
        result = {"mode":mode,"available_micro":ledger.available(end),
                  "spent_micro":ledger.spent,"live":False}
    return result
