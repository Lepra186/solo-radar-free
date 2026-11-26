"""Persistent safety latch for the in-memory virtual rig only.
Single-process simulation: tick independently of strategy, no HiveOS API.
An armed marker survives a crash; never automatically clear a fault.
"""
import json
import os
import tempfile
from pathlib import Path
from pearl_hunter_budget import integer
from pearl_hunter_virtual_executor import VirtualRig

class Guard:
    def __init__(self, directory):
        self.directory=Path(directory)
        self.path=self.directory/'virtual_guard.json'

    def read(self):
        try:
            data=json.loads(self.path.read_text())
        except FileNotFoundError:
            return {'state':'idle','deadline':0,'heartbeat':0}
        if (type(data) is not dict or set(data)!={'state','deadline','heartbeat'}
                or data['state'] not in ('idle','armed','blocked')):
            raise ValueError('invalid guard')
        integer(data['deadline']); integer(data['heartbeat'])
        if data['state']=='armed' and not data['heartbeat']<data['deadline']:
            raise ValueError('invalid guard timing')
        return data

    def write(self, state, deadline=0, heartbeat=0):
        self.directory.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(dir=self.directory)
        try:
            with os.fdopen(fd,'w') as f:
                json.dump(dict(state=state,deadline=deadline,heartbeat=heartbeat),f)
                f.flush(); os.fsync(f.fileno())
            os.replace(tmp,self.path)
            dfd=os.open(self.directory,os.O_RDONLY|os.O_DIRECTORY)
            try: os.fsync(dfd)
            finally: os.close(dfd)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)

    def block(self):
        self.write('blocked')

    def arm(self, now, deadline):
        integer(now); integer(deadline)
        if self.read()['state']!='idle' or not 0<deadline-now<=120:
            raise ValueError('guard not available')
        self.write('armed',deadline,now)

    def heartbeat(self, now):
        d=self.read()
        if d['state']=='armed' and d['heartbeat']<=now<d['deadline']:
            self.write('armed',d['deadline'],now)

    def complete(self):
        if self.read()['state']=='armed': self.write('idle')

class VirtualWatchdog:
    def __init__(self,directory,rig,heartbeat_timeout=30):
        if type(rig) is not VirtualRig or type(heartbeat_timeout) is not int or heartbeat_timeout<=0:
            raise ValueError('virtual rig only')
        self.guard=Guard(directory); self.rig=rig; self.timeout=heartbeat_timeout

    def step(self,now):
        integer(now)
        try:
            d=self.guard.read()
            fault=(d['state']=='blocked' or (d['state']=='armed' and
                    (now<d['heartbeat'] or now>=d['deadline'] or now-d['heartbeat']>=self.timeout)))
            state=self.rig.poll(now)
            fault=fault or (d['state']=='idle' and (state.sheet_id==2 or self.rig.pending and self.rig.pending[0]==2))
        except (OSError,ValueError,TypeError):
            fault=True; state=None
        if not fault: return {'status':'monitoring','live':False}
        persisted=True
        try: self.guard.block()
        except OSError: persisted=False
        try:
            state=self.rig.poll(now)
        except ConnectionError:
            return {'status':'unreachable','blocked':True,'persisted':persisted,'live':False}
        if state.sheet_id not in (1,2): status='unknown_sheet'
        elif state.sheet_id==1 and self.rig.pending is None: status='pool_confirmed'
        elif self.rig.pending and self.rig.pending[0]==1: status='awaiting_pool'
        else: status='pool_requested' if self.rig.request(1,now) else 'pool_rejected'
        return {'status':status,'blocked':True,'persisted':persisted,'live':False}
