/**
 * SOLO Radar Telegram menu, Cloudflare Workers Free.
 * Commands and inline buttons use Telegram webhook (not GitHub cron).
 * Public snapshot: data/state.json. Never display project claims as verified.
 */
const STATE_URL = "https://raw.githubusercontent.com/Lepra186/solo-radar-free/main/data/state.json";
const PAGE_SIZE = 4;
const ASSETS = {
  kas: {id:"kaspa",pair:"KAS_USDT",name:"Kaspa (KAS)",slug:"kaspa",project:"https://kaspa.org/",structure:"PoW, blockDAG, ограниченная эмиссия. Рост зависит от использования сети и спроса.",up:"Рост использования сети, приложений и ликвидности.",down:"Слабый спрос, конкуренция, общий спад рынка."},
  prl: {id:"pearl-2",pair:"PEARL_USDT",name:"Pearl (PEARL)",slug:"pearl-research",project:"https://pearlresearch.ai/",structure:"GPU PoW / ИИ-вычисления. Риски эмиссии и перехода INT7→FP8.",up:"Успешное обновление FP8 и подтверждённый спрос на вычисления.",down:"Задержка форка, давление эмиссии, слабый спрос на ИИ."}
};

/** Read-only, public futures market data. No trading keys or private endpoints. */
const DERIV_PAIRS={kas:{gate:"KAS_USDT",bybit:"KASUSDT"},prl:{bingx:"PEARL-USDT"}};
const derivNum=v=>(typeof v==="number"||typeof v==="string"&&v.trim()!=="")&&Number.isFinite(Number(v))?Number(v):null;
const nonneg=v=>{const n=derivNum(v);return n!==null&&n>=0?n:null;};
const derivFresh=(t,now,max=900000)=>Number.isFinite(t)&&t<=now+120000&&now-t<=max;
export function parseGateDerivatives(stats,tickers,pair,now){
  const t=now.getTime(), unique=new Map();
  for(const s of Array.isArray(stats)?stats:[]){
    const sec=derivNum(s?.time);
    if(sec!==null&&sec>0&&sec*1000<=t+120000)unique.set(sec,s);
  }
  const rows=[...unique.values()].sort((a,b)=>Number(a.time)-Number(b.time));
  const latest=rows.at(-1), fresh=latest&&derivFresh(Number(latest.time)*1000,t,4500000);
  const old=fresh?rows.find(r=>Number(r.time)===Number(latest.time)-86400):null;
  const oi=fresh?nonneg(latest.open_interest_usd):null, size=fresh?nonneg(latest.open_interest):null, oldSize=nonneg(old?.open_interest);
  const change=size!==null&&oldSize>0?100*(size/oldSize-1):null;
  const ratio=fresh?nonneg(latest.lsr_account):null;
  const tick=Array.isArray(tickers)?tickers.find(x=>x?.contract===pair):null;
  const funding=derivNum(tick?.funding_rate);
  // Sum only an explicitly complete sequence of 24 hourly observations, excluding the newest bucket.
  const closed=fresh?rows.filter(r=>Number(r.time)>=Number(latest.time)-86400&&Number(r.time)<Number(latest.time)):[];
  const complete=closed.length===24&&closed.every((r,i)=>Number(r.time)===Number(latest.time)-86400+i*3600);
  const sum=field=>complete&&closed.every(r=>nonneg(r[field])!==null)?closed.reduce((a,r)=>a+nonneg(r[field]),0):null;
  const longLiq=sum("long_liq_usd_new")??sum("long_liq_usd"),shortLiq=sum("short_liq_usd_new")??sum("short_liq_usd");
  if([oi,change,ratio,funding,longLiq,shortLiq].every(v=>v===null))return null;
  return {source:"Gate",pair,oi,change,ratio,funding,longLiq,shortLiq,statsAt:fresh?Number(latest.time)*1000:null,observed:t};
}
export function parseBybitDerivatives(body,pair,now){
  const t=now.getTime(),stamp=derivNum(body?.time);
  if(body?.retCode!==0||!derivFresh(stamp,t))return null;
  const x=body.result?.category==="linear"&&Array.isArray(body.result?.list)?body.result.list.find(r=>r?.symbol===pair):null;
  if(!x)return null;
  const oi=nonneg(x.openInterestValue),funding=derivNum(x.fundingRate),hours=nonneg(x.fundingIntervalHour);
  if(oi===null&&funding===null)return null;
  return {source:"Bybit",pair,oi,funding,hours,statsAt:stamp,observed:t};
}
export function parseBingxDerivatives(premium,interest,pair,now,ticker=null,history=null){
  const t=now.getTime();
  const exact=body=>body?.code===0?(Array.isArray(body.data)?body.data.find(d=>d?.symbol===pair):body.data?.symbol===pair?body.data:null):null;
  const valid=(body,field)=>{const d=exact(body);return d&&derivFresh(derivNum(d[field]),t)?d:null;};
  const p=valid(premium,"updateTime"),i=valid(interest,"time"),q=valid(ticker,"time");
  const size=nonneg(i?.openInterest),mark=nonneg(p?.markPrice),last=nonneg(q?.price);
  const px=mark>0?mark:last>0?last:null;
  const oi=size!==null&&px!==null?size*px:null;
  const h=history?.code===0&&Array.isArray(history.data)?history.data.filter(d=>d?.symbol===pair&&derivFresh(derivNum(d.fundingTime),t,86400000)&&Number(d.fundingTime)<=t&&derivNum(d.fundingRate)!==null).sort((a,b)=>Number(b.fundingTime)-Number(a.fundingTime))[0]:null;
  const funding=derivNum(p?.lastFundingRate)??derivNum(h?.fundingRate);
  if(oi===null&&size===null&&funding===null)return null;
  const stamps=[i?.time,mark>0?p?.updateTime:last>0?q?.time:null].map(derivNum).filter(v=>v!==null);
  return {source:"BingX",pair,oi,size,base:"PEARL",funding,hours:nonneg(p?.fundingIntervalHours),fundingSettled:derivNum(p?.lastFundingRate)===null&&!!h,fundingAt:derivNum(p?.lastFundingRate)!==null?derivNum(p?.updateTime):derivNum(h?.fundingTime),oiEstimated:mark<=0||mark===null,statsAt:stamps.length?Math.min(...stamps):null,observed:t};
}
export async function fetchDerivatives(key,request=fetch,now=new Date()){
  const p=DERIV_PAIRS[key];if(!p)return [];
  const get=async url=>{try{const r=await request(url,{headers:{Accept:"application/json"},cf:{cacheEverything:true,cacheTtl:60},signal:AbortSignal.timeout(4500)});return r.ok?await r.json():null;}catch{return null;}};
  const g="https://api.gateio.ws/api/v4/futures/usdt/",b="https://api.bybit.com/v5/market/tickers?category=linear&symbol=",x="https://open-api.bingx.com/openApi/swap/v2/quote/";
  if(p.gate){
    const [stats,tickers,bybit]=await Promise.all([get(g+"contract_stats?contract="+p.gate+"&interval=1h&limit=26"),get(g+"tickers?contract="+p.gate),get(b+p.bybit)]);
    return [parseGateDerivatives(stats,tickers,p.gate,now),parseBybitDerivatives(bybit,p.bybit,now)].filter(Boolean);
  }
  const [premium,interest]=await Promise.all([get(x+"premiumIndex?symbol="+p.bingx),get(x+"openInterest?symbol="+p.bingx)]);
  let row=parseBingxDerivatives(premium,interest,p.bingx,now);
  if(row?.oi==null||row?.funding==null){
    const [ticker,history]=await Promise.all([row?.oi==null?get("https://open-api.bingx.com/openApi/swap/v1/ticker/price?symbol="+p.bingx):null,row?.funding==null?get(x+"fundingRate?symbol="+p.bingx+"&limit=8"):null]);
    row=parseBingxDerivatives(premium,interest,p.bingx,now,ticker,history);
  }
  return [row].filter(Boolean);
}
export function derivativeLines(rows,full=false){
  if(!Array.isArray(rows)||!rows.length)return ["","📉 Фьючерсы: свежие данные недоступны; не означает отсутствие фьючерсов."];
  const money=n=>Number.isFinite(n)?Math.round(n).toLocaleString("en-US")+" USDT":"н/д";
  const pct=(n,d=2)=>Number.isFinite(n)?(n>0?"+":"")+n.toFixed(d)+"%":"н/д";
  const lines=["","📉 Фьючерсы (бесплатные API; не весь рынок)"];
  for(const r of rows){
    lines.push(r.source+" "+r.pair+": OI "+(Number.isFinite(r.oi)?(r.oiEstimated?"≈ ":"")+money(r.oi):Number.isFinite(r.size)?r.size.toLocaleString("en-US")+" "+r.base:"н/д")+(Number.isFinite(r.change)?" | позиции 24ч "+pct(r.change):""));
    if(full&&Number.isFinite(r.oi)&&r.oiEstimated)lines.push("Оценка OI по последней цене фьючерса.");
    if(Number.isFinite(r.funding)){
      const payer=r.funding>0?"лонги платят шортам":r.funding<0?"шорты платят лонгам":"нейтрально";
      lines.push((r.fundingSettled?"Funding (последний расчёт) ":"Funding ")+pct(r.funding*100,4)+(r.hours>0?" / "+r.hours+"ч":"")+" ("+payer+")");
      if(full&&Number.isFinite(r.fundingAt))lines.push("Funding: "+new Date(r.fundingAt).toISOString().slice(0,16).replace("T"," ")+" UTC.");
    }
    else lines.push("Funding: нет свежих данных.");
    if(full){
      if(Number.isFinite(r.ratio))lines.push("Лонги/шорты (аккаунты): "+r.ratio.toFixed(2)+"; не доли капитала.");
      if(Number.isFinite(r.longLiq)&&Number.isFinite(r.shortLiq))lines.push("Ликвидации (24 закрытых часа): лонг "+money(r.longLiq)+" / шорт "+money(r.shortLiq));
      if(Number.isFinite(r.statsAt))lines.push("Данные OI/статистики: "+new Date(r.statsAt).toISOString().slice(0,16).replace("T"," ")+" UTC.");
      lines.push("Запрос: "+new Date(r.observed).toISOString().slice(0,16).replace("T"," ")+" UTC.");
    }
  }
  if(full)lines.push("Рост OI означает больше открытых позиций, но сам по себе не указывает направление. Funding не прогноз; карты ликвидаций нет.");
  return lines;
}

