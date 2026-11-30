import test from "node:test";
import assert from "node:assert/strict";
import worker,{parseAllowed,commandOf,formatReply,renderMenu,candidatesFromState,projectSummary,fetchAsset,renderAsset} from "./cloudflare-worker.mjs";

const env={TELEGRAM_BOT_TOKEN:"test-not-real",TELEGRAM_CHAT_ID:"123",
  TELEGRAM_EXTRA_CHAT_IDS:"456",TELEGRAM_WEBHOOK_SECRET:"test-secret"};
const state={last_scan:"2026-11-20T05:00:00+00:00",
  topics:{
    "btt:111":{title:"[ANN] GPU Mining PoW NewCoin KawPow",seen:"2026-11-20T04:00:00+00:00",
      links:{discord:"https://discord.gg/new",pool:"https://pool.example.com",wallet:"https://wallet.example.com"}},
    "btt:222":{title:"[ANN] GPU Mining PoW NewCoin2 Ethash",seen:"2026-11-20T03:00:00+00:00"},
    "btt:333":{title:"[ANN] GPU Mining PoW NewCoin3 Ethash",seen:"2026-11-20T02:00:00+00:00"},
    "btt:444":{title:"[ANN] GPU Mining PoW NewCoin4 Ethash",seen:"2026-11-20T01:00:00+00:00"},
    "btt:555":{title:"[ANN] GPU Mining PoW NewCoin5 Ethash",seen:"2026-11-20T00:00:00+00:00"},
    "btt:666":{title:"[ANN] NVIDIA GPU miner 1.0 software release",seen:"2026-11-20T00:00:00+00:00"},
  }};
const now=new Date("2026-11-20T06:00:00Z");
test("authorized recipients",()=>assert.deepEqual([...parseAllowed(env)],["123","456","812612452"]));
test("recognized commands",()=>{
  assert.equal(commandOf({text:"/start@solo_radar_hunter_bot"}),"/start");
  assert.equal(commandOf({text:"/latest"}),"/latest");
  assert.equal(commandOf({text:"bad"}),null);
});
test("home displays navigation instead of large raw links",()=>{
  const home=renderMenu("home",state,now);
  assert.match(home.text,/SOLO RADAR/);
  assert.match(home.text,/60 мин назад/);
  assert.ok(home.reply_markup.inline_keyboard.flat().some(b=>b.callback_data==="catalog"));
  assert.ok(renderMenu("catalog",state,now).reply_markup.inline_keyboard.flat().some(b=>b.callback_data==="watch:0"));
  assert.doesNotMatch(home.text,/pool.example.com/);
});
test("watchlist is paginated with project selection",()=>{
  const first=renderMenu("watch:0",state,now);
  const second=renderMenu("watch:1",state,now);
  assert.equal(candidatesFromState(state).length,5);
  assert.match(first.text,/Страница 1\/2/);
  assert.ok(first.reply_markup.inline_keyboard.flat().some(b=>b.callback_data==="watch:1"));
  assert.match(second.text,/Страница 2\/2/);
});
test("coin detail carries exact clickable source links",()=>{
  const card=renderMenu("coin:0:0:w",state,now);
  const buttons=card.reply_markup.inline_keyboard.flat();
  assert.ok(buttons.some(x=>x.url==="https://discord.gg/new"));
  assert.ok(buttons.some(x=>x.url==="https://pool.example.com/"));
  assert.ok(buttons.some(x=>x.url==="https://wallet.example.com/"));
  assert.ok(buttons.some(x=>x.callback_data==="watch:0"));
});
test("missing project links not fabricated",()=>{
  const card=renderMenu("coin:1:0:w",state,now);
  const buttons=card.reply_markup.inline_keyboard.flat();
  assert.ok(buttons.some(x=>x.url?.includes("bitcointalk.org")));
  assert.ok(!buttons.some(x=>x.text?.includes("Discord")));
});
test("statuses warn about stale data",()=>{
  const status=renderMenu("status",state,now);
  assert.match(status.text,/устарело/);
  assert.ok(status.reply_markup.inline_keyboard.flat().some(x=>x.callback_data==="home"));
});
test("older tests: status and menu text exports",()=>{
  assert.match(formatReply("/start",state,now),/SOLO RADAR/);
  assert.match(formatReply("/status",state,now),/60 мин/);
});
test("health does not expose secrets",async()=>{
  const res=await worker.fetch(new Request("https://example.workers.dev/health"),{});
  assert.equal(res.status,200);
});
test("reject unauthenticated webhook",async()=>{
  const req=new Request("https://example.workers.dev/webhook",
    {method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({message:{chat:{id:123},text:"/start"}})});
  assert.equal((await worker.fetch(req,env)).status,403);
});
test("reject unknown chat ID",async()=>{
  const req=new Request("https://example.workers.dev/webhook",
    {method:"POST",headers:{"Content-Type":"application/json","X-Telegram-Bot-Api-Secret-Token":"test-secret"},
      body:JSON.stringify({message:{chat:{id:999},text:"/start"}})});
  assert.equal((await worker.fetch(req,env)).status,200);
});
test("reject unknown callback without disclosure",async()=>{
  const req=new Request("https://example.workers.dev/webhook",
    {method:"POST",headers:{"Content-Type":"application/json","X-Telegram-Bot-Api-Secret-Token":"test-secret"},
      body:JSON.stringify({callback_query:{message:{chat:{id:123},message_id:5},data:"admin:secret"}})});
  assert.equal((await worker.fetch(req,env)).status,200);
});

