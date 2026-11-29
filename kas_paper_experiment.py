"""Independent read-only KAS paper test, not the recovered v0.4.
Hourly replay of actual closed Gate candles; signals precede next-open fills.
No API keys, exchange orders or private endpoints.
"""
import json, math, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

H=3600
START=int(datetime(2026,11,29,16,tzinfo=timezone.utc).timestamp())
END=START+24*H
INITIAL=2000.0
FEE=.001
SLIP=.001

def fetch(pair,start,end):
    result={}
    for left in range(start,end,500*H):
        right=min(end,left+500*H)
        url="https://api.gateio.ws/api/v4/spot/candlesticks?"+urllib.parse.urlencode(dict(currency_pair=pair,interval="1h",**{"from":left,"to":right-1}))
        req=urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"KAS-paper/1"})
        with urllib.request.urlopen(req,timeout=20) as res:
            rows=json.load(res)
        for r in rows:
            if len(r)<6 or str(r[-1]).lower()=="false": continue
            t=int(r[0]); v,c,hi,lo,o=map(float,r[1:6])
            if left<=t<right and t%H==0 and all(math.isfinite(x) for x in (v,c,hi,lo,o)) and 0<lo<=min(o,c)<=max(o,c)<=hi and v>=0:
                result[t]=(o,c,hi,lo,v)
    if any(t not in result for t in range(start,end,H)):
        raise ValueError(f"{pair}: missing hourly candles; no fabricated fills")
    return result

def ema(a,n):
    v=sum(a[:n])/n
    for x in a[n:]: v+=(x-v)*2/(n+1)
    return v

def rsi(a):
    d=[b-a for a,b in zip(a,a[1:])][-14:]
    g=sum(max(x,0) for x in d); l=sum(max(-x,0) for x in d)
    return 100*g/(g+l) if g+l else 50

def replay(k,b,start,end):
    kas=INITIAL; cash=0.; sold=0.; sell_price=0.; sale_t=0; trades=[]
    peak=INITIAL; drawdown=0.; initial_price=k[start][0] if start<end else k[start-H][1]
    peak_usdt=INITIAL*initial_price; dd_usdt=0.
    for t in range(start,end,H):
        history=[k[u] for u in range(t-72*H,t,H)]
        c=[x[1] for x in history]; p=c[-1]; e20=ema(c,20); e50=ema(c,50); r=rsi(c)
        btc=[b[u][1] for u in range(t-24*H,t,H)]
        btc_ret=btc[-1]/btc[0]-1
        vol=history[-1][4]/max(1e-30,sum(x[4] for x in history[-21:-1])/20)
        o=k[t][0]
        if cash==0 and r>=62 and p>=e20*1.012 and p>=e50 and btc_ret<.04 and vol>=.8:
            sold=kas*.2; sell_price=o*(1-SLIP); cash=sold*sell_price*(1-FEE); kas-=sold; sale_t=t
            trades.append(dict(t=t,side="SELL",price=sell_price,kas=sold))
        elif cash>0:
            buy=o*(1+SLIP); amount=cash*(1-FEE)/buy
            # Target at least 1% more KAS, or risk-limited return after adverse rally / 72h.
            if (p<=sell_price*.975 and r<=52 and amount>=sold*1.01) or p>=sell_price*1.05 or t-sale_t>=72*H:
                kas+=amount; trades.append(dict(t=t,side="BUY",price=buy,kas=amount,delta=amount-sold))
                cash=0.; sold=0.
        mark=k[t][1]; equivalent=kas+cash*(1-FEE)/(mark*(1+SLIP))
        peak=max(peak,equivalent); drawdown=max(drawdown,1-equivalent/peak)
        usd=kas*mark+cash; peak_usdt=max(peak_usdt,usd); dd_usdt=max(dd_usdt,1-usd/peak_usdt)
    last=k[end-H][1]
    equivalent=kas+cash*(1-FEE)/(last*(1+SLIP))
    return dict(start=start,end=end,hours=(end-start)//H,initial_kas=INITIAL,kas=round(kas,8),usdt=round(cash,8),kas_equivalent=round(equivalent,8),delta_kas=round(equivalent-INITIAL,8),price=last,drawdown_kas_pct=round(100*drawdown,4),drawdown_usdt_pct=round(100*dd_usdt,4),trades=trades)

def selftest():
    t=100*H
    k={u:(1.,1.,1.01,.99,100.) for u in range(t-72*H,t+24*H,H)}
    x=replay(k,k,t,t+24*H)
    assert x["kas_equivalent"]==INITIAL and not x["trades"]
    assert abs(rsi([1]*20)-50)<1e-9
    assert abs(ema([1]*72,20)-1)<1e-9
    print("Synthetic checks passed")

def main():
    selftest()
    if "--selftest" in sys.argv: return
    now=int(time.time())//H*H
    cutoff=min(now,END)
    # Backtest ends strictly before prospective experiment.
    hist_end=min(now,START)
    hist_start=hist_end-90*24*H
    k=fetch("KAS_USDT",hist_start-72*H,cutoff)
    b=fetch("BTC_USDT",hist_start-72*H,cutoff)
    result={"strategy":"fixed-v1","fee_each_side":FEE,"slippage_each_side":SLIP,"history":replay(k,b,hist_start,hist_end),"paper":replay(k,b,START,cutoff) if cutoff>START else None,"complete":cutoff>=END}
    print(json.dumps(result,ensure_ascii=False))
    with open("kas-paper-report.json","w") as f: json.dump(result,f,ensure_ascii=False,indent=2)

if __name__=="__main__": main()
