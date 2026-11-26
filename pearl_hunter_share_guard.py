"""Bounded SOLO share watchdog, scoped to the current systemd invocation."""
import json
import re
import subprocess
import time

UNIT = 'pearl-hunter-solo-candidate.service'
INTERVAL = 15
GRACE = 180
ACCEPTED = re.compile(r'\[pearlhash\]\s+GPU\s+[01]\s+Share accepted\s*\(', re.I)
SGR = re.compile(r'\x1b\[[0-9;:]*m')


def accepted_message(value):
    if isinstance(value,list):
        if len(value)>16384 or any(type(x) is not int or not 0<=x<=255 for x in value):
            return False
        try: value=bytes(value).decode('utf-8')
        except UnicodeError: return False
    return isinstance(value,str) and len(value)<=16384 and ACCEPTED.search(SGR.sub('',value)) is not None


def read_shares(start, now):
    r = subprocess.run(['/usr/bin/systemctl','show',UNIT,'-p','InvocationID','--value'],capture_output=True,text=True,timeout=3,check=True)
    invocation = r.stdout.strip()
    if not re.fullmatch(r'[0-9a-f]{32}', invocation) or invocation == '0'*32:
        return []
    r = subprocess.run(['/usr/bin/journalctl','-b','--no-pager','-o','json','-n','300','_SYSTEMD_INVOCATION_ID='+invocation,'_SYSTEMD_UNIT='+UNIT],capture_output=True,text=True,timeout=5,check=True)
    if len(r.stdout)>2_000_000: raise ValueError('journal oversized')
    times=[]
    for line in r.stdout.splitlines():
        x=json.loads(line)
        message=x.get('MESSAGE')
        if x.get('_SYSTEMD_INVOCATION_ID')!=invocation or x.get('_SYSTEMD_UNIT')!=UNIT or not accepted_message(message): continue
        stamp=int(x['__MONOTONIC_TIMESTAMP'])/1e6
        if start<=stamp<=now: times.append(stamp)
    return times


class ShareGuard:
    def __init__(self,start,probe=read_shares):
        self.start=start
        self.probe=probe
        self.last=None
        self.next=start
        self.failed=False

    def check(self,now):
        if self.failed or now<self.start:
            self.failed=True; return False
        if now>=self.next:
            self.next=now+INTERVAL
            try:
                for stamp in self.probe(self.start,now):
                    if self.start<=stamp<=now and (self.last is None or stamp>self.last): self.last=stamp
            except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
                pass
        if now-(self.start if self.last is None else self.last)>=GRACE:
            self.failed=True
        return not self.failed