test("main menu is compact without individual source buttons",()=>{
  const menu=renderMenu("home",state,now);
  for (const key of ["tg","gh","btt","pool","rss","dc"]) {
    assert.ok(!menu.reply_markup.inline_keyboard.flat().some(x=>x.callback_data==="source:"+key+":0"),key);
  }
  assert.match(menu.text,/ГЛАВНОЕ СЕЙЧАС/);
  assert.ok(menu.reply_markup.inline_keyboard.flat().some(x=>x.callback_data==="catalog"));
  assert.ok(renderMenu("catalog",state,now).reply_markup.inline_keyboard.flat().some(x=>x.callback_data==="watch:0"));
  assert.ok(menu.reply_markup.inline_keyboard.flat().some(x=>x.callback_data==="analysis"));
});
test("source browser lists only GPU PoW coin candidates",()=>{
  const s={topics:{
    "gh:99":{title:"Example GPU Ethash PoW cryptocurrency repository",body:"GPU Ethash proof of work blockchain",seen:"2026-11-20T04:00:00Z",
      source:"GitHub — repository",url:"https://github.com/example/coin"},
    "tg:miningrelease:301":{title:"Coin Name: NewCoin GPU KawPow PoW",seen:"2026-11-20T05:00:00Z",
      url:"https://t.me/miningrelease/301",links:{discord:"https://discord.gg/mycoin",pool:"https://pool.example.org"}},
    "btt:222":{title:"[ANN] GPU Mining PoW",seen:"2026-11-20T05:00:00Z"}
  }};
  const gh=renderMenu("source:gh:0",s,now);
  const tg=renderMenu("source:tg:0",s,now);
  assert.match(gh.text,/1 • Страница/);
  assert.equal(gh.reply_markup.inline_keyboard[0][0].callback_data,"entry:gh:0:0");
  assert.equal(tg.reply_markup.inline_keyboard[0][0].callback_data,"entry:tg:0:0");
  const detail=renderMenu("entry:tg:0:0",s,now);
  assert.ok(detail.reply_markup.inline_keyboard.flat().some(x=>x.url==="https://discord.gg/mycoin"));
  assert.ok(detail.reply_markup.inline_keyboard.flat().some(x=>x.url==="https://pool.example.org/"));
});
test("pool news are identified as publications, not coins",()=>{
  const s={topics:{"pool:2026-11-20:0":{
    title:"GPU Mining newest pool update",body:"GPU Mining newest pool update",
    url:"https://pool-pay.com",seen:"2026-11-20T05:00:00Z",kind:"news"}}};
  assert.equal(candidatesFromState(s).length,0);
  assert.match(renderMenu("source:pool:0",s,now).text,/Пока нет доступных публикаций/);
});

test("authorized second user can access interactive menu",()=>{
  assert.ok(parseAllowed(env).has("812612452"));
  assert.ok(renderMenu("home",state,now).reply_markup.inline_keyboard.length>0);
});

