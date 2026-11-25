"""HiveOS read-only client. No PATCH, POST, or miner commands."""
import json
import os
import stat
import urllib.request
from pathlib import Path

BASE="https://api2.hiveos.farm/api/v2"
LIMIT=2*1024*1024

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return None

def token_from_file(path):
    flags=os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(Path(path),flags),"r") as f:
        info=os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or info.st_mode & 0o077:
            raise ValueError("token file must be owned by current user and private")
        token=f.read(8193).strip()
    if not token or len(token)>8192 or any(c.isspace() for c in token):
        raise ValueError("invalid token")
    return token

def ident(value):
    if type(value) is not int or value<=0:
        raise ValueError("invalid ID")
    return value

def worker_info(farm_id,worker_id,token,opener=None):
    farm_id=ident(farm_id)
    worker_id=ident(worker_id)
    if not isinstance(token,str) or not token or any(c.isspace() for c in token):
        raise ValueError("invalid token")
    if opener is None:
        opener=urllib.request.build_opener(NoRedirect()).open
    req=urllib.request.Request(
        BASE+f"/farms/{farm_id}/workers/{worker_id}",
        headers={"Authorization":"Bearer "+token,"Accept":"application/json"},method="GET")
    with opener(req,timeout=10) as response:
        raw=response.read(LIMIT+1)
    if len(raw)>LIMIT:
        raise ValueError("oversized response")
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get("id")!=worker_id:
        raise ValueError("unexpected worker identity")
    # Never log raw worker payload, wallet, IP or token.
    return data

def safe_summary(data):
    """Schema diagnostics only until actual HiveOS payload is verified."""
    return {"worker_id":ident(data.get("id")),
            "field_names":sorted(k for k in data if k in
                ("id","farm_id","flight_sheet_id","fs_id","stats","miners","gpu_stats","online")),
            "live":False,"eligible":False}
