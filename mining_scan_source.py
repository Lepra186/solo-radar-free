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