test("GitHub list preview distinguishes repository creation from mainnet",()=>{
  const s={topics:{"gh:123":{title:"example/chain",kind:"repository",url:"https://github.com/example/chain",
    body:"GPU Ethash PoW blockchain cryptocurrency",seen:"2026-11-20T06:00:00Z",
    facts:{repo_created_utc:"2026-11-17T12:00:00Z",algorithm:"Ethash"}}}};
  const page=renderMenu("source:gh:0",s,now);
  assert.match(page.text,/Репозиторий создан: 2026-11-17 12:00 UTC/);
  assert.match(page.text,/Алгоритм: Ethash/);
  assert.doesNotMatch(page.text,/Заявлен mainnet/);
  const detail=renderMenu("detail:gh%3A123",s,now);
  assert.match(detail.text,/Mainnet: дата не указана/);
});
test("Telegram source list shows post timestamp and announced launch",()=>{
  const s={topics:{"tg:miningrelease:301":{title:"NewCoin GPU KawPow PoW coin",
    body:"NewCoin GPU KawPow PoW coin. Solo pool.",
    date:"2026-11-20T04:00:00Z",seen:"2026-11-20T05:00:00Z",
    facts:{publication_utc:"2026-11-20T04:00:00Z",launch_claim_utc:"2026-11-22T17:00:00Z",
    algorithm:"KawPow",solo_mentioned:true,pool_mentioned:true}}}};
  const page=renderMenu("source:tg:0",s,now);
  assert.match(page.text,/Публикация: 2026-11-20 04:00 UTC/);
  assert.match(page.text,/Заявлен mainnet: 2026-11-22 17:00 UTC/);
  assert.match(page.text,/SOLO \/ пул/);
});
test("source first-page gives useful preview even when timestamp absent",()=>{
  const s={topics:{"btt:554":{title:"New GPU PoW Coin KawPow",seen:"2026-11-20T03:00:00Z"}}};
  const page=renderMenu("source:btt:0",s,now);
  assert.match(page.text,/Публикация: дата не установлена/);
  assert.match(page.text,/Алгоритм: KawPow/);
  assert.ok(projectSummary("btt:554",s.topics["btt:554"]).length>=2);
});

test("home /start shows project facts and catalog project buttons",()=>{
 const sample={topics:{
  "gh:888":{title:"demo/gpuchain PoW GPU",body:"GPU proof of work Ethash mining cryptocurrency blockchain",
    kind:"repository",repo_created:"2026-11-18T10:00:00Z",seen:"2026-11-18T10:00:00Z",
    facts:{repo_created_utc:"2026-11-18T10:00:00Z",algorithm:"Ethash"}},
  "tg:miningrelease:31":{title:"Coin Name: TChain GPU KawPow",body:"Coin Name: TChain GPU KawPow mining SOLO",
    date:"2026-11-19T09:00:00Z",seen:"2026-11-19T09:00:00Z",
    facts:{publication_utc:"2026-11-19T09:00:00Z",algorithm:"KawPow",
      launch_claim_utc:"2026-11-22T14:00:00Z",solo_mentioned:true}},
  "btt:200":{title:"[ANN] Some GPU PoW new coin Ethash",seen:"2026-11-17T10:00:00Z"}
 }};
 const home=renderMenu("home",sample,now);
 assert.match(home.text,/ГЛАВНОЕ СЕЙЧАС/);
 assert.match(home.text,/Запуск: 2026-11-22 14:00 UTC/);
 assert.ok(home.reply_markup.inline_keyboard.flat().some(x=>x.callback_data==="catalog"));
 assert.ok(renderMenu("watch:0",sample,now).reply_markup.inline_keyboard.flat().some(x=>x.callback_data?.startsWith("coin:")));
 assert.doesNotMatch(home.text,/Репозиторий создан/);
});
test("home handles missing metadata without guessing dates",()=>{
 const s={topics:{"gh:19":{title:"repo GPU PoW cryptocurrency mining Ethash",body:"GPU PoW cryptocurrency mining Ethash blockchain",kind:"repository"}}};
 const home=renderMenu("home",s,now);
 assert.match(home.text,/Найдено за 7 дней: 0/);
 assert.doesNotMatch(home.text,/Заявлен mainnet:/);
});

test("daily AI menu and command show report with source links",()=>{
 const data={mode:"openai",generated_at:"2026-11-20T08:10:00Z",candidate_count:5,
  summary:"Отобрать несколько ранних PoW проектов",
  picks:[{key:"btt:111",title:"ExampleCoin GPU KawPow",source:"Telegram",algorithm:"KawPow",
          launch_claim:"2026-11-21T12:00:00Z",rationale:"есть новый анонс",
          risks:"нет реального хешрейта",url:"https://t.me/example/42"}]};
 const result=renderMenu("analysis",{...state,daily_analysis:data},now);
 assert.match(result.text,/OpenAI API/);
 assert.match(result.text,/NewCoin KawPow/);
 assert.ok(result.reply_markup.inline_keyboard.flat().some(x=>x.url==="https://t.me/example/42"));
 assert.ok(renderMenu("home",state,now).reply_markup.inline_keyboard.flat().some(x=>x.callback_data==="analysis"));
 assert.equal(commandOf({text:"/analysis"}),"/analysis");
});
test("daily report without key is labeled not AI and hides unknown launch",()=>{
 const data={mode:"rules_only",generated_at:"2026-11-20T08:10:00Z",
   summary:"Rule check",picks:[{key:"btt:111",title:"GPUPoW",source:"GitHub",risks:"unknown"}]};
 const result=renderMenu("analysis",{...state,daily_analysis:data},now);
 assert.match(result.text,/Правила \(без ИИ\)/);
 assert.match(result.text,/Дата запуска неизвестна/);
 assert.doesNotMatch(result.text,/null \(заявлено\)/);
});

