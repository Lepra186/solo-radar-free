"""Unified public shadow service: archive, report and optional notification.
No rig access, revenue estimation or mining writes."""
import argparse
import json
import time
from pathlib import Path
from pearl_hunter_archive import collect
from pearl_hunter_notify import send

def step(directory, collector=collect, notifier=None):
    try:
        report=collector(directory)
        if report.get("live") is not False or report.get("signal")!="POOL":
            raise ValueError("unsafe report")
    except Exception as exc:
        return {"live":False,"signal":"POOL","error":type(exc).__name__}
    if notifier is not None:
        try:
            report={**report,"notification_ok":notifier(report) is True}
        except Exception:
            report={**report,"notification_ok":False}
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory",type=Path,default=Path.home()/".pearl-hunter")
    p.add_argument("--once",action="store_true")
    p.add_argument("--telegram-token-file",type=Path)
    p.add_argument("--telegram-chat-id",type=int)
    a=p.parse_args()
    if (a.telegram_token_file is None)!=(a.telegram_chat_id is None):
        p.error("both Telegram options required")
    last=None
    while True:
        start=time.monotonic()
        notify=None
        if a.telegram_token_file is not None and (last is None or start-last>=3600):
            notify=lambda r:send(r,a.telegram_token_file,a.telegram_chat_id)
            last=start
        report=step(a.directory,notifier=notify)
        print(json.dumps(report,allow_nan=False),flush=True)
        if a.once:
            return int("error" in report)
        time.sleep(max(0,60-(time.monotonic()-start)))

if __name__=="__main__":
    raise SystemExit(main())