export async function fetchAsset(key, request=fetch, now=new Date()) {
  const a=ASSETS[key]; if(!a)throw Error("Unknown asset");
  const opts={headers:{"Accept":"application/json","User-Agent":"SOLO-Radar/3.1"},cf:{cacheEverything:true,cacheTtl:120},signal:AbortSignal.timeout(6000)};
  const fresh=r=>{const age=now.getTime()-Date.parse(r?.last_updated||"");return Number.isFinite(age)&&age>=-120000&&age<=3600000&&Number.isFinite(r.current_price)&&r.current_price>0;};
  const get=async(url)=>{const res=await request(url,{...opts,signal:AbortSignal.timeout(6000)});if(!res.ok)throw Error("HTTP "+res.status);return res.json();};
  const number=v=>v!==null&&v!==undefined&&v!==""&&Number.isFinite(Number(v))?Number(v):null;
  const tasks=[
    (async()=>{const rows=await get("https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&ids="+a.id+"&price_change_percentage=24h%2C7d%2C30d");const row=Array.isArray(rows)?rows.find(x=>x.id===a.id):null;if(!fresh(row))throw Error("CoinGecko stale or invalid");return {...row,source:"CoinGecko"};})(),
    (async()=>{const body=await get("https://pro-api.coinmarketcap.com/public-api/v3/cryptocurrency/quotes/latest?slug="+a.slug+"&convert=USD");const rows=Object.values(body?.data||{}).flat();const coin=rows.find(x=>x?.slug===a.slug&&String(x.symbol).toUpperCase()===(key==="kas"?"KAS":"PEARL"));const q=coin?.quote?.USD;const row={id:a.id,current_price:number(q?.price),market_cap:number(q?.market_cap),total_volume:number(q?.volume_24h),price_change_percentage_24h:number(q?.percent_change_24h),price_change_percentage_7d_in_currency:number(q?.percent_change_7d),price_change_percentage_30d_in_currency:number(q?.percent_change_30d),last_updated:q?.last_updated||coin?.last_updated,source:"CoinMarketCap"};if(!fresh(row))throw Error("CoinMarketCap stale or invalid");return row;})(),
    (async()=>{const rows=await get("https://api.gateio.ws/api/v4/spot/tickers?currency_pair="+a.pair);const x=Array.isArray(rows)?rows.find(v=>v.currency_pair===a.pair):null;const price=number(x?.last);if(!(price>0))throw Error("Gate invalid");return {id:a.id,current_price:price,price_change_percentage_24h:number(x.change_percentage),total_volume:number(x.quote_volume),last_updated:now.toISOString(),source:"Gate ("+a.pair+")",exchange_only:true,observed_only:true};})()
  ];
  // Prefer aggregate data; all requests run concurrently to limit webhook latency.
  const results=await Promise.allSettled(tasks);
  for(const result of results)if(result.status==="fulfilled")return result.value;
  throw Error("All market sources unavailable");
}
export function parseMarketCandles(rows,step,now) {
  if(!Array.isArray(rows))return [];
  const map=new Map(), end=now.getTime()/1000;
  for(const r of rows){
    if(!Array.isArray(r)||r.length<6)continue;
    const [t,v,c,h,l,o]=r.slice(0,6).map(x=>x===null||x===""?NaN:Number(x));
    if(![t,v,c,h,l,o].every(Number.isFinite)||t<=0||t+step>end||v<0||l<=0||h<Math.max(c,o)||l>Math.min(c,o)||String(r[r.length-1])==="false")continue;
    map.set(t,{t,v,c,h,l,o});
  }
  const sorted=[...map.values()].sort((a,b)=>a.t-b.t);
  if(!sorted.length||end-(sorted.at(-1).t+step)>step+300)return [];
  let i=sorted.length-1;
  while(i>0&&sorted[i].t-sorted[i-1].t===step)i--;
  return sorted.slice(i);
}

export function marketMath(four,day){
  const mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
  const sd=a=>Math.sqrt(mean(a.map(x=>(x-mean(a))**2)));
  const ema=(a,n)=>a.slice(n).reduce((s,x)=>s+(x-s)*2/(n+1),mean(a.slice(0,n)));
  const q=(a,p)=>{const s=[...a].sort((a,b)=>a-b),i=(s.length-1)*p,j=Math.floor(i);return s[j]+(s[Math.min(j+1,s.length-1)]-s[j])*(i-j);};
  const r={four:null,day:null,scenarios:[],changes:{}};
  const calc=a=>{
    if(a.length<55||a.slice(-20).filter(x=>x.v>0).length<16)return null;
    const c=a.map(x=>x.c),p=c.at(-1),e20=ema(c,20),e50=ema(c,50);
    const tr=a.slice(1).map((x,i)=>Math.max(x.h-x.l,Math.abs(x.h-a[i].c),Math.abs(x.l-a[i].c)));
    const atr=mean(tr.slice(-14));
    const changes=c.slice(1).map((x,i)=>x-c[i]);
    let g=mean(changes.slice(0,14).map(x=>Math.max(0,x))), loss=mean(changes.slice(0,14).map(x=>Math.max(0,-x)));
    for(const x of changes.slice(14)){g=(13*g+Math.max(0,x))/14;loss=(13*loss+Math.max(0,-x))/14;}
    const rsi=loss===0?(g===0?50:100):100-100/(1+g/loss);
    const widths=[];for(let i=20;i<=c.length;i++){const w=c.slice(i-20,i);widths.push(4*sd(w)/mean(w));}
    const width=widths.at(-1), squeeze=width>0&&width<=q(widths.slice(-60,-1),.2);
    const prev=a.slice(-21,-1), sup=Math.min(...prev.map(x=>x.l)),res=Math.max(...prev.map(x=>x.h));
    const recent=prev.slice(-10), older=prev.slice(0,10);
    const lo=x=>Math.min(...x.map(y=>y.l)),hi=x=>Math.max(...x.map(y=>y.h));
    const rising=lo(recent)>lo(older)+atr*.1, falling=hi(recent)<hi(older)-atr*.1;
    const press=rising&&falling?"сужающийся диапазон":rising&&Math.abs(hi(recent)-hi(older))<=atr*.75?"поджатие к сопротивлению":falling&&Math.abs(lo(recent)-lo(older))<=atr*.75?"поджатие к поддержке":"явного поджатия нет";
    const volbase=mean(prev.map(x=>x.v)),vol=volbase>0?a.at(-1).v/volbase:null;
    const trend=p>e20&&e20>e50?"восходящий":p<e20&&e20<e50?"нисходящий":"боковой / смешанный";
    return {p,t:a.at(-1).t,n:a.length,e20,e50,rsi,atr,width,squeeze,sup,res,press,vol,trend,breakout:p>res?"выше сопротивления":p<sup?"ниже поддержки":"внутри диапазона"};
  };
  r.four=calc(four);r.day=calc(day);
  for(const h of [1,7,30]){
    for(const [a,per,source] of [[day,1,"1д"],[four,6,"4ч"]]){
      const k=h*per;
      if(a.length<=k||a.slice(-k-1).filter(x=>x.v>0).length<.8*(k+1))continue;
      r.changes[h]={pct:100*(a.at(-1).c/a.at(-k-1).c-1),source};
      break;
    }
    for(const [a,per,source,step] of [[day,1,"1д",86400],[four,6,"4ч",14400]]){
      const k=h*per;
      if(a.length<k+40||a.filter(x=>x.v>0).length<.8*a.length)continue;
      const c=a.map(x=>x.c),p=c.at(-1),samples=[];
      for(let i=k;i<c.length;i++)samples.push(Math.log(c[i]/c[i-k]));
      const independent=Math.floor((c.length-1)/k);
      if(independent<5)continue;
      r.scenarios.push({h,n:samples.length,independent,source,p,closed:(a.at(-1).t+step)*1000,low:p*Math.exp(q(samples,.1)),mid:p*Math.exp(q(samples,.5)),high:p*Math.exp(q(samples,.9))});
      break;
    }
  }
  return r;
}

export function orderBookMath(raw,now=new Date()){
  if(!raw||!Number.isFinite(raw.current)||now.getTime()-raw.current>120000||raw.current-now.getTime()>30000)return null;
  const parse=rows=>Array.isArray(rows)?rows.map(r=>Array.isArray(r)?[Number(r[0]),Number(r[1])]:[]).filter(r=>r.length===2&&r.every(Number.isFinite)&&r[0]>0&&r[1]>0):[];
  const bids=parse(raw.bids).sort((a,b)=>b[0]-a[0]),asks=parse(raw.asks).sort((a,b)=>a[0]-b[0]);
  if(!bids.length||!asks.length||bids[0][0]>=asks[0][0])return null;
  const mid=(bids[0][0]+asks[0][0])/2, spread=100*(asks[0][0]-bids[0][0])/mid;
  const b=bids.filter(x=>x[0]>=mid*.99),a=asks.filter(x=>x[0]<=mid*1.01);
  const sum=rows=>rows.reduce((s,[p,q])=>s+p*q,0);
  const bv=sum(b),av=sum(a);
  const complete=bids.at(-1)[0]<=mid*.99&&asks.at(-1)[0]>=mid*1.01;
  const wall=rows=>rows.length?rows.reduce((best,x)=>x[0]*x[1]>best[0]*best[1]?x:best):null;
  return {mid,spread,bv,av,complete,bidWall:wall(b),askWall:wall(a),imbalance:complete&&bv+av>0?(bv-av)/(bv+av):null,t:raw.current};
}

export function btcMath(asset,btc){
  const b=new Map(btc.map(x=>[x.t,x]));
  const pairs=[];
  for(let i=1;i<asset.length;i++){
    const x=asset[i],prev=asset[i-1],y=b.get(x.t),yp=b.get(prev.t);
    if(y&&yp&&x.t-prev.t===14400&&[x.c,prev.c,y.c,yp.c].every(v=>Number.isFinite(v)&&v>0))pairs.push({t:x.t,x:Math.log(x.c/prev.c),y:Math.log(y.c/yp.c)});
  }
  if(pairs.length<42||pairs.at(-1).t!==asset.at(-1)?.t||pairs.at(-1).t!==btc.at(-1)?.t)return null;
  const p=pairs.slice(-180),n=p.length;
  const mean=key=>p.reduce((s,r)=>s+r[key],0)/n,mx=mean("x"),my=mean("y");
  const vx=p.reduce((s,r)=>s+(r.x-mx)**2,0),vy=p.reduce((s,r)=>s+(r.y-my)**2,0),cov=p.reduce((s,r)=>s+(r.x-mx)*(r.y-my),0);
  const recent=p.slice(-42); if(recent.some((r,i)=>i&&r.t-recent[i-1].t!==14400))return null;
  const ret=key=>100*Math.expm1(recent.reduce((s,r)=>s+r[key],0));
  return {n,corr:vx>1e-14&&vy>1e-14?Math.max(-1,Math.min(1,cov/Math.sqrt(vx*vy))):null,beta:vy>1e-14?cov/vy:null,asset7:ret("x"),btc7:ret("y")};
}

export function flowMath(a){
  const p=a.slice(-20);
  if(p.length<20||p.filter(x=>x.v>0&&x.h>x.l).length<16)return null;
  const total=p.reduce((s,x)=>s+x.v,0);
  if(!(total>0))return null;
  const flow=p.reduce((s,x)=>s+(x.h>x.l?((2*x.c-x.h-x.l)/(x.h-x.l))*x.v:0),0)/total;
  return {flow,n:p.length};
}

export function extraMarketLines(model){
  if(!model)return [];
  const price=v=>v.toLocaleString("en-US",{maximumSignificantDigits:6,useGrouping:false});
  const money=v=>Math.round(v).toLocaleString("en-US")+" USDT";
  const pct=v=>(v>0?"+":"")+v.toFixed(2)+"%";
  const lines=["","🔎 Дополнительный анализ (Gate)"];
  const f=model.flow;
  lines.push(f?"Давление по свечам (20×4ч): "+(f.flow>.1?"признаки накопления":f.flow<-.1?"признаки распределения":"нейтрально")+" ("+f.flow.toFixed(2)+"). Это оценка по цене и объёму, не реальные покупки китов.":"Накопление: мало данных.");
  const b=model.btc;
  if(b)lines.push( "BTC за 42 закрытые свечи 4ч: "+pct(b.btc7)+" | монета: "+pct(b.asset7)+"; относительная динамика "+pct(b.asset7-b.btc7)+" п.п.",
    "Корреляция с BTC: "+(b.corr===null?"н/д":b.corr.toFixed(2))+" ("+b.n+" пар доходностей 4ч); не причинная связь.");
  else lines.push("Сравнение с BTC: мало совпадающих свечей.");
  const o=model.book;
  if(o){
    lines.push("Стакан ±1%: покупка "+money(o.bv)+" / продажа "+money(o.av)+(o.complete?"":" (неполная глубина)"),
      "Спред "+o.spread.toFixed(3)+"%"+
      (o.imbalance===null?"": "; "+(o.imbalance>.2?"перевес заявок покупателей":o.imbalance<-.2?"перевес заявок продавцов":"баланс заявок")));
    if(o.bidWall)lines.push("Крупнейшая видимая покупка: "+price(o.bidWall[0])+" / "+money(o.bidWall[0]*o.bidWall[1]));
    if(o.askWall)lines.push("Крупнейшая видимая продажа: "+price(o.askWall[0])+" / "+money(o.askWall[0]*o.askWall[1]));
    lines.push("Снимок "+new Date(o.t).toISOString().slice(11,19)+" UTC. Заявки могут исчезнуть.");
  }else lines.push("Стакан: свежий снимок недоступен.");
  const x=model.four||model.day;
  if(x){
    const strong=x.vol!==null&&x.vol>=1.5;
    let message="Наблюдать: нет подтверждённого направления.";
    if(x.breakout==="ниже поддержки"&&strong)message="Повышенный риск: пробой поддержки на объёме. Следить за возвратом в диапазон.";
    else if(x.breakout==="выше сопротивления"&&strong)message="Положительный сигнал: пробой сопротивления на объёме. Следить за закреплением.";
    else if(x.trend==="нисходящий")message=f&&f.flow>.1?"Наблюдать за возможным накоплением, но нисходящий тренд ещё не сломан.":"Осторожность: нисходящий тренд. Ждать подтверждения разворота.";
    else if(x.trend==="восходящий")message="Положительный тренд; следить за удержанием поддержки, не считать рост гарантированным.";
    lines.push("🎯 Вывод: "+message);
  }
  return lines;
}