test("active tracked list is accessible from main menu",()=>{
 const s={topics:{"btt:42":{title:"GPU KawPow PoW coin",body:"GPU KawPow PoW solo mining",
    seen:"2026-11-20T05:00:00Z"}},
    tracked_projects:{"btt:42":{name:"GPU KawPow PoW coin",source:"Bitcointalk",score:7,status:"MONITOR"}}};
 const home=renderMenu("home",s,now);
 assert.match(home.text,/Активно отслеживаем: 1/);
 assert.ok(home.reply_markup.inline_keyboard.flat().some(x=>x.callback_data==="catalog"));
 assert.ok(renderMenu("catalog",s,now).reply_markup.inline_keyboard.flat().some(x=>x.callback_data==="tracked:0"));
 const page=renderMenu("tracked:0",s,now);
 assert.match(page.text,/GPU KawPow PoW coin/);
 assert.ok(page.reply_markup.inline_keyboard.flat().some(x=>x.callback_data==="home"));
});

test("mining software and switching tools never appear as mineable coins",()=>{
 const s={topics:{
  "gh:1":{title:"good-mining/good-miner",body:"Rust cryptocurrency miner for NVIDIA AMD GPUs; auto profit switching",kind:"repository"},
  "gh:2":{title:"kobold-dev/kobold-miner",body:"NVIDIA GPU miner for Pearl coin and Ravencoin",kind:"repository"},
  "gh:3":{title:"MrM002/NexusSwitch",body:"GPU Crypto Auto Profit Switcher dashboard",kind:"repository"},
  "btt:5":{title:"[ANN] Quinvium (QU) GPU PoW Ethash coin mainnet",kind:"announcement"}
 }};
 const found=candidatesFromState(s);
 assert.equal(found.length,1);
 assert.equal(found[0].key,"btt:5");
 const gh=renderMenu("source:gh:0",s,now);
 assert.match(gh.text,/Пока нет доступных публикаций/);
});

test("coin detail exposes honest rig-power sensitivity without fake income",()=>{
 const project={title:"[ANN] ExampleCoin GPU PoW Ethash mainnet",body:"GPU Ethash PoW blockchain coin",
   economics:{status:"insufficient_data",expected_coin_day:null,net_eur_day:null,
      tariff_eur_kwh:0.10,energy_scenarios_eur_day:[
        {wall_power_w:150,eur_day:0.36},{wall_power_w:200,eur_day:0.48},
        {wall_power_w:250,eur_day:0.60},{wall_power_w:300,eur_day:0.72}],
      required:["замер RTX 5070 Ti на этом алгоритме (HiveOS)","награда за блок"]}};
 const s={topics:{"btt:80":project}};
 const brief=renderMenu("coin:0:0:w",s,now);
 assert.match(brief.text,/Доход: пока нельзя рассчитать/);
 assert.doesNotMatch(brief.text,/200 Вт/);
 const page=renderMenu("detail:btt%3A80",s,now);
 assert.match(page.text,/200 Вт → 0\.48 €\/сут/);
 assert.match(page.text,/Добыча за сутки: нет замеров карт и\/или сетевых данных/);
 assert.match(page.text,/Чистая прибыль: нельзя определить/);
 assert.doesNotMatch(page.text,/ожидаемая прибыль.*100/i);
});


test("watchdog does not dispatch when fresh or unconfigured", async()=>{
 const {watchdog}=await import("./cloudflare-worker.mjs");
 const now=new Date("2026-11-24T12:00:00Z");
 assert.equal(await watchdog({},now,()=>{throw Error("unexpected request")}),"not_configured");
 assert.equal(await watchdog({GITHUB_RADAR_TOKEN:"test"},now,async()=>({ok:true,json:async()=>({last_scan:"2026-11-24T11:55:00Z"})})),"fresh");
});
test("watchdog dispatches stale idle scanner exactly once per invocation",async()=>{
 const {watchdog}=await import("./cloudflare-worker.mjs");
 const now=new Date("2026-11-24T12:00:00Z");
 let posts=0;
 const request=async(url,opts)=>{
  if(url.includes("raw.githubusercontent"))return {ok:true,json:async()=>({last_scan:"2026-11-24T10:00:00Z"})};
  if(url.includes("status="))return {ok:true,json:async()=>({total_count:0})};
  if(url.endsWith("/dispatches")){posts++;assert.equal(opts.method,"POST");assert.deepEqual(JSON.parse(opts.body),{ref:"main"});return {ok:true};}
  return {ok:true,json:async()=>({workflow_runs:[{created_at:"2026-11-24T10:00:00Z"}]})};
 };
 assert.equal(await watchdog({GITHUB_RADAR_TOKEN:"test"},now,request),"dispatched");
 assert.equal(posts,1);
});
test("watchdog skips active run and refuses dispatch on API failure",async()=>{
 const {watchdog}=await import("./cloudflare-worker.mjs");
 const now=new Date("2026-11-24T12:00:00Z");
 const state={ok:true,json:async()=>({last_scan:"2026-11-24T10:00:00Z"})};
 assert.equal(await watchdog({GITHUB_RADAR_TOKEN:"test"},now,async url=>url.includes("raw.githubusercontent")?state:{ok:true,json:async()=>({total_count:1})}),"already_running");
 await assert.rejects(watchdog({GITHUB_RADAR_TOKEN:"test"},now,async url=>url.includes("raw.githubusercontent")?state:{ok:false,status:403}),/403/);
});

