"""Conservative per-project facts extracted from sourced metadata and announcement text.

Never confuse repository creation, publication, discovery, and mainnet dates.
"""
import re
from datetime import datetime, timezone, timedelta
from gpu_assessment import extract_utc_launch

ALGORITHMS = (
    ("KawPow", r"\bkawpow\b"),
    ("Etchash", r"\betchash\b"),
    ("Ethash", r"\bethash\b"),
    ("ProgPoW", r"\bprogpow\b"),
    ("FishHash", r"\bfishhash\b"),
    ("Autolykos", r"\bautolykos\b"),
    ("Equihash", r"\bequihash\b"),
    ("Octopus", r"\boctopus\b"),
    ("Verthash", r"\bverthash\b"),
    ("RandomX", r"\brandomx\b"),
    ("SHA-256", r"\bsha[\s-]?256d?\b"),
)
GPU = re.compile(r"\b(gpu|nvidia|geforce|cuda|radeon|amd|opencl)\b", re.I)
SOLO = re.compile(r"\bsolo(?:[- ]pool|[- ]mining)?\b", re.I)
POOL = re.compile(r"\b(pool|stratum|pplns|pps\+?)\b", re.I)
TICKER = re.compile(r"\b(?:ticker|symbol)\s*[:：]\s*\$?([A-Za-z0-9]{2,12})\b", re.I)
COIN = re.compile(r"\bcoin\s*name\s*[:：]\s*([^\r\n|]{2,60})", re.I)

def valid_iso(raw):
    if not raw or not isinstance(raw, str):
        return None
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if not value.tzinfo:
            return None
        return value.astimezone(timezone.utc).isoformat(timespec="minutes")
    except ValueError:
        return None

# Calendar dates are separate from exact UTC timestamps. Only explicit
# network launch language is accepted; release/commit dates are not launches.
MONTH=r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
DATE=r"(?:20\d{2}-\d{2}-\d{2}|\d{1,2}\s+"+MONTH+r"\s+20\d{2}|"+MONTH+r"\s+\d{1,2},?\s+20\d{2})"
LAUNCH_DAY=re.compile(r"\b(?:mainnet\s+(?:has\s+been\s+live\s+since|(?:is\s+)?live\s+since|(?:was\s+)?launched(?:\s+on)?|launch(?:\s+date)?|start(?:ed)?(?:\s+on)?)|(?:network|chain)\s+(?:has\s+been\s+live\s+since|live\s+since|launched(?:\s+on)?|launch(?:\s+date)?)|genesis(?:\s+block)?(?:\s+date)?|launch(?:ed)?(?:\s+on)?)\s*[:–—-]?\s*("+DATE+r")\b",re.I)

def launch_calendar_days(body):
    days=[]
    for match in LAUNCH_DAY.finditer(str(body or "")[:40000]):
        for fmt in ("%Y-%m-%d","%d %B %Y","%d %b %Y","%B %d %Y","%b %d %Y"):
            try:
                days.append(datetime.strptime(match.group(1).replace(",",""),fmt).date())
                break
            except ValueError:
                continue
    return days

def launch_evidence(item):
    """Earliest explicit launch claim, with conservative calendar precision."""
    facts=item.get("facts") or {}
    website=item.get("website_research") or {}
    candidates=[]
    texts=[item.get("title"),item.get("body"),(item.get("discovery_readme") or {}).get("text")]
    for raw in texts:
        for day in launch_calendar_days(raw):
            candidates.append((day,None))
        exact=extract_utc_launch(str(raw or ""))
        if exact:
            candidates.append((exact.date(),exact))
    for raw in (facts.get("launch_claim_utc"),website.get("launch_utc")):
        iso=valid_iso(raw)
        if iso:
            exact=datetime.fromisoformat(iso)
            candidates.append((exact.date(),exact))
    for raw in (facts.get("launch_claim_date"),website.get("launch_date")):
        if isinstance(raw,str):
            try:
                candidates.append((datetime.strptime(raw,"%Y-%m-%d").date(),None))
            except ValueError:
                pass
    if not candidates:
        return None,None
    day=min(d for d,_ in candidates)
    exact=min((t for d,t in candidates if d==day and t is not None),default=None)
    return day,exact

def historical_launch(item,now,max_days=7):
    day,exact=launch_evidence(item)
    if exact:
        return now-exact>timedelta(days=max_days)
    # Allow one extra calendar day for unspecified time zone.
    return bool(day and (now.date()-day).days>max_days+1)

def get_facts(body, *, publication=None, repo_created=None, repo_updated=None, kind="", max_chars=2400):
    body = re.sub(r"<[^>]{0,300}>", " ", body or "")[:max(0,min(max_chars,40000))]
    algorithms = [name for name, regex in ALGORITHMS if re.search(regex, body, re.I)]
    tick = TICKER.search(body)
    coin = COIN.search(body)
    launch = extract_utc_launch(body)
    return {
        "algorithm": ", ".join(algorithms[:2]) if algorithms else None,
        "ticker": tick.group(1).upper() if tick else None,
        "coin_name": coin.group(1).strip()[:50] if coin else None,
        "gpu_mentioned": bool(GPU.search(body)) or any(x in algorithms for x in (
            "KawPow","Etchash","Ethash","ProgPoW","FishHash","Autolykos","Equihash","Octopus","Verthash")),
        "solo_mentioned": bool(SOLO.search(body)),
        "pool_mentioned": bool(POOL.search(body)),
        "launch_claim_utc": launch.isoformat(timespec="minutes") if launch else None,
        "launch_claim_date": min(launch_calendar_days(body)).isoformat() if launch_calendar_days(body) else None,
        "publication_utc": valid_iso(publication),
        "repo_created_utc": valid_iso(repo_created) if kind=="repository" else None,
        "repo_updated_utc": valid_iso(repo_updated) if kind=="repository" else None,
    }