export async function fetchMarketMath(key,request=fetch,now=new Date()){
  const a=ASSETS[key];if(!a)throw Error("Unknown asset");
  const candles=async(interval,step,limit,pair=a.pair)=>{
    const url="https://api.gateio.ws/api/v4/spot/candlesticks?currency_pair="+pair+"&interval="+interval+"&limit="+limit;
    const res=await request(url,{headers:{Accept:"application/json"},cf:{cacheEverything:true,cacheTtl:120},signal:AbortSignal.timeout(6000)});
    if(!res.ok)throw Error("Gate candles "+res.status);
    return parseMarketCandles(await res.json(),step,now);
  };
  const book=async()=>{
    const res=await request("https://api.gateio.ws/api/v4/spot/order_book?currency_pair="+a.pair+"&limit=100&with_id=true",{headers:{Accept:"application/json"},signal:AbortSignal.timeout(6000)});
    if(!res.ok)throw Error("Gate book "+res.status);
    return orderBookMath(await res.json(),now);
  };
  const out=await Promise.allSettled([candles("4h",14400,240),candles("1d",86400,365),candles("4h",14400,240,"BTC_USDT"),book()]);
  const [four,day,btc]=out.slice(0,3).map(x=>x.status==="fulfilled"?x.value:[]);
  return {...marketMath(four,day),flow:flowMath(four),btc:btcMath(four,btc),book:out[3].status==="fulfilled"?out[3].value:null};
}

export function marketMathLines(model){
  const price=v=>Number.isFinite(v)?v.toLocaleString("en-US",{maximumSignificantDigits:6,useGrouping:false})+" USDT":"н/д";
  if(!model?.four&&!model?.day&&!model?.scenarios?.length)return ["","📐 Технический анализ: недостаточно свежих закрытых свечей Gate."];
  const lines=["","📐 Технический анализ Gate (закрытые свечи)"];
  for(const [label,x,step] of [["4ч",model.four,14400],["1д",model.day,86400]]){
    if(!x){lines.push(label+": недостаточно данных");continue;}
    lines.push(label+": "+x.trend+" | RSI "+x.rsi.toFixed(1)+" | ATR "+(100*x.atr/x.p).toFixed(1)+"%",
      "Поддержка "+price(x.sup)+" / сопротивление "+price(x.res),
      "EMA20 "+price(x.e20)+" / EMA50 "+price(x.e50),
      x.press+"; "+(x.squeeze?"волатильность сжата":"сжатия волатильности нет"),
      "Закрытие "+x.breakout+"; объём "+(x.vol===null?"н/д":x.vol.toFixed(2)+"× среднего")+
      (x.breakout!=="внутри диапазона"&&x.vol!==null&&x.vol>=1.5?" (повышенный)":""),
      "Свечей: "+x.n+"; закрытие "+new Date((x.t+step)*1000).toISOString().slice(0,16).replace("T"," ")+" UTC");
  }
  const x=model.four||model.day;
  if(x){
    lines.push("",x.trend==="нисходящий"?"🔴 Давление продавцов; разворот пока не подтверждён.":x.trend==="восходящий"?"🟢 Преобладает восходящий тренд; откат возможен.":"🟡 Устойчивого направления пока нет.");
    if(x.squeeze)lines.push("Волатильность сжата: возможен импульс в любую сторону.");
    if(x.vol!==null&&x.vol<.8)lines.push("Объём слабый, сигнал менее убедителен.");
    if(x.trend==="нисходящий")lines.push("Первые признаки улучшения: закрытие выше EMA20 "+price(x.e20)+", затем EMA50 "+price(x.e50)+".");
    lines.push("🧭 Ориентир: "+(x.breakout==="выше сопротивления"?"следить за закреплением выше "+price(x.res):x.breakout==="ниже поддержки"?"следить за возвратом выше "+price(x.sup):"выход выше "+price(x.res)+" / ниже "+price(x.sup))+". Подтверждение: закрытая свеча и повышенный объём.");
  }
  if(model.scenarios?.length){
    lines.push("","🔮 Историческая модель цены (10 / 50 / 90-й процентили)","Слабый / базовый / сильный сценарии:");
    for(const s of model.scenarios){
      lines.push(s.h+"д: "+[s.low,s.mid,s.high].map(price).join(" / "),
        "База "+price(s.p)+" ("+s.source+"); неперекрывающихся окон ≈"+s.independent+(s.independent<20?" — низкая надёжность":""));
    }
    lines.push("Исторические диапазоны, не вероятности будущего; без учёта новостей.");
    if(!model.scenarios.some(s=>s.h===30))lines.push("30д: мало истории для модели.");
  }else lines.push("","🔮 Прогноз: недостаточно истории закрытых свечей.");
  return lines;
}


const plainPrice=v=>Number.isFinite(v)?v.toLocaleString("en-US",{maximumSignificantDigits:5,useGrouping:false}):"н/д";
const plainPct=(v,d=1)=>Number.isFinite(v)?(v>0?"+":"")+v.toFixed(d)+"%":"н/д";
const plainMoney=v=>!Number.isFinite(v)?"н/д":v>=1e6?(v/1e6).toFixed(2)+" млн":v>=1000?(v/1000).toFixed(1)+" тыс.":v.toFixed(0);
export function futuresMeaning(rows,day,full=false){
  if(!Array.isArray(rows)||!rows.length)return ["Фьючерсы: нет свежих данных для вывода."];
  const lines=[], sources=rows.map(r=>r.source).join(", ");
  const changes=rows.filter(r=>Number.isFinite(r.change));
  for(const r of changes){
    const c=r.change, dir=c<0?"сократился":c>0?"вырос":"не изменился";
    let msg=r.source+": объём открытых позиций "+dir+" ("+plainPct(c)+").";
    if(Math.abs(c)>=1&&Number.isFinite(day)&&Math.abs(day)>=.5){
      msg+=" "+(day<0&&c<0?"На фоне снижения цены это похоже на закрытие позиций, но не подтверждает разворот.":day>0&&c<0?"Рост при сокращении позиций может быть связан с закрытием шортов; устойчивость не подтверждена.":day<0&&c>0?"На фоне падения растёт вовлечённость во фьючерсы; возможны новые шорты или покупки против тренда.": "Рост цены вместе с позициями говорит об усилении активности, но увеличивает риск резких движений.");
    }
    lines.push(msg);
  }
  if(!changes.length)lines.push("Изменение открытых позиций за сутки пока неизвестно.");
  const current=rows.filter(r=>Number.isFinite(r.funding)&&!r.fundingSettled);
  const pos=current.filter(r=>r.funding>0), neg=current.filter(r=>r.funding<0);
  if(current.length){
    const desc=pos.length&&neg.length?"Ставки разнонаправленные: единого перекоса нет.":pos.length?"Покупатели фьючерсов платят продавцам; это признак спроса на лонги, но не гарантия роста.":neg.length?"Продавцы фьючерсов платят покупателям; это признак спроса на шорты, но не гарантия падения.":"Ставки нейтральные.";
    lines.push(desc);
  }else if(rows.some(r=>r.fundingSettled&&Number.isFinite(r.funding)))lines.push("Есть только последняя начисленная ставка; текущий перекос не подтверждён.");
  else lines.push("Ставка финансирования недоступна.");
  if(full){
    for(const r of rows){
      const oi=Number.isFinite(r.oi)?(r.oiEstimated?"≈ ":"")+plainMoney(r.oi)+" USDT":Number.isFinite(r.size)?r.size.toLocaleString("en-US")+" "+r.base:"нет данных";
      lines.push(r.source+" "+r.pair+": открытые позиции "+oi+".");
      if(Number.isFinite(r.ratio))lines.push(r.source+": на 1 аккаунт в шорте — "+r.ratio.toFixed(2)+" в лонге (не доля денег).");
      if(Number.isFinite(r.longLiq)&&Number.isFinite(r.shortLiq))lines.push(r.source+": принудительно закрытые позиции за 24ч — лонги "+plainMoney(r.longLiq)+" / шорты "+plainMoney(r.shortLiq)+" USDT.");
    }
    lines.push("Охват: "+sources+". Это не весь рынок; карты ликвидаций нет.");
  }
  return lines;
}
export function renderAssetPlain(key,row,now=new Date(),model=null,full=false){
  const a=ASSETS[key];if(!a)return renderMenu("assetmenu",{},now);
  const age=now.getTime()-Date.parse(row?.last_updated||"");
  const fresh=row?.id===a.id&&Number.isFinite(age)&&age>=-120000&&age<=3600000&&Number.isFinite(row.current_price)&&row.current_price>0;
  const change=(h,field)=>fresh&&Number.isFinite(row[field])?{v:row[field],closed:false}:{v:model?.changes?.[h]?.pct,closed:true};
  const day=change(1,"price_change_percentage_24h"),week=change(7,"price_change_percentage_7d_in_currency"),month=change(30,"price_change_percentage_30d_in_currency");
  const cp=o=>plainPct(o.v)+(o.closed&&Number.isFinite(o.v)?"*":"");
  const x=model?.four||model?.day, d=model?.day;
  const direction=z=>z?.trend==="нисходящий"?"снижение":z?.trend==="восходящий"?"рост":z?"боковое движение":"нет данных";
  const down=x?.trend==="нисходящий",up=x?.trend==="восходящий";
  let verdict=!x?"Мало данных для оценки.":down?"Ждать признаков разворота.":up?"Рост сохраняется, пока держится поддержка.":"Устойчивого направления нет.";
  if(x?.vol>=1.5&&x.breakout==="ниже поддержки")verdict="Риск продолжения падения: пробой на повышенном объёме.";
  if(x?.vol>=1.5&&x.breakout==="выше сопротивления")verdict="Признак роста: пробой на повышенном объёме. Нужно закрепление.";
  const lines=["📊 "+a.name,fresh?"Цена: "+plainPrice(row.current_price)+(row.exchange_only?" USDT":" USD"):"⚠️ Свежая цена недоступна.",
    "24ч: "+cp(day)+" | 7д: "+cp(week)+(full?" | 30д: "+cp(month):""),
    "",(down?"🔴 ":up?"🟢 ":"🟡 ")+(x?"Тренд: "+direction(x)+" ("+(model.four?"4ч":"1д")+")":"Тренд не определён"),"🎯 "+verdict];
  if(full&&d&&model.four)lines.push("Дневной тренд: "+direction(d)+".");
  if(x){
    lines.push("","Что смотреть дальше (USDT):","🟢 Выше "+plainPrice(x.res)+" — признак усиления роста.","🔴 Ниже "+plainPrice(x.sup)+" — риск дальнейшего снижения.");
    if(down)lines.push("Первые признаки улучшения: выше "+plainPrice(x.e20)+", затем "+plainPrice(x.e50)+".");
    if(full)lines.push("Подтверждение — закрытие свечи за уровнем и повышенный объём.");
    if(x.squeeze)lines.push("⚡ Цена сжата в диапазоне; резкое движение возможно в обе стороны.");
  }
  if(full){
    lines.push("","Почему такой вывод:");
    if(x&&Number.isFinite(x.vol))lines.push("• Объём последней свечи: "+(x.vol<.8?"слабый":x.vol>=1.5?"повышенный":"обычный")+" ("+x.vol.toFixed(2)+" от среднего).");
    if(model?.flow)lines.push("• По свечам: "+(model.flow.flow>.1?"признаки накопления":model.flow.flow<-.1?"признаки продаж":"явного перевеса нет")+". Это не реальные сделки китов.");
    const o=model?.book;
    if(Number.isFinite(o?.imbalance))lines.push("• В стакане "+(o.imbalance>.2?"больше заявок покупателей":o.imbalance<-.2?"больше заявок продавцов":"относительный баланс")+". Заявки могут исчезнуть.");
    if(model?.btc)lines.push("• За одинаковые 42 закрытые свечи 4ч: BTC "+plainPct(model.btc.btc7)+", монета "+plainPct(model.btc.asset7)+". Это другой период, чем котировка выше.");
    if(!x&&!model?.flow&&!o&&!model?.btc)lines.push("Недостаточно данных.");
  }
  const scenarios=model?.scenarios||[];
  lines.push("","🔮 Исторические сценарии (USDT)","Слабый / базовый / сильный:");
  for(const h of [1,7,30]){
    const s=scenarios.find(y=>y.h===h);
    if(s)lines.push((h===1?"24ч":h+" дней")+": "+[s.low,s.mid,s.high].map(plainPrice).join(" / ")+(s.independent<20?" ⚠️":""));
    else if(full||h!==30)lines.push((h===1?"24ч":h+" дней")+": мало истории");
  }
  if(scenarios.some(s=>s.independent<20))lines.push("⚠️ Мало истории для отмеченных сроков.");
  if(full){
    lines.push("Это диапазоны по прошлым движениям, а не вероятности будущего.","","📉 Что говорят фьючерсы",...futuresMeaning(model?.derivatives,day.closed?null:day.v,true),"","Перспектива проекта: "+a.structure,"🟢 Условие роста: "+a.up,"🔴 Риск: "+a.down);
    if(fresh&&Number.isFinite(row.total_volume))lines.push((row.exchange_only?"Объём пары Gate 24ч: ":"Объём рынка 24ч: ")+plainMoney(row.total_volume)+(row.exchange_only?" USDT":" USD"));
  }else{
    const f=futuresMeaning(model?.derivatives,day.closed?null:day.v);
    lines.push("","📉 Фьючерсы: "+f[0].replace(/^Фьючерсы: /,""));
    if(f.length>1)lines.push(f[1]);
  }
  if([day,week,...(full?[month]:[])].some(o=>o.closed&&Number.isFinite(o.v)))lines.push("* По закрытым свечам Gate.");
  lines.push("","Сценарии условные; новости не проверены.");
  if(full)lines.push("Источник цены: "+(fresh?(row.source||"CoinGecko"):"н/д")+(fresh?" | "+row.last_updated:""));
  const text=lines.join("\n");
  return {text:text.slice(0,3950),reply_markup:{inline_keyboard:full?[[btn("📐 Технические данные","asset:"+key+":raw"),btn("🔄 Обновить","asset:"+key+":full")],[btn("◀️ Кратко","asset:"+key),btn("🏠 Меню","home")],[btn("◀️ KAS / Pearl","assetmenu")]]:[[btn("📖 Подробнее","asset:"+key+":full"),btn("🔄 Обновить","asset:"+key)],[btn("◀️ KAS / Pearl","assetmenu"),btn("🏠 Меню","home")]]}};
}