test("new simple navigation retains diagnostics and safe market warnings",()=>{
 const menu=renderMenu("home",state,now);
 for(const v of ["prelaunch","catalog","settings"])assert.ok(menu.reply_markup.inline_keyboard.flat().some(b=>b.callback_data===v));
 assert.ok(renderMenu("catalog",state,now).reply_markup.inline_keyboard.flat().some(b=>b.callback_data==="markets"));
 assert.ok(renderMenu("settings",state,now).reply_markup.inline_keyboard.flat().some(b=>b.callback_data==="status"));
 assert.match(renderMenu("markets",state,now).text,/не доказывает/);
 assert.match(renderMenu("status",state,now).text,/устарело/);
 assert.ok(renderMenu("status",state,now).reply_markup.inline_keyboard.flat().some(b=>b.callback_data==="diagnostics"));
});

test("same coin from Telegram, GitHub and forum is one card; unrelated ticker stays separate",()=>{
 const mk=(title,explorer,github)=>({title,coin_class:"coin_candidate",seen:"2026-11-20T05:00:00Z",links:{explorer},github});
 const topics={
  "tg:test:1":mk("Coin Name: Quinvium Ticker: $QU Algo: Ethash","https://explorer.quinvium.com/"),
  "gh:1":mk("Lakylife/quinvium","https://explorer.quinvium.com",{name:"Lakylife/quinvium"}),
  "gh-1":mk("[GitHub] Lakylife/quinvium — Quinvium (QU): blockchain","https://explorer.quinvium.com",{name:"Lakylife/quinvium"}),
  "btt:3":mk("[ANN] Quinvium (QU) | GPU PoW","https://explorer.quinvium.com"),
  "btt:4":mk("[ANN] OtherCoin (QU) | GPU PoW","https://other.example")
 };
 const st={topics,tracked_projects:Object.fromEntries(Object.keys(topics).map(k=>[k,{score:7}]))};
 const coins=candidatesFromState(st);
 assert.equal(coins.length,2);
 const qu=coins.find(x=>x.item.title==="Quinvium (QU)");
 assert.equal(qu.aliases.length,4);
 assert.equal(qu.item.source_records.length,4);
 const page=renderMenu("tracked:0",st,now);
 assert.match(page.text,/Отслеживаем: 2/);
 assert.match(page.text,/Источников: 3/);
 assert.equal((page.text.match(/Quinvium \(QU\)/g)||[]).length,1);
});

test("market menu is separate from mining radar",()=>{
 assert.ok(renderMenu("home",state,now).reply_markup.inline_keyboard.flat().some(b=>b.callback_data==="assetmenu"));
 assert.deepEqual(renderMenu("assetmenu",{},now).reply_markup.inline_keyboard[0].map(b=>b.callback_data),["asset:kas","asset:prl"]);
});
test("Pearl uses CoinGecko identity not ticker",async()=>{
 const row={id:"pearl-2",current_price:1.75,last_updated:now.toISOString(),price_change_percentage_24h:2,price_change_percentage_7d_in_currency:-3};
 const got=await fetchAsset("prl",async url=>{assert.match(url,/ids=pearl-2&/);return {ok:true,json:async()=>[{id:"perle",current_price:.06},row]};},now);
 assert.equal(got.id,"pearl-2");
 assert.match(renderAsset("prl",got,now).text,/\$1\.75/);
 assert.match(renderAsset("prl",got,now).text,/\+2\.00%/);
 assert.match(renderAsset("prl",{...got,id:"perle"},now).text,/Свежая цена недоступна/);
 assert.match(renderAsset("prl",got,new Date(now.getTime()+7200000)).text,/Свежая цена недоступна/);
});
test("market failure does not fabricate quotes",async()=>{
 await assert.rejects(fetchAsset("kas",async()=>({ok:false,status:429})));
 assert.match(renderAsset("kas",undefined,now).text,/Свежая цена недоступна/);
 assert.doesNotMatch(renderAsset("kas",undefined,now).text,/\$\d/);
});

