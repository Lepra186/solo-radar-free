"""Mining Scan public pool-directory verification, not new-coin discovery.

The directory's data is only corroboration for pre-existing candidates.
Respect source freshness with a one-hour project-wide cache.
"""
import json
from datetime import datetime,timezone,timedelta
from coin_filter import is_coin

URL="https://mining-scan.com/api/export/coins"
REFRESH=timedelta(hours=1)
ALGORITHMS={"kawpow","ethash","etchash","progpow","fishhash","autolykos",
            "equihash","octopus","verthash","firopow","zelhash","cuckoocycle","ubqhash"}

def timestamp(s):
    if not isinstance(s,str):return None
    try:
        t=datetime.fromisoformat(s.replace("Z","+00:00"))
        return t.astimezone(timezone.utc) if t.tzinfo else None
    except ValueError:
        return None

def parse_directory(payload):
    if not isinstance(payload,dict):raise ValueError("Invalid directory object")
    meta=payload.get("meta") or {}
    if not isinstance(meta,dict) or meta.get("stale") is True or meta.get("state")=="down":
        raise ValueError("Mining Scan source is stale or down")
    rows=payload.get("data")
    if not isinstance(rows,list):raise ValueError("Coin directory has no data")
    coins=[]
    for raw in rows[:1000]:
        if not isinstance(raw,dict):continue
        algorithm=str(raw.get("algorithm") or "").lower()
        symbol=str(raw.get("symbol") or "").upper()
        name=str(raw.get("coin_name") or "")
        if not symbol or not name or not any(a in algorithm for a in ALGORITHMS):
            continue
        coins.append({
          "symbol":symbol[:16],"name":name[:90],
          "algorithm":str(raw.get("algorithm") or "")[:40],
          "pools":raw.get("pool_count"),
          "blocks_48h":raw.get("blocks_48h"),
          "last_block_at":raw.get("last_block_at"),
          "network_hashrate":raw.get("network_hashrate"),
          "network_hashrate_unit":raw.get("network_hashrate_unit"),
          "total_miners":raw.get("total_miners"),
          "asset_key":str(raw.get("asset_key") or "")[:100],
          "slug":str(raw.get("slug") or "")[:100]
        })
    return {"checked_at":meta.get("generated_at"),"stale":False,
            "source":URL,"coins":coins[:400]}

def matches_for(topics,listing):
    # Both ticker AND coin-name matching needed; tickers can collide across coins.
    found={}
    catalog=listing.get("coins") or []
    for key,item in topics.items():
        if not isinstance(item,dict) or not is_coin(key,item):continue
        facts=item.get("facts") or {}
        ticker=str(facts.get("ticker") or "").upper()
        title=str(item.get("title") or "").lower()
        for coin in catalog:
            name=coin["name"].lower()
            if ticker and ticker!=coin["symbol"]:continue
            if len(name)<5 or name not in title:continue
            found[key]={"source":"Mining Scan","checked_at":listing.get("checked_at"),
                        "symbol":coin["symbol"],"name":coin["name"],
                        "algorithm":coin["algorithm"],"pools_reported":coin["pools"],
                        "blocks_48h_reported":coin["blocks_48h"],
                        "last_block_at":coin["last_block_at"],
                        "network_hashrate_reported":coin.get("network_hashrate"),
                        "network_hashrate_unit":coin.get("network_hashrate_unit"),
                        "total_miners_reported":coin.get("total_miners"),
                        "note":"Каталог пулов, не независимая проверка mainnet или выплат"}
            break
    return found

def refresh(fetch,state,now):
    previous=state.get("mining_scan")
    checked=timestamp((previous or {}).get("fetched_at"))
    if checked and now-checked<REFRESH:return previous,False
    try:
        raw=json.loads(fetch(URL))
        listing=parse_directory(raw)
        listing["fetched_at"]=now.isoformat(timespec="seconds")
        return listing,True
    except Exception as exc:
        print("Mining Scan evidence unavailable:",type(exc).__name__)
        return (previous or {}),False