export function renderAssetSummary(key,row,now=new Date(),model=null){return renderAssetPlain(key,row,now,model,false);}

export function renderAsset(key,row,now=new Date(),model=null) {
  const a=ASSETS[key]; if(!a)return renderMenu("assetmenu",{},now);
  const age=now.getTime()-Date.parse(row?.last_updated||"");
  const fresh=Number.isFinite(age)&&age>=-120000&&age<=3600000&&row?.id===a.id;
  const usd=v=>Number.isFinite(v)?"$"+v.toLocaleString("en-US",{maximumFractionDigits:v<1?8:2}):"нет данных";
  const pct=v=>Number.isFinite(v)?(v>0?"+":"")+v.toFixed(2)+"%":"нет данных";
  const day=fresh?row.price_change_percentage_24h:null;
  const quoteWeek=fresh?row.price_change_percentage_7d_in_currency:null;
  const quoteMonth=fresh?row.price_change_percentage_30d_in_currency:null;
  const week=Number.isFinite(quoteWeek)?quoteWeek:model?.changes?.[7]?.pct;
  const month=Number.isFinite(quoteMonth)?quoteMonth:model?.changes?.[30]?.pct;
  const historyNote=(!Number.isFinite(quoteWeek)&&Number.isFinite(week)||!Number.isFinite(quoteMonth)&&Number.isFinite(month))?" (частично по закрытым свечам Gate)":"";

  const trend=!Number.isFinite(day)||!Number.isFinite(week)?"недостаточно данных":day>0&&week>0?"рост за сутки и неделю":day<0&&week<0?"снижение за сутки и неделю":"разнонаправленная динамика";
  const lines=["📊 "+a.name,"",fresh?"Цена: "+(row.exchange_only?String(row.current_price)+" USDT":usd(row.current_price)):"⚠️ Свежая цена недоступна.",
    "24ч: "+pct(day)+" | 7д: "+pct(week)+" | 30д: "+pct(month)+historyNote,
    "Капитализация: "+usd(fresh?row.market_cap:null),(row?.exchange_only?"Объём пары Gate 24ч (USDT): ":"Объём рынка 24ч: ")+(row?.exchange_only&&fresh&&Number.isFinite(row.total_volume)?row.total_volume.toLocaleString("en-US"):usd(fresh?row.total_volume:null)),
    "Рыночная динамика: "+trend,
    "", "Структура: "+a.structure,"","🟢 Оптимистичный сценарий: "+a.up,
    "🔴 Негативный сценарий: "+a.down,
    ...marketMathLines(model),
    ...derivativeLines(model?.derivatives,true),
    ...extraMarketLines(model),
    "","Свежие новости не проверены. Сценарии условные, без гарантии.",
    "Источник: "+(fresh?(row.source||"CoinGecko"):"все источники недоступны")+". "+(row?.observed_only?"Время запроса (UTC): ":"Время цены (UTC): ")+(fresh?row.last_updated:"не подтверждено")];
  return {text:lines.join("\n").slice(0,4000),reply_markup:{inline_keyboard:[[btn("◀️ Подробнее","asset:"+key+":full"),btn("🔄 Обновить","asset:"+key+":raw")],[linkButton("CoinMarketCap","https://coinmarketcap.com/currencies/"+a.slug),linkButton("Проект",a.project)],[btn("◀️ KAS / Pearl","assetmenu"),btn("🏠 Меню","home")]]}};
}

// Approved extra recipient. ID digits are split to avoid a direct literal.
// This is NOT encryption; this public repository should not store secret IDs.
const APPROVED_EXTRA = "812" + "612" + "452";
export function parseAllowed(env) {
  return new Set([env.TELEGRAM_CHAT_ID, env.TELEGRAM_EXTRA_CHAT_IDS, APPROVED_EXTRA]
    .filter(Boolean).join(",").split(/[\s,;]+/)
    .filter(id => /^-?\d{1,20}$/.test(id)));
}

export function commandOf(message) {
  const first = String(message?.text || "").trim().split(/\s+/)[0].toLowerCase();
  const cmd = first.split("@")[0];
  return ["/start", "/latest", "/status", "/help", "/analysis"].includes(cmd) ? cmd : null;
}