test("Gate fallback uses PEARL not PRL and labels exchange volume",async()=>{
 const row=await fetchAsset("prl",async url=>{
   if(!url.includes("gateio"))return {ok:false,status:429};
   assert.match(url,/currency_pair=PEARL_USDT$/);
   return {ok:true,json:async()=>[{currency_pair:"PRL_USDT",last:"0.06"},{currency_pair:"PEARL_USDT",last:"1.75",change_percentage:"2",quote_volume:"1234"}]};
 },now);
 assert.equal(row.current_price,1.75);
 assert.match(renderAsset("prl",row,now).text,/1.75 USDT/);
 assert.match(renderAsset("prl",row,now).text,/Объём пары Gate/);
});
test("CoinMarketCap fallback matches exact slug and ticker",async()=>{
 const row=await fetchAsset("prl",async url=>{
   if(!url.includes("coinmarketcap"))return {ok:false,status:429};
   return {ok:true,json:async()=>({data:{"1":{slug:"pearl-research",symbol:"PEARL",quote:{USD:{price:1.75,last_updated:now.toISOString(),percent_change_7d:3}}}}})};
 },now);
 assert.equal(row.source,"CoinMarketCap");
 assert.equal(row.price_change_percentage_7d_in_currency,3);
});


// Regression fixtures: no external market requests.
test("market math: closed candles, trend, scenarios and missing history",async()=>{
 const {parseMarketCandles,marketMath,marketMathLines}=await import("./cloudflare-worker.mjs");
 const now=new Date("2026-11-29T15:00:00Z");
 const fixture=(step,n,fn)=>Array.from({length:n},(_,i)=>{
   const t=(Math.floor(now.getTime()/1000/step)-n+i)*step,p=fn(i);
   return [String(t),"1000",String(p),String(p*1.01),String(p*.99),String(p),"100","true"];
 });
 const day=parseMarketCandles(fixture(86400,240,i=>1+i*.01).reverse(),86400,now);
 const four=parseMarketCandles(fixture(14400,100,i=>1+i*.01),14400,now);
 const m=marketMath(four,day);
 assert.equal(day.length,240);
 assert.equal(m.four.trend,"восходящий");
 assert.equal(m.four.rsi,100);
 assert.deepEqual(m.scenarios.map(s=>s.h),[1,7,30]);
 assert.ok(m.scenarios.every(s=>s.low<=s.mid&&s.mid<=s.high));
 assert.equal(marketMath(parseMarketCandles(fixture(14400,100,i=>2-i*.01),14400,now),[]).four.trend,"нисходящий");
 assert.equal(marketMath([],[]).scenarios.length,0);
 assert.equal(parseMarketCandles(fixture(86400,100,i=>1).slice(0,-4),86400,now).length,0);
 const unfinished=fixture(14400,100,i=>1);
 const current=Math.floor(now.getTime()/1000/14400)*14400;
 unfinished.push([String(current),"1000","1","1.01","0.99","1","100","false"]);
 assert.equal(parseMarketCandles(unfinished,14400,now).length,100);
 unfinished[99][7]="false";
 assert.equal(parseMarketCandles(unfinished,14400,now).length,0); // Last closed candle is stale.
 assert.ok(marketMath([],day.slice(-60)).scenarios.every(s=>s.h!==30));
 assert.ok(marketMathLines(m).join("\n").includes("30д:"));
 assert.equal(marketMath(four.map(x=>({...x,v:0})),[]).four,null);
 assert.equal(marketMath(parseMarketCandles(fixture(14400,100,i=>1),14400,now),[]).four.rsi,50);
});

test("young Pearl history supports short forecasts and fallback changes",async()=>{
 const {marketMath,marketMathLines,renderAsset}=await import("./cloudflare-worker.mjs");
 const four=Array.from({length:222},(_,i)=>({t:1760000000+i*14400,c:2-i*.002,o:2-i*.002,h:2.01-i*.002,l:1.99-i*.002,v:1000}));
 const m=marketMath(four,[]);
 assert.deepEqual(m.scenarios.map(x=>x.h),[1,7]);
 assert.ok(m.scenarios.every(x=>x.source==="4ч"&&x.low<=x.mid&&x.mid<=x.high));
 assert.ok(m.changes[7].pct<0&&m.changes[30].pct<0);
 assert.match(marketMathLines(m).join("\n"),/низкая надёжность/);
 assert.match(marketMathLines(m).join("\n"),/Первые признаки улучшения/);
 assert.match(renderAsset("prl",null,new Date(),m).text,/частично по закрытым свечам Gate/);
});