def catalog_discovery(listing, previous, now):
    """Detect additions to successive fresh catalogs, not blockchain launch dates."""
    previous = previous if isinstance(previous, dict) else {}
    checked = timestamp(listing.get("checked_at"))
    if not checked or not timedelta(0) <= now-checked <= timedelta(hours=6):
        return previous, []
    if previous.get("snapshot_at") and (timestamp(previous["snapshot_at"]) or checked) >= checked:
        return previous, []
    rows = listing.get("coins") or []
    if not rows:
        return previous, []
    def identity(row):
        asset = str(row.get("asset_key") or "").strip().lower()
        return "asset:"+asset if asset else "coin:"+"|".join(str(row.get(k) or "").strip().lower() for k in ("name","symbol","algorithm"))
    known = dict(previous.get("known") or {})
    pending = dict(previous.get("pending") or {})
    baseline = bool(previous.get("snapshot_at"))
    stamp = now.isoformat(timespec="seconds")
    added = []
    for row in rows:
        key = identity(row)
        if key not in known:
            known[key] = stamp
            if baseline:
                candidate = {"name":row["name"],"symbol":row["symbol"],"algorithm":row["algorithm"],
                    "first_observed":stamp,"catalog_at":listing["checked_at"],"source":URL,
                    "pools_reported":row.get("pools"),"blocks_48h_reported":row.get("blocks_48h"),
                    "status":"new_catalog_entry_not_verified_launch"}
                pending[key] = candidate
                added.append(candidate)
    # Keep identities for the lifetime of this bounded catalog; prune pending only.
    pending = {key:row for key,row in pending.items() if timestamp(row.get("first_observed")) and now-timestamp(row["first_observed"]) <= timedelta(days=7)}
    return {"snapshot_at":listing["checked_at"],"known":known,"pending":pending}, added


# Public market discovery. No account, trade or wallet access.
GATE_PAIRS="https://api.gateio.ws/api/v4/spot/currency_pairs"
SAFE_MARKETS="https://safetrade.com/api/v2/trade/public/markets"

def exchange_pairs(payload, exchange):
    if not isinstance(payload,list) or not payload:
        raise ValueError("Empty or invalid exchange market list")
    out={}
    for row in payload:
        if not isinstance(row,dict):continue
        if exchange=="Gate":
            base=str(row.get("base") or "").upper()
            quote=str(row.get("quote") or "").upper()
            name=str(row.get("base_name") or "")
            status=str(row.get("trade_status") or "")
            enabled=status in ("tradable","sellable")
        else:
            base=str(row.get("base_unit") or "").upper()
            quote=str(row.get("quote_unit") or "").upper()
            name=str(row.get("base_name") or "")
            status=str(row.get("state") or "")
            enabled=status=="enabled"
        if not base or quote not in ("USDT","BTC","USDC","XBT"):continue
        out[base+"/"+quote]={"symbol":base,"quote":quote,"name":name[:100],
            "status":status,"sell_reported":enabled,"market_id":str(row.get("id") or "")[:40]}
    if not out:raise ValueError("No recognized market rows")
    return out

def market_watch(fetch, topics, catalog, previous, now):
    """Match ticker AND normalized full name; ticker-only is explicitly unverified."""
    import re
    previous=previous if isinstance(previous,dict) else {}
    state=dict(previous)
    changes=[]
    names={}
    def norm(value):return re.sub(r"[^a-z0-9]","",str(value or "").lower())
    for row in catalog.get("coins",[]):
        symbol=row.get("symbol")
        if symbol and row.get("name"):names.setdefault(symbol.upper(),set()).add(norm(row["name"]))
    for item in topics.values():
        if not isinstance(item,dict):continue
        facts=item.get("facts") or {}
        ticker=str(facts.get("ticker") or "").upper()
        if ticker and item.get("coin_class")=="coin_candidate":
            names.setdefault(ticker,set())
    for exchange,url in (("Gate",GATE_PAIRS),("SafeTrade",SAFE_MARKETS)):
        old=state.get(exchange) or {}
        last=timestamp(old.get("attempted_at"))
        if last and timedelta(0)<=now-last<timedelta(minutes=30):continue
        stamp=now.isoformat(timespec="seconds")
        try:
            markets=exchange_pairs(json.loads(fetch(url)),exchange)
            known=set(old.get("known") or [])
            pending=dict(old.get("pending") or {})
            if old.get("checked_at"):
                for pair,row in markets.items():
                    if pair in known or row["symbol"] not in names:continue
                    identity=bool(row["name"] and norm(row["name"]) in names[row["symbol"]] and len(names[row["symbol"]])==1)
                    event={**row,"pair":pair,"exchange":exchange,"identity_matched":identity,
                        "first_observed":stamp,"source":url}
                    pending[pair]=event
                    changes.append(event)
            state[exchange]={"attempted_at":stamp,"checked_at":stamp,"status":"ok",
                "known":sorted(known|set(markets)),"pending":pending,"market_count":len(markets),
                "current":{pair:row for pair,row in markets.items() if row["symbol"] in names}}
        except Exception as exc:
            state[exchange]={**old,"attempted_at":stamp,"status":"error","error":type(exc).__name__}
    return state,changes


