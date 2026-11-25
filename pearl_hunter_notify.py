"""Standalone shadow report delivery. Explicit opt-in; no existing bot integration."""
import json
import urllib.request
import re
from pearl_hunter_hive_read import token_from_file, NoRedirect
from pearl_hunter_report import render

def send(report, token_file, chat_id, opener=None):
    if type(chat_id) is not int or chat_id == 0:
        raise ValueError("invalid chat ID")
    token=token_from_file(token_file)
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+",token):
        raise ValueError("invalid Telegram token")
    if opener is None:
        opener=urllib.request.build_opener(NoRedirect()).open
    body=json.dumps({"chat_id":chat_id,"text":render(report)}).encode()
    req=urllib.request.Request("https://api.telegram.org/bot"+token+"/sendMessage",
        data=body,headers={"Content-Type":"application/json"},method="POST")
    try:
        with opener(req,timeout=10) as response:
            result=json.loads(response.read(65537))
        if result.get("ok") is not True:
            return False
        return True
    except Exception:
        # HTTP errors can contain the token in their URL; never propagate them.
        return False