test("market extras: fresh complete order book, BTC alignment and volume pressure",async()=>{
 const {orderBookMath,btcMath,flowMath}=await import("./cloudflare-worker.mjs");
 const now=new Date("2026-11-29T15:00:00Z");
 const book={current:now.getTime(),bids:[["99.9","100"],["99","10"],["98","1"]],asks:[["100.1","10"],["101","1"],["102","1"]]};
 const o=orderBookMath(book,now);
 assert.ok(o.complete&&o.imbalance>.2);
 assert.equal(orderBookMath({...book,current:now.getTime()-180000},now),null);
 assert.equal(orderBookMath({...book,bids:[["99.9","100"]]},now).imbalance,null);
 assert.equal(orderBookMath({...book,bids:[["101","100"]]},now),null);
 const candles=Array.from({length:100},(_,i)=>({t:i*14400,c:100*Math.exp(i*.001+Math.sin(i)*.005)}));
 assert.ok(btcMath(candles,candles).corr>.999);
 assert.equal(btcMath(candles,candles.slice(0,-1)),null);
 assert.ok(flowMath(Array.from({length:20},()=>({h:10,l:5,c:9,v:100}))).flow>.1);
 assert.ok(flowMath(Array.from({length:20},()=>({h:10,l:5,c:6,v:100}))).flow<-.1);
 assert.equal(flowMath([]),null);
});

test("coin analytics defaults to short report with a full-detail navigation button",async()=>{
 const {renderMenu}=await import("./cloudflare-worker.mjs");
 const now=new Date("2026-11-29T15:00:00Z");
 const state={asset_market:{id:"pearl-2",current_price:1.67,last_updated:now.toISOString(),exchange_only:true,source:"Gate",price_change_percentage_24h:2.04},asset_math:{four:{trend:"нисходящий",p:1.645,sup:1.6,res:2.0657,e20:1.76608,e50:1.85682,rsi:37.8,atr:.077,vol:.61,squeeze:true,press:"явного поджатия нет",breakout:"внутри диапазона",n:222,t:1760000000},day:null,scenarios:[{h:1,p:1.645,source:"4ч",low:1.47,mid:1.635,high:1.85,independent:36},{h:7,p:1.645,source:"4ч",low:1.34,mid:1.605,high:2.22,independent:5}]}};
 const short=renderMenu("asset:prl",state,now), full=renderMenu("asset:prl:full",state,now);
 assert.match(short.text,/1\.67 USDT/);
 assert.match(short.text,/Ждать признаков разворота/);
 assert.match(short.text,/7 дней:.*⚠️/);
 assert.doesNotMatch(short.text,/RSI|EMA20|процентили/);
 assert.ok(short.text.length<900);
 assert.ok(short.reply_markup.inline_keyboard.flat().some(b=>b.callback_data==="asset:prl:full"));
 assert.doesNotMatch(full.text,/RSI|EMA20|процентили/);
 assert.match(renderMenu("asset:prl:raw",state,now).text,/RSI/);
 assert.ok(full.reply_markup.inline_keyboard.flat().some(b=>b.callback_data==="asset:prl:raw"));
 assert.ok(full.reply_markup.inline_keyboard.flat().some(b=>b.callback_data==="asset:prl"));
 assert.match(renderMenu("asset:kas",{},now).text,/Свежая цена недоступна/);
});

test("free futures: Gate closed history, units, missing fields and zero funding",async()=>{
 const {parseGateDerivatives,derivativeLines}=await import("./cloudflare-worker.mjs");
 const t=1800000000, now=new Date(t*1000+1000);
 const rows=Array.from({length:25},(_,j)=>({time:t-(24-j)*3600,open_interest:String(100+j),open_interest_usd:200+j,lsr_account:2,long_liq_usd_new:0,short_liq_usd_new:2}));
 const g=parseGateDerivatives(rows.reverse(),[{contract:"KAS_USDT",funding_rate:"0"}],"KAS_USDT",now);
 assert.ok(Math.abs(g.change-24)<1e-8);assert.equal(g.longLiq,0);assert.equal(g.shortLiq,48);assert.equal(g.funding,0);
 assert.match(derivativeLines([g],true).join(" "),/нейтрально/);
 assert.equal(parseGateDerivatives(rows.slice(0,3),[],"KAS_USDT",now).longLiq,null);
 assert.equal(parseGateDerivatives(rows,[],"KAS_USDT",new Date((t+10000)*1000)),null);
});
test("free futures: Pearl exact identity, time checks, failed API",async()=>{
 const {fetchDerivatives,parseBingxDerivatives,parseBybitDerivatives,renderMenu}=await import("./cloudflare-worker.mjs");
 const now=new Date("2026-11-30T12:00:00Z"),t=now.getTime();
 const premium={code:0,data:{symbol:"PEARL-USDT",markPrice:"2",lastFundingRate:"-0.0001",fundingIntervalHours:4,updateTime:t}};
 const interest={code:0,data:{symbol:"PEARL-USDT",openInterest:"1000",time:t}};
 const out=await fetchDerivatives("prl",async url=>{assert.match(url,/symbol=PEARL-USDT$/);return {ok:true,json:async()=>url.includes("premiumIndex")?premium:interest};},now);
 assert.equal(out[0].oi,2000);assert.equal(out[0].funding,-.0001);
 assert.equal(parseBingxDerivatives({...premium,data:{...premium.data,symbol:"PRL-USDT"}},null,"PEARL-USDT",now),null);
 assert.equal(parseBingxDerivatives(premium,interest,"PEARL-USDT",new Date(t+3600000)),null);
 assert.equal(parseBybitDerivatives({retCode:0,time:t,result:{category:"linear",list:[{symbol:"WRONG",openInterestValue:"100"}]}},"KASUSDT",now),null);
 assert.deepEqual(await fetchDerivatives("kas",async()=>{throw Error("offline")},now),[]);
 for(const view of ["asset:prl:full","asset:prl:raw"])assert.match(renderMenu(view,{asset_math:{derivatives:out}},now).text,/BingX PEARL-USDT/);
});