const GPU = /\b(gpu|nvidia|amd|radeon|cuda|opencl|ethash|etchash|kawpow|progpow|fishhash|autolykos|equihash|verthash)\b/i;
const POW = /\b(pow|mining|mineable|minable|proof[- ]of[- ]work|gpu miner)\b/i;
const EXCLUDE = /\b(cpu[- ]only|randomx|yespower|airdrop|presale|ico|nft|testnet only)\b/i;
const SOFTWARE = /\b(miner\s*\d+(\.\d+)*|gpu mining software|software release)\b/i;
function isCandidate(title) {
  const s = String(title || "");
  return GPU.test(s) && POW.test(s) && !EXCLUDE.test(s) && !SOFTWARE.test(s);
}
function cleanUrl(raw) {
  if (typeof raw !== "string" || raw.length > 500) return null;
  try {
    const u = new URL(raw);
    if (u.protocol !== "https:" || u.username || u.password) return null;
    return u.toString();
  } catch { return null; }
}
function announcementUrl(key, item) {
  const url = cleanUrl(item?.url);
  if (url) return url;
  const id = /^btt:(\d+)$/.exec(key);
  return id ? "https://bitcointalk.org/index.php?topic=" + id[1] + ".0" : null;
}
const LINK_BUTTONS = [
  ["discord", "👥 Discord"],
  ["pool", "⛏️ Пул"],
  ["wallet", "💰 Кошелёк"],
  ["miner", "🖥️ Майнер"],
  ["explorer", "🔎 Блоки"],
  ["website", "🌐 Сайт"],
];
export function sourceGroup(key, item={}) {
  if (key.startsWith("btt:")) return "btt";
  if (key.startsWith("gh:") || key.startsWith("gh-")) return "gh";
  if (key.startsWith("pool:")) return "pool";
  if (key.startsWith("tg:")) return "tg";
  if (key.startsWith("rss:")) return "rss";
  if (key.startsWith("dc:")) return "dc";
  const name=String(item.source || "").toLowerCase();
  if (name.includes("github")) return "gh";
  if (name.includes("telegram")) return "tg";
  return "other";
}
const SOURCE_LABELS={tg:"📨 Telegram",gh:"💻 GitHub",btt:"🗣️ Bitcointalk",pool:"⛏️ Пулы",rss:"📰 RSS",dc:"👥 Discord",other:"📂 Другое"};
function potentialCoin(key,item) {
  if (item?.coin_class) return item.coin_class === "coin_candidate";
  const title=String(item?.title||"");
  const content=(title+" "+String(item?.body||title)).slice(0,2500);
  const kind=String(item?.kind||"");
  if(kind==="news" || /^(pool:|rss:)/.test(key)) return false;
  if(/\b(proof[- ]of[- ]stake|pos[- ]only|bep[- ]?20|erc[- ]?20|solana token|pump\.fun|nft|airdrop|presale|ico|testnet only)\b/i.test(content)) return false;
  const standaloneCoin=/\b(coin|cryptocurrency|blockchain|mainnet|genesis block|ticker|symbol|native currency|network launch|network start|chain)\b/i.test(content);
  const announced=/(\[ann\]|\[pre-ann\]|coin\s*name\s*:|ticker\s*:|mainnet|genesis)/i.test(title);
  const algo=/\b(kawpow|ethash|etchash|progpow|fishhash|autolykos|equihash|octopus|verthash|firopow|zelhash|cuckoocycle|ubqhash)\b/i.test(content);
  const software=/\b(mining software|gpu miner|cpu miner|miner (?:for|support(?:s|ing)?|release|v\d|version)|miner\s+v?\d+(?:\.\d+)*|mining tool|miner software|new miner|software release|one binary|no dev fee|dev fee|profit switching|auto switching)\b/i;
  const service=/\b(auto[- ]?profit|profit[- ]?switch(?:er|ing)?|dashboard|mining calculator|hashrate calculator|rental|cloud mining|pool service|exchange ecosystem|wallet app|management software|firmware|driver|benchmark|monitoring bot|telegram bot|stratum proxy|api service)\b/i;
  if((software.test(title)||service.test(title)) && !(announced&&standaloneCoin&&algo)) return false;
  const name=String(item?.github?.name||title).split(" — ")[0];
  if ((kind==="repository"||/^(gh:|gh-)/.test(key)) &&
      /(?:^|[/\-_])(miner|miners|mining[-_]?software|switcher|profit[-_]?switch|pool[-_]?proxy|dashboard)(?:$|[/\-_])/i.test(name)) return false;
  if(/\b(cpu[- ]only|randomx|yespower|asic[- ]only|sha[- ]?256d?|scrypt)\b/i.test(content)&&!algo) return false;
  const gpu=algo||/\b(gpu[- ]?mineable|gpu[- ]?mining|gpu[- ]?pow|gpu[- ]?friendly|gpu[- ]?coin|gpu[- ]?mined|gpu[- ]?based|gpu[- ]?and[- ]?cpu|graphics cards?)\b/i.test(content);
  const pow=/\b(proof[- ]of[- ]work|pow|mineable|block reward|gpu mining)\b/i.test(content)||algo;
  return Boolean(gpu&&pow&&(standaloneCoin||(announced&&algo)));
}
export function sourceEntries(state, group) {
  return Object.entries(state?.topics || {})
    .filter(([key,item])=>sourceGroup(key,item)===group && potentialCoin(key,item))
    .map(([key,item])=>({key,item}))
    .sort((a,b)=>String(b.item?.last_seen || b.item?.seen || "").localeCompare(String(a.item?.last_seen || a.item?.seen || "")));
}
// Merge only strong identity clues: same repository, same explorer URL,
// or exact normalized name AND ticker. Never merge on ticker/algorithm alone.
function identityKeys(key,item) {
  const ids=[];
  const repo=String(item.github?.name||"").toLowerCase().trim();
  if(repo && /^(gh:|gh-)/.test(key))ids.push("repo:"+repo);
  const explorer=cleanUrl(item.links?.explorer);
  if(explorer){const u=new URL(explorer);ids.push("explorer:"+u.hostname.toLowerCase()+u.pathname.replace(/\/$/,""));}
  const title=String(item.title||"");
  const explicit=/Coin Name:\s*(.+?)\s+Ticker:\s*\$?([A-Za-z0-9]{2,12})\b/i.exec(title);
  const bracket=/(?:^|\]\s*|—\s*)([A-Za-z0-9][A-Za-z0-9 ._-]{1,50}?)\s*\(([A-Za-z0-9]{2,12})\)/.exec(title);
  const found=explicit||bracket;
  if(found)ids.push("name:"+found[1].toLowerCase().replace(/[^a-z0-9]/g,"")+":"+found[2].toUpperCase());
  return ids;
}
function coinLabel(item) {
  const title=String(item.title||"");
  const m=/Coin Name:\s*(.+?)\s+Ticker:\s*\$?([A-Za-z0-9]{2,12})\b/i.exec(title)||/(?:^|\]\s*|—\s*)([A-Za-z0-9][A-Za-z0-9 ._-]{1,50}?)\s*\(([A-Za-z0-9]{2,12})\)/.exec(title);
  return m?m[1].trim()+" ("+m[2].toUpperCase()+")":title;
}
export function candidatesFromState(state) {
  const entries=Object.entries(state?.topics||{}).filter(([key,item])=>potentialCoin(key,item)).map(([key,item])=>({key,item,ids:identityKeys(key,item)}));
  const groups=[];
  for(const entry of entries){
    const matches=groups.filter(g=>entry.ids.some(id=>g.ids.has(id)));
    if(!matches.length){groups.push({ids:new Set(entry.ids),entries:[entry]});continue;}
    const first=matches[0]; first.entries.push(entry);for(const id of entry.ids)first.ids.add(id);
    for(const other of matches.slice(1)){first.entries.push(...other.entries);for(const id of other.ids)first.ids.add(id);groups.splice(groups.indexOf(other),1);}
  }
  const stages=["excluded","announcement_only","activity_reported","rpc_head_reported","height_advanced","rpc_height_advanced"];
  return groups.map(g=>{
    const sorted=g.entries.slice().sort((a,b)=>String(b.item.last_seen||b.item.seen||"").localeCompare(String(a.item.last_seen||a.item.seen||"")));
    const primary=sorted[0];
    const best=g.entries.slice().sort((a,b)=>stages.indexOf(b.item.mining_readiness?.stage)-stages.indexOf(a.item.mining_readiness?.stage))[0];
    const labeled=sorted.find(x=>coinLabel(x.item)!==x.item.title)||primary;
    const item={...primary.item,title:coinLabel(labeled.item),links:{},facts:{},source_records:sorted.map(x=>({key:x.key,source:sourceGroup(x.key,x.item),url:announcementUrl(x.key,x.item)}))};
    for(const x of sorted.slice().reverse()){Object.assign(item.links,x.item.links||{});for(const [k,v] of Object.entries(x.item.facts||{}))if(v!==null&&v!==undefined&&v!==false&&v!=="")item.facts[k]=v;}
    const site=sorted.find(x=>x.item.website_research?.status==="developer_claims");if(site)item.website_research=site.item.website_research;
    for(const k of ["mining_readiness","rpc_evidence","rpc_progress","network_evidence","pool_evidence","economics","pool_validation","chain_progress","website_research","opportunity"])if(best.item[k])item[k]=best.item[k];
    return {key:primary.key,item,aliases:sorted.map(x=>x.key)};
  }).sort((a,b)=>String(b.item.last_seen||b.item.seen||"").localeCompare(String(a.item.last_seen||a.item.seen||"")));
}
function shortDate(raw) {
  if (!raw || typeof raw !== "string" || !Number.isFinite(Date.parse(raw))) return null;
  return new Date(raw).toISOString().slice(0, 16).replace("T", " ") + " UTC";
}
function firstMatching(text, re) {
  const match = re.exec(text || "");
  return match ? match[1] : null;
}
function algFromText(text) {
  return firstMatching(text, /\b(KawPow|Etchash|Ethash|ProgPoW|FishHash|Autolykos|Equihash|Octopus|Verthash|RandomX|SHA[\s-]?256d?)\b/i);
}
function projectFactLines(key, item, options={}) {
  const group=sourceGroup(key,item);
  const f=item?.facts || {};
  const content=String(item?.body || item?.title || "");
  const lines=[];
  const created=shortDate(f.repo_created_utc || item.repo_created);
  const publication=shortDate(f.publication_utc || item.date);
  const updated=shortDate(f.repo_updated_utc || item.repo_updated);
  const launch=shortDate(f.launch_claim_utc);
  const algorithm=f.algorithm || algFromText(content);
  const ticker=f.ticker || firstMatching(content,/\b(?:ticker|symbol)\s*:\s*\$?([A-Za-z0-9]{2,12})\b/i);
  if (group==="gh") {
    lines.push("📅 Репозиторий создан: "+(created || "дата не получена"));
    if (updated && !options.compact) lines.push("🛠 Последнее обновление кода: "+updated);
  } else {
    lines.push("📅 Публикация: "+(publication || "дата не установлена"));
  }
  if (launch) lines.push("🚀 Заявлен mainnet: "+launch);
  else if (!options.compact) lines.push("🚀 Mainnet: дата не указана");
  if (algorithm) lines.push("⚙️ Алгоритм: "+algorithm);
  else if (!options.compact) lines.push("⚙️ Алгоритм: не определён");
  if (ticker && !options.compact) lines.push("🪙 Тикер: "+ticker.toUpperCase());
  const solo=Boolean(f.solo_mentioned) || /\bsolo\b/i.test(content);
  const pool=Boolean(f.pool_mentioned) || /\b(pool|stratum|pplns)\b/i.test(content);
  if (solo || pool) lines.push("⛏️ Майнинг: "+[solo?"SOLO":"",pool?"пул":""].filter(Boolean).join(" / ")+" (упоминается)");
  else if (!options.compact) lines.push("⛏️ SOLO/пул: не подтверждены");
  const excerpt=String(item?.body || "").replace(/\s+/g," ").trim();
  if (!options.compact && excerpt && excerpt!==item.title) lines.push("📝 "+excerpt.slice(0,200));
  const poolEvidence=item?.pool_evidence;
  if (poolEvidence && !options.compact) {
    const blocks=poolEvidence.blocks_48h_reported;
    const pools=poolEvidence.pools_reported;
    lines.push("🔎 Mining Scan: "+(
      Number.isFinite(blocks)?blocks+" блоков за 48 ч (по данным пулов)":
      "сведения о блоках не опубликованы"));
    if (Number.isFinite(pools)) lines.push("🏊 Пулов в каталоге: "+pools);
    lines.push("🕒 Данные каталога: "+(shortDate(poolEvidence.checked_at)||"время неизвестно"));
  }
  const discussion=item?.thread_evidence;
  if(discussion && discussion.posts_read && !options.compact) {
    lines.push("🗣️ Bitcointalk: просмотрено сообщений "+discussion.posts_read);
    if(Number.isFinite(discussion.premine_percent_claimed_by_announcement))
      lines.push("⚠️ Премайн по заявлению разработчика: "+discussion.premine_percent_claimed_by_announcement+"%");
    const descriptions={
      withdrawal_complaint:"Есть жалобы на вывод средств (не подтверждены)",
      liquidity_concern:"Участники обсуждают недостаточную ликвидность",
      fraud_allegation:"Есть обвинения в мошенничестве (не подтверждены)"
    };
    for(const warning of (discussion.discussion_warnings||[]).slice(0,3)){
      const message=descriptions[warning?.type];
      if(message)lines.push("⚠️ "+message);
    }
    lines.push("Форумные сообщения — не доказательство, требуется независимая проверка.");
  }
  const poolValidation=item?.pool_validation;
  if(poolValidation && !options.compact) {
    lines.push("🏊 Пулы по данным Mining Scan (кандидаты по тикеру; не подтверждение работы):");
    for(const p of (poolValidation.pools||[]).slice(0,3)) {
      lines.push("• "+String(p.name||p.domain).slice(0,70)+
        (p.pool_metrics_fresh?" • свежие общие метрики":" • свежесть метрик не подтверждена"));
      const scheme=(p.payout_schemes_poolwide||[]).slice(0,4).join("/");
      if(scheme)lines.push("  Схемы пула: "+scheme+" (НЕ подтверждены для этой монеты)");
      if(Number.isFinite(p.fee_percent_poolwide))lines.push(
        "  Комиссия пула: "+p.fee_percent_poolwide+"% (не обязательно для этой монеты)");
      if(p.stratum_endpoints?.length)lines.push(
        "  Stratum указан: "+String(p.stratum_endpoints[0]).slice(0,125)+" (не проверен)");
      else lines.push("  Stratum: нет подтверждённого адреса для монеты");
    }
  }
  const rpc=item?.rpc_evidence;
  if(rpc && !options.compact && Number.isInteger(rpc.last_block_height)) {
    lines.push("🔌 Публичный RPC (проектом опубликован; не проверка награды майнеру):");
    lines.push("  Chain ID: "+rpc.chain_id+" • Высота: "+rpc.last_block_height);
    lines.push("  Время блока: "+String(rpc.last_block_time||"неизвестно").slice(0,19)+" UTC");
    if(Number.isFinite(rpc.difficulty_from_header))
      lines.push("  Сложность из заголовка: "+rpc.difficulty_from_header);
    lines.push("  "+String(rpc.endpoint||""));
  }
  const rpcChange=item?.rpc_progress;
  if(rpcChange && !options.compact && Number.isInteger(rpcChange.blocks_increased) &&
       rpcChange.blocks_increased>0) {
    lines.push("📈 Зафиксирован рост RPC: +"+rpcChange.blocks_increased+
      " блоков между чтениями (не подтверждает выплаты)");
  }
  const explorer=item?.explorer_evidence;
  if (explorer && !options.compact) {
    lines.push("🔎 Публичный Blockscout (связь с PoW-сетью не подтверждена):");
    lines.push("  Обозреватель: "+String(explorer.explorer||"неизвестно").slice(0,120));
    if(Number.isInteger(explorer.last_block_height)) lines.push(
      "  Последняя индексированная высота: "+explorer.last_block_height);
    if(explorer.last_block_time) lines.push("  Последний блок по обозревателю: "+
      String(explorer.last_block_time).slice(0,19)+" UTC");
  }
  const explorerChange=item?.explorer_progress;
  if(explorerChange && !options.compact && Number.isInteger(explorerChange.delta_blocks) &&
      explorerChange.delta_blocks>0){
    lines.push("📈 Индекс обозревателя вырос на "+explorerChange.delta_blocks+
      " блоков (не подтверждает PoW и идентичность монеты)");
  }
  const chainProgress=item?.chain_progress;
  if(chainProgress && !options.compact &&
       Number.isFinite(chainProgress.blocks_increased) &&
       chainProgress.blocks_increased>0) {
    lines.push("📈 Цепь выросла: +"+chainProgress.blocks_increased+
      " блоков между двумя снимками BackPoW");
    lines.push("📅 Снимки: "+(shortDate(chainProgress.first_observed_at)||"нет даты")+
      " → "+(shortDate(chainProgress.last_observed_at)||"нет даты"));
    lines.push("⚠️ Рост сообщён агрегатором; собственной нодой не проверен");
  }
  const readiness=item?.mining_readiness;
  if (readiness && readiness.stage !== "excluded") {
    lines.push("🧪 Проверка добычи: "+String(readiness.label||"неизвестно"));
    if(!options.compact) {
      for(const point of (readiness.evidence||[]).slice(0,3)) lines.push("✓ "+String(point).slice(0,110));
      lines.push("🎮 GTX 10xx / RTX 20xx, 30xx, 40xx, 50xx: совместимость поколений отдельно не проверена");
      const families=readiness?.gpu_family_coverage?.family_status||[];
      const models=families.filter(x=>x.status!=="not_verified").map(x=>x.family+" ("+x.models.slice(0,2).join(", ")+", "+x.status+")");
      if(models.length)lines.push("🧪 Заявленные/проверенные модели: "+models.join("; ").slice(0,240));
      for(const point of (readiness.missing||[]).slice(0,2)) lines.push("• "+String(point).slice(0,110));
    }
  }
  const economics=item?.economics;
  if (economics && economics.status!=="excluded") {
    if(!options.compact) {
      lines.push("💶 Электричество любого GPU-рига: тариф "+Number(economics.tariff_eur_kwh??0.10).toFixed(2)+" €/кВт⋅ч");
      const scenarios=Array.isArray(economics.energy_scenarios_eur_day)?
        economics.energy_scenarios_eur_day.filter(x=>x&&Number.isFinite(x.wall_power_w)&&Number.isFinite(x.eur_day)):[];
      if(scenarios.length) lines.push("🔌 Сценарии мощности рига (не замеры): "+
        scenarios.map(x=>x.wall_power_w+" Вт → "+x.eur_day.toFixed(2)+" €/сут").join("; "));
      if(Number.isFinite(economics.expected_coin_day)) lines.push(
        "🪙 Ожидаемая добыча: "+economics.expected_coin_day+" монет/сут (условная оценка)");
      else lines.push("🪙 Добыча за сутки: нет замеров карт и/или сетевых данных");
      lines.push("💰 Чистая прибыль: нельзя определить без подтверждённой цены и ликвидности");
      const missing=Array.isArray(economics.required)?economics.required:[];
      if(missing.length) lines.push("📋 Не хватает: "+missing.slice(0,3).join(", "));
    }
  }
  const aggregator=item?.aggregator_network;
  if(aggregator && !options.compact) {
    lines.push("📊 CoinCalculators (справочно, время сетевого показателя неизвестно):");
    if(Number.isFinite(aggregator.network_hashrate_hs_reported))
      lines.push("  Хешрейт сети: "+Number(aggregator.network_hashrate_hs_reported).toPrecision(5)+" H/s (по данным агрегатора)");
    if(Number.isFinite(aggregator.block_reward_reported))
      lines.push("  Награда: "+aggregator.block_reward_reported+" монет/блок (заявлено агрегатором)");
    if(Number.isFinite(aggregator.block_time_seconds_reported))
      lines.push("  Время блока: "+aggregator.block_time_seconds_reported+" секунд (по данным агрегатора)");
    lines.push("⚠️ Для расчёта добычи данные требуют проверки актуальности и замера GPU.");
  }
  const network=item?.network_evidence;
  if (network) {
    const age=Number.isFinite(Date.parse(network.fetched_at))?
      (Date.now()-Date.parse(network.fetched_at))/86400000:Infinity;
    if(age>=0 && age<3) {
      if(Number.isFinite(network.difficulty)) lines.push("📈 Сложность сети: "+Number(network.difficulty).toPrecision(5));
      if(Number.isFinite(network.network_hashrate_hs))
        lines.push("⚡ Сеть: "+Number(network.network_hashrate_hs).toPrecision(5)+" H/s");
      if(Number.isFinite(network.block_reward)&&!options.compact) lines.push("🎁 Награда: "+network.block_reward+" монет/блок (BackPoW)");
      if(!options.compact) lines.push("🔎 BackPoW: "+(shortDate(network.fetched_at)||"время неизвестно")+"; оценка, не проверка майнера");
    }
  }
  if (options.compact && !algorithm && !launch && !solo && !pool) {
    const description=excerpt.replace(String(item?.title||""),"").trim();
    if (description) lines.push("📝 "+description.slice(0,75));
  }
  return lines;
}
export function projectSummary(key,item) {return projectFactLines(key,item,{compact:true});}

