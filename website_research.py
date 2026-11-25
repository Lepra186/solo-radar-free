"""Read bounded public project pages; all extracted facts are developer claims."""
import re, socket, ipaddress, http.client, ssl
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin
from datetime import datetime, timezone, timedelta
from project_facts import get_facts
from coin_filter import is_coin

class Page(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.hidden=0; self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","noscript"): self.hidden+=1
        if tag=="a":
            href=dict(attrs).get("href")
            if href: self.links.append(href)
        if tag in ("p","div","li","tr","br","h1","h2","h3","td"): self.parts.append("\n")
    def handle_endtag(self,tag):
        if tag in ("script","style","noscript"): self.hidden=max(0,self.hidden-1)
        if tag in ("p","div","li","tr","h1","h2","h3","td"): self.parts.append("\n")
    def handle_data(self,data):
        if not self.hidden: self.parts.append(data)

def public_page(url):
    # Resolve once and pin the connection to a public address. No redirects,
    # credentials, cookies, private addresses, or arbitrary ports.
    u=urlsplit(url)
    if u.scheme!="https" or not u.hostname or u.username or u.password or u.port not in (None,443):
        raise ValueError("unsafe URL")
    addresses=socket.getaddrinfo(u.hostname,443,type=socket.SOCK_STREAM)
    ips=[a[4][0] for a in addresses]
    if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):
        raise ValueError("nonpublic address")
    conn=http.client.HTTPSConnection(u.hostname,443,timeout=5,context=ssl.create_default_context())
    conn._create_connection=lambda address,timeout=None,source_address=None: socket.create_connection((ips[0],443),timeout,source_address)
    try:
        conn.request("GET",u.path or "/",headers={"User-Agent":"SOLO-Radar/2.0","Accept":"text/html,text/plain"})
        res=conn.getresponse()
        if res.status!=200 or not any(x in res.getheader("Content-Type","").lower() for x in ("text/html","text/plain")):
            raise ValueError("page unavailable")
        return res.read(180000).decode("utf-8",errors="replace")
    finally: conn.close()

def extract(raw,url):
    p=Page();p.feed(raw[:180000])
    text=" ".join(" ".join(p.parts).split())[:40000]
    facts=get_facts(text,max_chars=40000)
    date=re.search(r"\b(?:mainnet\s+(?:launch|start)|launch date|launched on|genesis date)\s*[:–—-]?\s*(\d{1,2}\s+[A-Za-z]+\s+20\d{2}|[A-Za-z]+\s+\d{1,2},?\s+20\d{2}|20\d{2}-\d{2}-\d{2})",text,re.I)
    launch=None
    if date:
        for fmt in ("%d %B %Y","%B %d %Y","%d %b %Y","%b %d %Y","%Y-%m-%d"):
            try: launch=datetime.strptime(date.group(1).replace(",",""),fmt).date().isoformat();break
            except ValueError: pass
    reward=re.search(r"\b(?:block reward|reward per block)\s*[:–—-]?\s*(\d+(?:\.\d+)?)\s+([A-Z][A-Z0-9]{1,11})\b",text,re.I)
    fee=re.search(r"\bpool fee\s*[:–—-]?\s*(\d+(?:\.\d+)?)\s*%",text,re.I)
    out={"source_url":url,"status":"developer_claims","launch_date":launch,"launch_utc":facts["launch_claim_utc"],
         "algorithm":facts["algorithm"],"block_reward":reward.group(1)+" "+reward.group(2).upper() if reward else None,
         "pool_fee_percent":float(fee.group(1)) if fee else None}
    out["quotes"]=[m.group(0)[:150] for m in (date,reward,fee) if m]
    links=[]
    for href in p.links:
        target=urljoin(url,href);u=urlsplit(target)
        if u.scheme=="https" and u.hostname==urlsplit(url).hostname and not u.query and not u.fragment and re.search(r"/(?:docs|mining|mine|getting-started|guide)(?:/|$)",u.path,re.I):
            if target not in links:links.append(target)
    return out,links[:3]

def enrich(topics,now,fetch=public_page,limit=2):
    checked=found=0; cache={}
    # Reuse only fresh results for the exact same source URL, preserving timestamp.
    for item in topics.values():
        if not isinstance(item,dict):continue
        old=item.get("website_research") or {}
        url=old.get("source_url")
        try: last=datetime.fromisoformat(old.get("checked_at",""))
        except (ValueError,TypeError):continue
        if isinstance(url,str) and last.tzinfo and timedelta(0)<=now-last<timedelta(hours=12):
            if url not in cache or last>datetime.fromisoformat(cache[url]["checked_at"]):cache[url]=old
    for key,item in topics.items():
        if not isinstance(item,dict) or not is_coin(key,item):continue
        url=(item.get("github") or {}).get("homepage") or (item.get("links") or {}).get("website")
        if not isinstance(url,str):continue
        old=item.get("website_research") or {}
        try: last=datetime.fromisoformat(old.get("checked_at",""))
        except (ValueError,TypeError):last=None
        if old.get("source_url")==url and last and last.tzinfo and timedelta(0)<=now-last<timedelta(hours=12):continue
        if url not in cache:
            if checked>=limit:continue
            checked+=1
            try:
                result,links=extract(fetch(url),url)
                if links:
                    try:
                        extra,_=extract(fetch(links[0]),links[0])
                        for field in ("launch_date","launch_utc","algorithm","block_reward","pool_fee_percent"):
                            if not result.get(field) and extra.get(field):
                                result[field]=extra[field];result.setdefault("field_sources",{})[field]=links[0]
                        result["quotes"]+=extra["quotes"]
                    except Exception:pass
                cache[url]=result
            except Exception as exc:cache[url]={"status":"unavailable","source_url":url,"error":type(exc).__name__}
            cache[url]["checked_at"]=now.isoformat()
        item["website_research"]=dict(cache[url])
        if cache[url]["status"]=="developer_claims":found+=1
    return {"sites_checked":checked,"records_enriched":found}