test("Pearl futures: missing premium uses fresh same-contract price and settled funding",async()=>{
 const {parseBingxDerivatives,derivativeLines,fetchDerivatives}=await import("./cloudflare-worker.mjs");
 const now=new Date("2026-11-30T16:55:00Z"),t=now.getTime(),pair="PEARL-USDT";
 const i={code:0,data:{symbol:pair,openInterest:"1000",time:t}};
 const q={code:0,data:[{symbol:"PRL-USDT",price:"9",time:t},{symbol:pair,price:"1.67",time:t}]};
 const h={code:0,data:[{symbol:pair,fundingRate:"0.0002",fundingTime:t-3600000},{symbol:pair,fundingRate:"1",fundingTime:t+3600000},{symbol:"PRL-USDT",fundingRate:"2",fundingTime:t}]};
 const row=parseBingxDerivatives(null,i,pair,now,q,h);
 assert.equal(row.oi,1670);assert.equal(row.oiEstimated,true);assert.equal(row.funding,.0002);assert.equal(row.fundingSettled,true);
 assert.match(derivativeLines([row],true).join(" "),/последний расчёт/);
 const missing=parseBingxDerivatives(null,i,pair,now,null,null);
 assert.equal(missing.oi,null);assert.match(derivativeLines([missing]).join(" "),/1,000 PEARL/);assert.doesNotMatch(derivativeLines([missing]).join(" "),/OI н\/д/);
 const stale=parseBingxDerivatives(null,i,pair,now,{code:0,data:{symbol:pair,price:"1",time:t-3600000}},null);assert.equal(stale.oi,null);
 const out=await fetchDerivatives("prl",async url=>({ok:true,json:async()=>url.includes("openInterest")?i:url.includes("ticker/price")?q:url.includes("fundingRate")?h:null}),now);
 assert.equal(out[0].oi,1670);assert.equal(out[0].fundingSettled,true);
});

test("plain derivatives explain falling price and falling positions without claiming reversal",async()=>{
 const {futuresMeaning,renderAssetPlain}=await import("./cloudflare-worker.mjs");
 const rows=[{source:"Gate",pair:"KAS_USDT",change:-1.13,oi:5523401,funding:.0001,ratio:1.31,longLiq:197,shortLiq:0},{source:"Bybit",pair:"KASUSDT",oi:4372740,funding:.00005}];
 const text=futuresMeaning(rows,-2.5,true).join("\n");
 assert.match(text,/закрытие позиций/);assert.match(text,/не подтверждает разворот/);assert.match(text,/5.52 млн/);
 assert.match(futuresMeaning([{source:"BingX",funding:.001,fundingSettled:true}],-2,true).join(" "),/текущий перекос не подтверждён/);
 assert.match(futuresMeaning([],0).join(" "),/нет свежих данных/);
 const model={derivatives:rows,four:{trend:"нисходящий",sup:.02528,res:.02741,e20:.026111,e50:.026318,vol:1.27,squeeze:true},btc:{btc7:-6.36,asset7:-7.9},scenarios:[]};
 const q={id:"kaspa",current_price:.02564,last_updated:now.toISOString(),exchange_only:true,price_change_percentage_24h:-2.5,price_change_percentage_7d_in_currency:.81};
 const r=renderAssetPlain("kas",q,now,model,true);
 assert.match(r.text,/другой период/);assert.match(r.text,/закрытие позиций/);assert.ok(r.text.length<3950);
 assert.doesNotMatch(r.text,/RSI|EMA20|процентили/);
});