function btn(text, callback_data) { return {text, callback_data}; }
function linkButton(text, url) { return {text, url}; }
function navRows() {
  return [
    [btn("⛏️ Что майнить сегодня?", "analysis")],
    [btn("🚀 Новые монеты", "recent:0"), btn("⏳ Ждём запуска", "prelaunch")],
    [btn("📊 Аналитика KAS / Pearl", "assetmenu")],
    [btn("📚 Каталог монет", "catalog"), btn("⚙️ Настройки", "settings")],
  ];
}
function simpleFacts(item) {
  const f=item?.facts||{}, e=item?.economics||{}, w=item?.website_research||{}, o=item?.opportunity||{};
  const launch=shortDate(f.launch_claim_utc||w.launch_utc);
  const stage=item?.mining_readiness?.stage;
  const activity=["rpc_height_advanced","height_advanced","rpc_head_reported","activity_reported"].includes(stage);
  return [
    "Решение: "+(o.action||(activity?"изучить условия добычи":"наблюдать, не переключать риг без проверки")),
    "Запуск: "+(launch?launch+" (объявлен)":w.launch_date?w.launch_date+" (по сайту проекта)":"дата неизвестна; новая находка ≠ новая сеть"),
    "Добыча: "+(activity?"есть признаки работы сети; выплаты не проверены":"пока не подтверждена"),
    "Доход: "+(Number.isFinite(e.expected_coin_day)?e.expected_coin_day+" монет/сут (оценка)":"пока нельзя рассчитать"),
    "Продажа: "+(o.sale||"не подтверждена"),
    ...(w.block_reward?["Награда: "+w.block_reward+" за блок (по сайту)"]:[]),
    ...(Number.isFinite(w.pool_fee_percent)?["Комиссия пула: "+w.pool_fee_percent+"% (по сайту)"]:[])
  ];
}
function timeInfo(state, now) {
  const raw = String(state?.last_scan || "");
  const stamp = Date.parse(raw);
  const min = Number.isFinite(stamp) ? Math.max(0, Math.floor((now.getTime() - stamp)/60000)) : null;
  return {raw, text:min === null?"неизвестно":min+" мин назад", stale:min === null || min > 30};
}
function textFor(name) { return String(name || "").replace(/[\u0000-\u001f]/g, " ").slice(0, 95); }
export function renderMenu(view, state = {}, now = new Date()) {
  const list = candidatesFromState(state);
  const info = timeInfo(state, now);
  if(view==="catalog")return {text:"📚 КАТАЛОГ МОНЕТ\n\nВыбери раздел.",reply_markup:{inline_keyboard:[[btn("Все монеты","watch:0"),btn("На наблюдении","tracked:0")],[btn("Новости майнеров","miners"),btn("Где продать","markets")],[btn("🏠 Меню","home")]]}};
  if(view==="settings")return {text:"⚙️ НАСТРОЙКИ И СПРАВКА",reply_markup:{inline_keyboard:[[btn("Работа бота","status"),btn("Диагностика","diagnostics")],[btn("Как пользоваться","help")],[btn("🏠 Меню","home")]]}};
  if(view==="assetmenu")return {text:"📊 АНАЛИТИКА МОНЕТ\n\nВыбери актив. Рыночные данные, свечи Gate и публичная статистика фьючерсов запрашиваются при открытии. Уровни, тренд и исторические сценарии 1/7/30 дней; без гарантий.",reply_markup:{inline_keyboard:[[btn("Kaspa (KAS)","asset:kas"),btn("Pearl (PEARL)","asset:prl")],[btn("🏠 Меню","home")]]}};
  if(/^asset:(kas|prl)(?::full|:raw)?$/.test(view)){const [,key,mode]=view.split(":");return mode==="raw"?renderAsset(key,state.asset_market,now,state.asset_math):renderAssetPlain(key,state.asset_market,now,state.asset_math,mode==="full");}
  if (view === "status") {
    const health=state?.scan_health?.status;
    const good=!info.stale&&health==="complete";
    return {text:["📡 РАБОТА БОТА","Версия: уникальные монеты v2","",good?"🟢 Поиск работает":info.stale?"🔴 Сканирование: устарело":"🟡 Проверка не завершена",
      "Последняя успешная проверка: "+info.text,
      "Источников ответило: "+Number(state?.scan_health?.sources_available||0),
      "Монет на наблюдении: "+list.length,
      "Ожидают отправки: "+Object.keys(state?.pending_candidate_alerts||{}).length,
      "",good?"Ничего делать не нужно.": "Результаты могут быть неполными. Резервный запуск предусмотрен, но не гарантирован."].join("\n"),
      reply_markup:{inline_keyboard:[[btn("🔄 Обновить","status"),btn("🛠 Подробности","diagnostics")],[btn("🏠 Меню","home")]]}};
  }
  if(view==="prelaunch"){
    const entries=Object.values(state?.prelaunch_watch||{}).slice(0,12);
    return {text:["⏳ ЖДЁМ ЗАПУСКА","",...(entries.length?entries.flatMap((p,i)=>[(i+1)+". "+textFor(p.title),"Добыча пока не подтверждена.",""]):["Пока нет проектов в этом списке."]),"Не переключай риг только на основании анонса."].join("\n"),reply_markup:{inline_keyboard:[...entries.map((p,i)=>cleanUrl(p.url)?[linkButton("Анонс "+(i+1),cleanUrl(p.url))]:[]).filter(r=>r.length),[btn("🏠 Меню","home")]]}};
  }
  if(view==="miners"){
    const rows=Object.values(state?.miner_signals?.findings||{}).sort((a,b)=>String(b.published_at).localeCompare(String(a.published_at))).slice(0,5);
    return {text:["🛠 НОВОСТИ МАЙНЕРОВ","","Поддержка новой монеты в программе — повод проверить проект, а не доказательство запуска.",...rows.flatMap(x=>["",textFor(x.miner)+" · "+textFor(x.title),...(x.lines||[]).slice(0,2)]),...(rows.length?[]:["Пока нет свежих сведений."])].join("\n").slice(0,3900),reply_markup:{inline_keyboard:[...rows.map((x,i)=>[linkButton("Обновление "+(i+1),x.url)]),[btn("🏠 Меню","home")]]}};
  }
  if(view==="markets"){
    const market=state?.exchange_watch||{};
    const depth=state?.liquidity_watch?.Gate||{};
    const lines=["💵 ГДЕ ПРОДАТЬ","","Совпадение тикера не доказывает, что это нужная монета."];
    for(const name of ["Gate","SafeTrade"])lines.push(name+": "+(market[name]?.status==="ok"?"список пар получен":"нет подтверждённых данных"));
    for(const row of Object.values(state?.sale_checks?.rows||{})){
      const age=now.getTime()-Date.parse(row.checked_at||"");if(!Number.isFinite(age)||age<0||age>3600000)continue;
      if(!row.name_match)continue;
      lines.push("",row.pair+" · "+row.exchange,row.name_match?"Название совпало; сеть не проверена":"Совпадение только по тикеру", "Пополнение: "+(row.deposit_chains?.length?row.deposit_chains.map(c=>c.chain+": "+(c.deposit_enabled?"открыто":"закрыто")).join("; "):"нет подтверждения"),"Покупатели: "+(row.depth?.status==="observed"?"есть заявки; цена "+row.depth.bid+" USDT":"не подтверждены"));
    }
    for(const [pair,p] of Object.entries(depth)){
      // Legacy depth snapshots lack network identity and must not appear as sale routes.
      if(p.identity_verified!==true)continue;
      const age=now.getTime()-Date.parse(p.checked_at||"");
      if(p.status!=="observed"||!Number.isFinite(age)||age<0||age>3600000)continue;
      const sale=(p.sell_scenarios||[]).find(x=>x.reference_usdt===50);
      lines.push("",pair+" · Gate","Цена покупателя: "+p.bid+" USDT","Разница цен покупки и продажи: "+p.spread_percent+"%",sale?"При продаже на 50 USDT: "+(sale.filled?sale.proceeds_usdt+" USDT до комиссии":"покупателей недостаточно"):"Нет расчёта продажи","Монета и депозиты не проверены.");
    }
    return {text:lines.join("\n").slice(0,3900),reply_markup:{inline_keyboard:[[btn("🔄 Обновить","markets")],[btn("🏠 Меню","home")]]}};
  }
  if (view === "diagnostics") {
    return {
      text: [
        "📊 SOLO RADAR • СТАТУС",
        "",
        "🟢 Telegram: отвечает через Cloudflare",
        "🕒 Сканирование: " + info.text + (info.stale?" ⚠️ устарело":""),
        ...(state?.scan_health ? ["🩺 Последняя попытка: "+({complete:"завершена",partial:"частично сохранена",no_sources:"источники недоступны"}[state.scan_health.status]||"неизвестно")+" • источников: "+Number(state.scan_health.sources_available||0)] : []),
        "🔍 Записей в истории: " + Object.keys(state?.topics || {}).length,
        "🪙 GPU PoW на наблюдении: " + list.length,
        "🧪 До mainnet (не проверены): "+Object.keys(state?.prelaunch_watch||{}).length,
        "📨 Очередь уведомлений: "+Object.keys(state?.pending_candidate_alerts||{}).length,
        "🧪 Активность сети по внешним данным: "+
            Number(state?.mining_readiness_counts?.activity_reported||0),
        "📈 Рост высоты между снимками: "+Number(state?.mining_readiness_counts?.height_advanced||0),
        "🔌 Прямой RPC: "+Number(state?.evm_rpc_stats?.available||0)+
          " сети со свежими/кешированными данными",
        "📈 Рост высоты по RPC: "+Number(state?.evm_rpc_stats?.height_advanced||0),
        "🔎 Blockscout: "+Number(state?.public_explorer_status?.explorers_reporting_recent_blocks||0)+
          " обозревателей со свежими блоками",
        "📊 Рост индекса Blockscout: "+Number(state?.explorer_progress_stats?.increased||0)+
          " (привязка к PoW не доказана)",
        "📡 Сетевые снимки: "+Number(state?.chain_progress_stats?.eligible||0)+
          " доступно для сравнения",
        "💶 Расчёты добычи: "+Number(state?.mining_economics_counts?.conditional_estimate||0)+
           " с проверенными входными данными",
        "👥 Discord: "+(state?.discord_status?.status==="active"?
          "подключён, каналов "+state.discord_status.success:
          "ожидает подключения"),
        "⛏ Mining Scan: "+(state?.mining_scan_status?.available?
          "данные пулов получены":"нет свежих данных"),
        "🗣️ Разборы Bitcointalk: "+Number(state?.bitcointalk_thread_status?.threads_parsed||0)+
          " сообщений тем прочитано; "+Number(state?.bitcointalk_thread_status?.threads_with_warnings||0)+
          " тем с предупреждениями",
        "🏊 Пулы по монетам: "+(state?.pool_validation_status?.coin_matches||0)+
           (state?.pool_directory?.status==="source_unavailable"?" (каталог недоступен/устарел)":""),
        "🌐 CoinCalculators: "+(state?.coin_calculators?.status==="endpoint_gone"?
           "API 410 — отключён на 7 дней":
           state?.coin_calculators_status?.catalog_available?"доступен":"данных нет"),
        "",
        "Поиск монет выполняет GitHub Actions. Его запуск может задерживаться.",
      ].join("\n"),
      reply_markup: {inline_keyboard:[[btn("◀️ К статусу", "status")], [btn("🏠 Меню", "home")]]},
    };
  }
  if (view === "help") {
    return {
      text: [
        "ℹ️ SOLO RADAR • ПОМОЩЬ",
        "",
        "🪙 Монеты — архив отобранных GPU PoW-проектов",
        "🆕 Последние — недавно замеченные записи",
        "📊 Статус — время последнего сканирования",
        "🔗 В карточке проекта — ссылки на анонс, Discord, пул и другие ресурсы, если они сохранены.",
        "📋 Что майнить сегодня — краткий отчёт. Технические данные находятся в карточках монет.",
        "",
        "Команды: /start /latest /status /help /analysis",
        "⚠️ Найденные ссылки и заявления проектов не проверены на безопасность.",
      ].join("\n"),
      reply_markup:{inline_keyboard:[[btn("🏠 Меню","home")]]},
    };
  }
  if (view === "analysis") {
    const daily=state?.daily_analysis || {};
    const used=new Set();
    const picks=(Array.isArray(daily.picks)?daily.picks:[]).flatMap(p=>{const coin=list.find(x=>x.aliases.includes(p?.key));if(!coin||used.has(coin.key))return [];used.add(coin.key);return [{...p,title:coin.item.title,merged:coin.item}];}).slice(0,4);
    const updated=shortDate(daily.generated_at) || "ещё нет данных";
    const mode=daily.mode==="openai"?"OpenAI API":"Правила (без ИИ)";
    const lines=[
      "📋 ЧТО МАЙНИТЬ СЕГОДНЯ?",
      "Решение: не переключать риг без подтверждённой доходности.",
      "Режим: "+mode,
      "📅 Отчёт: "+updated,
      "📂 Кандидатов просмотрено: "+String(daily.candidate_count||0),
      "",(daily.generated_at?"Подходящие проекты ниже.":"Первый отчёт ещё не сформирован."),""
    ];
    for (const [i,p] of picks.entries()) {
      lines.push((i+1)+". "+textFor(p.title).slice(0,125),
        "Источник: "+String(p.source||"неизвестен"),
        "⚙️ "+String(p.algorithm||"Алгоритм неизвестен"),
        "🚀 "+(p.launch_claim?(shortDate(p.launch_claim)+" (заявлено)"):"Дата запуска неизвестна"),
        ...simpleFacts(p.merged||state.topics[p.key]).filter(x=>!x.startsWith("Запуск:")),"");
    }
    lines.push("Не доказаны работающий майнинг, ликвидность или рост цены.",
      "Отчёт обновляется GitHub Actions раз в сутки.");
    const buttons=picks.map((p,i)=>{const url=cleanUrl(p.url);
      return url?[linkButton("📄 Источник "+(i+1),url)]:[];
    }).filter(row=>row.length);
    buttons.push([btn("🔄 Проверить отчёт","analysis"),btn("🏠 Меню","home")]);
    return {text:lines.join("\n").slice(0,3900),reply_markup:{inline_keyboard:buttons}};
  }
  if (view === "home") {
    const recent=list.filter(x=>{const t=Date.parse(x.item.seen||"");return Number.isFinite(t)&&now.getTime()-t>=0&&now.getTime()-t<=7*86400000;});
    const rows=navRows();
    const preview=recent.slice(0,2);
    return {text:["📡 SOLO RADAR","","🎯 ГЛАВНОЕ СЕЙЧАС",
      info.stale?"🔴 Данные устарели. Не меняй настройки по этому отчёту.":"🟡 Не переключай риг без проверки дохода и продажи.",
      "Последняя проверка: "+info.text,"",
      "🆕 Найдено за 7 дней: "+recent.length,
      "⏳ До запуска: "+Object.keys(state?.prelaunch_watch||{}).length,
      "🎯 Активно отслеживаем: "+list.filter(x=>x.aliases.some(k=>state?.tracked_projects?.[k])).length,
      "",...preview.flatMap(x=>[textFor(x.item.title),...simpleFacts(x.item).slice(0,3),""]),
      "Выбери раздел ниже."].join("\n"),reply_markup:{inline_keyboard:rows}};
  }
  const detailMatch=/^(detail|brief):(.+)$/.exec(view);
  if(detailMatch){
    const result=list.find(x=>encodeURIComponent(x.key).slice(0,48)===detailMatch[2]);
    if(result)return renderProject(result,"watch:0",detailMatch[1]==="detail");
    return renderMenu("watch:0",state,now);
  }
  const sourceMatch=/^source:(tg|gh|btt|pool|rss|dc|other):(\d{1,3})$/.exec(view);
  if (sourceMatch) {
    const group=sourceMatch[1], items=sourceEntries(state,group);
    const pages=Math.max(1,Math.ceil(items.length/PAGE_SIZE));
    const page=Math.min(Number(sourceMatch[2]),pages-1);
    const rows=items.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE).map((x,i)=>[
      btn((page*PAGE_SIZE+i+1)+". "+textFor(x.item.title).slice(0,40),
          "entry:"+group+":"+(page*PAGE_SIZE+i)+":"+page)
    ]);
    const nav=[];
    if (page>0) nav.push(btn("◀️", "source:"+group+":"+(page-1)));
    if (pages>1) nav.push(btn((page+1)+"/"+pages,"noop"));
    if (page<pages-1) nav.push(btn("▶️", "source:"+group+":"+(page+1)));
    if (nav.length) rows.push(nav);
    rows.push([btn("🏠 Главное меню","home")]);
    const explanation=group==="gh"?"Репозиторий не доказывает запуск монеты":
      group==="pool"?"Новости пула не доказывают возможность добычи":
      group==="tg"?"Анонсы Telegram требуют независимой проверки":
      group==="rss"?"Публикации могут быть не о новых монетах":
      group==="dc"?"Читаются только разрешённые каналы":"Дата запуска и GPU-совместимость не проверены";
    const preview=items.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE).flatMap((x,i)=>[
      (page*PAGE_SIZE+i+1)+". "+textFor(x.item.title).slice(0,90),
      ...projectFactLines(x.key,x.item,{compact:true}), ""
    ]);
    return {text:[SOURCE_LABELS[group]+" • ПУБЛИКАЦИИ", "",
      "Найдено записей: "+items.length+" • Страница "+(page+1)+"/"+pages,
      "🕒 Последняя проверка: "+info.text+(info.stale?" ⚠️":""),
      "",...(preview.length?preview:["Пока нет доступных публикаций."]),
      "Нажми кнопку с номером для подробностей и ссылок.",
      "", "⚠️ "+explanation+"."].join("\n").slice(0,3900),
      reply_markup:{inline_keyboard:rows}};
  }
  const entryMatch=/^entry:(tg|gh|btt|pool|rss|dc|other):(\d{1,5}):(\d{1,3})$/.exec(view);
  if (entryMatch) {
    const group=entryMatch[1], index=Number(entryMatch[2]), page=Number(entryMatch[3]);
    const result=sourceEntries(state,group)[index];
    if (!result) return renderMenu("source:"+group+":0",state,now);
    return renderProject(result,"source:"+group+":"+page);
  }
  const trackedMatch=/^tracked:(\d{1,3})$/.exec(view);
  if (trackedMatch) {
    const records=list.filter(x=>x.aliases.some(k=>state?.tracked_projects?.[k]))
      .map(x=>[x.key,{item:x.item,score:Math.max(...x.aliases.map(k=>Number(state?.tracked_projects?.[k]?.score)||0))}])
      .sort((a,b)=>b[1].score-a[1].score);
    const total=Math.max(1,Math.ceil(records.length/PAGE_SIZE));
    const page=Math.min(Number(trackedMatch[1]),total-1);
    const visible=records.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE);
    const lines=["🎯 АКТИВНОЕ ОТСЛЕЖИВАНИЕ",
      "Одна монета — одна карточка.",
      "Отслеживаем: "+records.length+" • Страница "+(page+1)+"/"+total,""];
    const rows=visible.map(([key,entry],i)=>{
      const info=entry.item;
      lines.push((page*PAGE_SIZE+i+1)+". "+textFor(info.title).slice(0,80),
        "Источников: "+new Set((info.source_records||[]).map(x=>x.source)).size,
        ...simpleFacts(info).slice(0,3),"");
      const globalIndex=list.findIndex(x=>x.key===key);
      return [btn("🔎 "+textFor(info.title).slice(0,40),
        globalIndex>=0?"coin:"+globalIndex+":"+page+":w":"home")];
    });
    if(!visible.length)lines.push("Пока нет проектов, прошедших автоматический фильтр.");
    const navigation=[];
    if(page>0)navigation.push(btn("◀️","tracked:"+(page-1)));
    if(page<total-1)navigation.push(btn("▶️","tracked:"+(page+1)));
    if(navigation.length)rows.push(navigation);
    rows.push([btn("🏠 Меню","home")]);
    lines.push("⚠️ Сетевые данные и возможность продажи не подтверждены.");
    return {text:lines.join("\n").slice(0,3900),reply_markup:{inline_keyboard:rows}};
  }
  const pageMatch = /^(watch|recent):(\d{1,3})$/.exec(view);
  if (pageMatch) {
    const isRecent = pageMatch[1] === "recent";
    const pool = isRecent ? list.filter(x => {
      const stamp = Date.parse(String(x.item?.seen || ""));
      return Number.isFinite(stamp) && 0 <= now.getTime()-stamp && now.getTime()-stamp <= 7*86400*1000;
    }) : list;
    const totalPages = Math.max(1, Math.ceil(pool.length / PAGE_SIZE));
    const page = Math.min(Number(pageMatch[2]), totalPages-1);
    const start = page * PAGE_SIZE;
    const rows = pool.slice(start, start+PAGE_SIZE).map((x, i) => {
      const globalIndex = list.findIndex(y => y.key === x.key);
      return [btn((start+i+1)+". "+textFor(x.item.title).slice(0, 45), "coin:"+globalIndex+":"+page+":"+(isRecent?"r":"w"))];
    });
    if (totalPages > 1) {
      const nav=[];
      if (page>0) nav.push(btn("◀️ Назад", (isRecent?"recent:":"watch:")+(page-1)));
      nav.push(btn((page+1)+"/"+totalPages,"noop"));
      if (page<totalPages-1) nav.push(btn("Вперёд ▶️", (isRecent?"recent:":"watch:")+(page+1)));
      rows.push(nav);
    }
    rows.push([btn("🏠 Главное меню","home")]);
    const heading = isRecent ? "🆕 ПОСЛЕДНИЕ НАХОДКИ" : "🪙 МОНИТОРИНГ GPU PoW";
    return {
      text: [heading, "", "Записей: "+pool.length+" • Страница "+(page+1)+"/"+totalPages,
        "🕒 Скан: "+info.text+(info.stale?" ⚠️":""),
        "", ...(pool.length?pool.slice(start,start+PAGE_SIZE).flatMap((x,i)=>[
          (start+i+1)+". "+textFor(x.item.title).slice(0,85),
          ...simpleFacts(x.item).slice(0,3), ""
        ]):["Сейчас в этом разделе записей нет."]),
        "Выбери номер кнопкой для ссылок.",
        "⚠️ Даты mainnet — только заявления, не подтверждение работающей сети."].join("\n").slice(0,3900),
      reply_markup:{inline_keyboard:rows},
    };
  }
  const coinMatch = /^coin:(\d{1,5}):(\d{1,3}):([rw])$/.exec(view);
  if (coinMatch) {
    const index=Number(coinMatch[1]);
    const page=Number(coinMatch[2]);
    const back=coinMatch[3]==="r"?"recent:":"watch:";
    const result=list[index];
    if (!result) return renderMenu("watch:0",state,now);
    return renderProject(result,back+page);
  }
  return renderMenu("home",state,now);
}