def market_depth(book):
    """Simulate sell sizes at best bid reference, not actual orders."""
    import math
    def num(x):
        try:
            v=float(x)
            return v if not isinstance(x,bool) and math.isfinite(v) and v>0 else None
        except (ValueError,TypeError):return None
    def levels(rows,reverse):
        out=[]
        for row in rows or []:
            if not isinstance(row,(list,tuple)) or len(row)<2:continue
            p,q=num(row[0]),num(row[1])
            if p and q:out.append((p,q))
        return sorted(out,reverse=reverse)
    bids=levels(book.get("bids"),True)
    asks=levels(book.get("asks"),False)
    if not bids or not asks:return {"status":"empty_or_invalid_book"}
    bid,ask=bids[0][0],asks[0][0]
    if bid>ask:return {"status":"crossed_book"}
    cases=[]
    for target in (10,50,100):
        amount=target/bid
        remaining=amount
        proceeds=0
        for price,quantity in bids:
            take=min(remaining,quantity)
            proceeds+=take*price
            remaining-=take
            if remaining<=amount*1e-10:break
        complete=remaining<=amount*1e-10
        cases.append({"reference_usdt":target,"coins":amount,"filled":complete,
            "proceeds_usdt":round(proceeds,8),"slippage_percent":round(max(0,100*(1-proceeds/target)),4) if complete else None})
    return {"status":"observed","bid":bid,"ask":ask,"spread_percent":round(100*(ask-bid)/((ask+bid)/2),4),
        "bid_depth_within_2pct_usdt":round(sum(p*q for p,q in bids if p>=bid*.98),8),
        "sell_scenarios":cases}

def liquidity_watch(fetch, topics, catalog, exchanges, previous, now):
    """Bounded read-only Gate USDT books. SafeTrade schema remains unverified."""
    from urllib.parse import quote
    previous=previous if isinstance(previous,dict) else {}
    last=timestamp(previous.get("attempted_at"))
    if last and timedelta(0)<=now-last<timedelta(minutes=30):return previous
    gate=exchanges.get("Gate") or {}
    known=set(gate.get("known") or [])
    stamp=now.isoformat(timespec="seconds")
    # Retain only candidate tickers and explicit reference assets; never assert identity.
    candidates={str((item.get("facts") or {}).get("ticker") or "").upper()
        for item in topics.values() if isinstance(item,dict) and item.get("coin_class")=="coin_candidate"}
    # Only discovered candidate symbols; do not force unrelated reference assets.
    pairs=sorted(p for p in known if p.endswith("/USDT") and p.split("/")[0] in candidates and (gate.get("current") or {}).get(p,{}).get("name") and any(str((i.get("facts") or {}).get("ticker") or "").upper()==p.split("/")[0] and str((i.get("facts") or {}).get("coin_name") or "").strip().casefold()==str(gate["current"][p]["name"]).strip().casefold() for i in topics.values() if isinstance(i,dict) and i.get("coin_class")=="coin_candidate"))
    slot=int(now.timestamp()//1800)
    selected=[pairs[(slot*3+i)%len(pairs)] for i in range(min(3,len(pairs)))] if pairs else []
    rows={}
    for pair in selected:
        market=quote(pair.replace("/","_"),safe="")
        base="https://api.gateio.ws/api/v4/spot/"
        try:
            book=json.loads(fetch(base+"order_book?currency_pair="+market+"&limit=50"))
            metrics=market_depth(book)
            tickers=json.loads(fetch(base+"tickers?currency_pair="+market))
            ticker=next((t for t in tickers if t.get("currency_pair")==pair.replace("/","_")),{})
            rows[pair]={**metrics,"last":ticker.get("last"),"quote_volume_24h":ticker.get("quote_volume"),
                "checked_at":stamp,"identity_verified":False,"deposit_verified":False,
                "source":base+"order_book?currency_pair="+market}
        except Exception as exc:
            rows[pair]={"status":"error","error":type(exc).__name__,"checked_at":stamp}
    return {"attempted_at":stamp,"Gate":rows,"SafeTrade":{"status":"depth_schema_not_verified"},
            "note":"Snapshot simulation excluding fees; ticker identity and deposits unverified"}
