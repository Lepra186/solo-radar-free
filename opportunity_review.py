"""Additional discovery signals and conservative sale readiness. No trading."""
import json,re
from datetime import datetime,timedelta
from urllib.parse import quote
from mining_scan_source import timestamp,market_depth
MINERS=("Lolliedieb/lolMiner-releases","rigelminer/rigel","Lolliedieb/lolMiner-preview")
def miner_signals(fetch,previous,now):
    previous=previous or {}; last=timestamp(previous.get("attempted_at"))
    if last and timedelta(0)<=now-last<timedelta(hours=1):return previous
    known=set(previous.get("known",[])); findings=dict(previous.get("findings",{})); successes=0; initialized=set(previous.get("initialized",[]))
    for repo in MINERS:
        try:
            rows=json.loads(fetch("https://api.github.com/repos/"+repo+"/releases?per_page=5"))
            if not isinstance(rows,list):raise ValueError("invalid releases")
            successes+=1
            for row in rows:
                if not isinstance(row,dict) or row.get("draft"):continue
                dt=timestamp(row.get("published_at")); key=repo+":"+str(row.get("id"))
                if not dt or not timedelta(0)<=now-dt<=timedelta(days=14):continue
                if key not in known:
                    lines=[line.strip()[:250] for line in str(row.get("body") or "").splitlines() if re.search(r"\b(?:add(?:ed|s)?|support(?:ed|s)?|new)\b",line,re.I) and re.search(r"\b(?:coin|mining|algorithm|algo|pow)\b",line,re.I)]
                    if lines:
                        findings[key]={"miner":repo,"title":str(row.get("name") or row.get("tag_name") or "")[:100],"published_at":row["published_at"],"lines":lines[:5],"url":"https://github.com/"+repo+"/releases","status":"software_support_hint","new":repo in initialized}
                known.add(key)
            initialized.add(repo)
        except Exception as exc:print("Miner release source unavailable:",repo,type(exc).__name__)
    findings={k:v for k,v in findings.items() if timestamp(v.get("published_at")) and now-timestamp(v["published_at"])<=timedelta(days=14)}
    return {"attempted_at":now.isoformat(),"sources_available":successes,"known":sorted(known)[-300:],"initialized":sorted(initialized),"findings":findings}

def coin_identity(item):
    f=item.get("facts") or {}; title=str(item.get("title") or "")
    m=re.search(r"Coin Name:\s*(.+?)\s+Ticker:\s*\$?([A-Za-z0-9]{2,12})\b",title,re.I) or re.search(r"(?:^|\]\s*|—\s*)([A-Za-z0-9][A-Za-z0-9 ._-]{1,50}?)\s*\(([A-Za-z0-9]{2,12})\)",title)
    if m:return m.group(1).strip(),m.group(2).upper()
    name=f.get("coin_name"); ticker=f.get("ticker")
    return (name,ticker.upper()) if isinstance(name,str) and isinstance(ticker,str) else (None,None)
def norm(s):return re.sub(r"[^a-z0-9]","",str(s or "").lower())
def gate_deposit(payload):
    # Only explicit chain-level flags count. Never infer enabled from missing data.
    chains=payload.get("chains") if isinstance(payload,dict) else None
    if not isinstance(chains,list):return []
    return [{"chain":str(c.get("name") or c.get("chain") or "")[:60],"deposit_enabled":not c["deposit_disabled"]} for c in chains if isinstance(c,dict) and isinstance(c.get("deposit_disabled"),bool)]
def sale_checks(fetch,topics,exchanges,previous,now):
    previous=previous or {};last=timestamp(previous.get("attempted_at"))
    if last and timedelta(0)<=now-last<timedelta(minutes=30):return previous
    known={}
    for key,item in topics.items():
        if not isinstance(item,dict) or item.get("coin_class")!="coin_candidate":continue
        name,ticker=coin_identity(item)
        if name and ticker and re.fullmatch(r"[A-Z0-9]{2,12}",ticker):known.setdefault(ticker,set()).add(norm(name))
    rows={};stamp=now.isoformat()
    pairs=[]
    for exchange in ("Gate","SafeTrade"):
        snap=exchanges.get(exchange) or {}; at=timestamp(snap.get("checked_at"))
        if snap.get("status")!="ok" or not at or not timedelta(0)<=now-at<=timedelta(hours=1):continue
        current=snap.get("current") or {}
        for pair,market in current.items():
            ticker=pair.split("/")[0]
            if pair.endswith("/USDT") and ticker in known and len(known[ticker])==1 and norm(market.get("name")) in known[ticker]:pairs.append((exchange,pair,market,ticker))
    pairs.sort(key=lambda x:(x[0],x[1]))
    if pairs:
        start=(int(now.timestamp()//1800)*2)%len(pairs)
        pairs=[pairs[(start+i)%len(pairs)] for i in range(min(2,len(pairs)))]
    for exchange,pair,market,ticker in pairs:
        identity=len(known[ticker])==1 and norm(market.get("name")) in {norm(x) for x in known[ticker]}
        out={"exchange":exchange,"pair":pair,"checked_at":stamp,"name_match":identity,"coin_name":market.get("name"),"network_match":False,"trade_status":market.get("status"),"sell_reported":market.get("sell_reported") is True,"deposit_chains":[]}
        try:
            if exchange=="Gate":
                base="https://api.gateio.ws/api/v4/spot/"; mid=quote(pair.replace("/","_"),safe="")
                book=json.loads(fetch(base+"order_book?currency_pair="+mid+"&limit=50"))
                try:out["deposit_chains"]=gate_deposit(json.loads(fetch(base+"currencies/"+quote(ticker,safe=""))))
                except Exception:pass
            else:
                mid=str(market.get("market_id") or "")
                if not re.fullmatch(r"[A-Za-z0-9_-]{2,40}",mid):raise ValueError("unknown market id")
                base="https://safetrade.com/api/v2/trade/public/";book=json.loads(fetch(base+"markets/"+mid+"/depth"))
            out["depth"]=market_depth(book)
        except Exception as exc:out["error"]=type(exc).__name__
        rows[exchange+":"+pair]=out
    return {"attempted_at":stamp,"rows":rows,"note":"Network identity and actual deposits not verified; no trade recommendation."}
def decision(item,rows,now):
    name,ticker=coin_identity(item)
    stage=(item.get("mining_readiness") or {}).get("stage")
    activity=stage in ("rpc_height_advanced","height_advanced","rpc_head_reported","activity_reported")
    matches=[r for r in rows.values() if ticker and r.get("pair","").split("/")[0]==ticker]
    fresh=[r for r in matches if r.get("name_match") is True and norm(name) and norm(r.get("coin_name"))==norm(name) and timestamp(r.get("checked_at")) and timedelta(0)<=now-timestamp(r["checked_at"])<=timedelta(hours=1)]
    label="Изучить условия добычи" if activity else "Наблюдать"
    reason="Есть признаки работы сети, но выплаты не проверены." if activity else "Работа сети и добыча пока не подтверждены."
    return {"action":label,"reason":reason,"sale":("Есть торговая пара, сеть и депозит требуют проверки." if fresh else "Свежих данных о продаже нет."),"markets":fresh[:3]}