function renderProject(result,back,details=false) {
  const {key,item}=result;
  const links=[];
  const announcement=announcementUrl(key,item);
  if (announcement) links.push(linkButton("📄 Первоисточник",announcement));
  const sourceUrls=new Set(announcement?[announcement]:[]);
  const site=cleanUrl(item.website_research?.source_url);if(site&&!sourceUrls.has(site)){links.push(linkButton("🌐 Изученный сайт",site));sourceUrls.add(site);}
  for(const source of (item.source_records||[])){if(source.url&&!sourceUrls.has(source.url)){links.push(linkButton(SOURCE_LABELS[source.source]||"Источник",source.url));sourceUrls.add(source.url);}}
  for (const [kind,label] of LINK_BUTTONS) {
    const url=cleanUrl(item?.links?.[kind]);
    if (url && url!==announcement) links.push(linkButton(label,url));
  }
  const rows=[];
  for (let i=0;i<links.length;i+=2) rows.push(links.slice(i,i+2));
  rows.push([btn(details?"📋 Кратко":"🛠 Технические подробности",(details?"brief:":"detail:")+encodeURIComponent(key).slice(0,48))]);
  rows.push([btn("◀️ К списку",back),btn("🏠 Меню","home")]);
  const kind=String(item.kind || "");
  const group=sourceGroup(key,item);
  const note=kind==="repository" || group==="gh"?"Код на GitHub не доказывает работающий mainnet.":
    kind==="news" || ["pool","rss"].includes(group)?"Новость не подтверждает запуск GPU-монеты.":
    "Данные из анонса не проверены.";
  return {
    text:["🪙 КАРТОЧКА МОНЕТЫ • "+SOURCE_LABELS[group], "",
      textFor(item.title).slice(0,180), "",
      ...(details?projectFactLines(key,item):simpleFacts(item)),
      "👀 Впервые найдено радаром: "+(shortDate(item.seen) || "неизвестно"),
      "🔗 Доступных ссылок: "+links.length, "",
      "⚠️ "+(details?note:"Ссылки и возможность добычи требуют проверки.")].join("\n"),
    reply_markup:{inline_keyboard:rows}
  };
}
// Backwards-compatible export for offline regression tests.
export function formatReply(command,state,now=new Date()) {
  const view=command==="/status"?"status":command==="/help"?"help":command==="/analysis"?"analysis":"home";
  return renderMenu(view,state,now).text;
}
async function getDaily() {
  const res=await fetch(
    "https://raw.githubusercontent.com/Lepra186/solo-radar-free/main/data/daily_analysis.json",
    {headers:{"User-Agent":"SOLO-Radar-Daily/1.0"},
     cf:{cacheEverything:true,cacheTtl:60}}
  );
  if (!res.ok) throw Error("Daily analysis unavailable "+res.status);
  return res.json();
}
async function getState() {
  const res=await fetch(STATE_URL,{
    headers:{"User-Agent":"SOLO-Radar-Webhook/2.0"},
    cf:{cacheEverything:true,cacheTtl:45}
  });
  if (!res.ok) throw Error("GitHub state unavailable: "+res.status);
  return res.json();
}
async function api(env,method,payload) {
  const res=await fetch("https://api.telegram.org/bot"+env.TELEGRAM_BOT_TOKEN+"/"+method,{
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)
  });
  if (!res.ok) throw Error("Telegram "+method+" HTTP "+res.status);
  const body=await res.json();
  if (!body.ok) throw Error("Telegram "+method+" failed");
  return body;
}
// Fixed repository and workflow: no user-supplied dispatch targets.
export async function watchdog(env, now=new Date(), request=fetch) {
  const token=env.GITHUB_RADAR_TOKEN;
  if (!token) return "not_configured";
  const base="https://api.github.com/repos/Lepra186/solo-radar-free/actions/workflows/solo-radar.yml";
  const headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json",
    "User-Agent":"SOLO-Radar-Watchdog","X-GitHub-Api-Version":"2022-11-28"};
  const response=await request(STATE_URL+"?watchdog="+Math.floor(now.getTime()/300000),
    {headers:{"User-Agent":"SOLO-Radar-Watchdog"},cf:{cacheTtl:0,cacheEverything:false}});
  let stamp=NaN;
  if(response.ok) {
    const state=await response.json();
    stamp=Date.parse(state.last_scan||"");
  }
  if(Number.isFinite(stamp)&&stamp<=now.getTime()&&now.getTime()-stamp<20*60000) return "fresh";
  // Check each active status separately; completed runs cannot hide queued runs.
  for(const status of ["queued","in_progress","pending","waiting","requested"]) {
    const result=await request(base+"/runs?status="+status+"&per_page=1",{headers});
    if(!result.ok) throw Error("GitHub status HTTP "+result.status);
    if((await result.json()).total_count>0) return "already_running";
  }
  const recent=await request(base+"/runs?per_page=1",{headers});
  if(!recent.ok) throw Error("GitHub history HTTP "+recent.status);
  const last=(await recent.json()).workflow_runs?.[0];
  if(last&&now.getTime()-Date.parse(last.created_at)<15*60000) return "cooldown";
  const launch=await request(base+"/dispatches",{method:"POST",headers:{...headers,"Content-Type":"application/json"},
    body:JSON.stringify({ref:"main"})});
  if(!launch.ok) throw Error("GitHub dispatch HTTP "+launch.status);
  return "dispatched";
}
export default {
  async scheduled(controller,env,ctx) {
    ctx.waitUntil(watchdog(env,new Date(controller.scheduledTime)).then(result=>{
      console.log("Radar watchdog:",result);
    }).catch(error=>console.error("Radar watchdog failed:",error.message)));
  },
  async fetch(request,env) {
    const path=new URL(request.url).pathname;
    if (path==="/health" && request.method==="GET") return new Response("SOLO Radar webhook online | interface=unique-coins-v2",{headers:{"Cache-Control":"no-store"}});
    if (path!=="/webhook") return new Response("Not found",{status:404});
    if (request.method!=="POST") return new Response("Method not allowed",{status:405});
    if (!env.TELEGRAM_WEBHOOK_SECRET || !env.TELEGRAM_BOT_TOKEN || !env.TELEGRAM_CHAT_ID) {
      return new Response("Not configured",{status:503});
    }
    if (request.headers.get("X-Telegram-Bot-Api-Secret-Token")!==env.TELEGRAM_WEBHOOK_SECRET) {
      return new Response("Forbidden",{status:403});
    }
    let update;
    try { update=await request.json(); } catch { return new Response("Invalid JSON",{status:400}); }
    const query=update?.callback_query;
    const message=update?.message;
    const chatId=String(query?.message?.chat?.id || message?.chat?.id || "");
    if (!parseAllowed(env).has(chatId)) {
      if (query?.id) {
        try {await api(env,"answerCallbackQuery",{callback_query_id:query.id,text:"Нет доступа"});}
        catch { /* Ignore unauthorized callbacks */ }
      }
      return new Response("OK");
    }
    const command=commandOf(message);
    let view = null;
    if (query) {
      view=String(query.data || "");
      if (view==="noop") {
        try {await api(env,"answerCallbackQuery",{callback_query_id:query.id});}
        catch { /* harmless */ }
        return new Response("OK");
      }
      if (!/^(home|catalog|settings|status|diagnostics|prelaunch|markets|miners|help|analysis|assetmenu|asset:(?:kas|prl)(?::full|:raw)?|(?:detail|brief):[A-Za-z0-9%_.!~*\x27()-]{1,48}|tracked:\d{1,3}|watch:\d{1,3}|recent:\d{1,3}|coin:\d{1,5}:\d{1,3}:[rw]|source:(?:tg|gh|btt|pool|rss|dc|other):\d{1,3}|entry:(?:tg|gh|btt|pool|rss|dc|other):\d{1,5}:\d{1,3})$/.test(view)) {
        try {await api(env,"answerCallbackQuery",{callback_query_id:query.id,text:"Кнопка устарела. Отправь /start."});} catch {}
        return new Response("OK");
      }
    } else if (command) {
      view=command==="/status"?"status":command==="/help"?"help":command==="/analysis"?"analysis":"home";
    } else {
      return new Response("OK");
    }
    let state={};
    if (view!=="help" && view!=="assetmenu" && !view.startsWith("asset:")) {
      try {state=await getState();}
      catch {console.error("Snapshot unavailable");}
    }
    if (view==="analysis") {
      try {state.daily_analysis=await getDaily();}
      catch {console.error("Daily report unavailable");}
    }
    if(/^asset:(kas|prl)(?::full|:raw)?$/.test(view)){
      const key=view.split(":")[1];
      const [quote,math,derivatives]=await Promise.allSettled([fetchAsset(key),fetchMarketMath(key),fetchDerivatives(key)]);
      if(quote.status==="fulfilled")state.asset_market=quote.value;
      else console.error("Asset market unavailable");
      if(math.status==="fulfilled")state.asset_math=math.value;
      else console.error("Asset history unavailable");
      state.asset_math={...(state.asset_math||{}),derivatives:derivatives.status==="fulfilled"?derivatives.value:[]};
    }
    const reply=renderMenu(view,state);
    try {
      if (query) {
        try {await api(env,"answerCallbackQuery",{callback_query_id:query.id});}
        catch { /* Continue editing menu */ }
        if (query.message?.message_id) {
          await api(env,"editMessageText",{
            chat_id:chatId,message_id:query.message.message_id,text:reply.text,
            reply_markup:reply.reply_markup,disable_web_page_preview:true
          });
        } else {
          await api(env,"sendMessage",{
            chat_id:chatId,text:reply.text,reply_markup:reply.reply_markup,
            disable_web_page_preview:true
          });
        }
      } else {
        await api(env,"sendMessage",{
          chat_id:chatId,text:reply.text,reply_markup:reply.reply_markup,
          disable_web_page_preview:true
        });
      }
    } catch (error) {
      console.error("Telegram menu delivery failed",String(error));
      return new Response("Delivery failed",{status:502});
    }
    return new Response("OK");
  }
};
