// Private read-only status channel; never issues mining commands.
const PEARL_KEY = 'pearl-status-v1';
export function pearlOwner(env, chat, sender, kind) {
  const owner = String(env.TELEGRAM_CHAT_ID || '');
  return /^[1-9]\d{0,15}$/.test(owner) && kind === 'private' && String(chat) === owner && String(sender) === owner;
}
function secretOK(a,b) {
  if (typeof a !== 'string' || typeof b !== 'string' || !/^[a-f0-9]{64}$/.test(a) || !/^[a-f0-9]{64}$/.test(b)) return false;
  let diff=0; for(let i=0;i<64;i++) diff|=a.charCodeAt(i)^b.charCodeAt(i); return diff===0;
}
export function pearlSnapshot(x, now) {
  if (!x || typeof x !== 'object' || Array.isArray(x) || x.live !== false || x.switching_allowed !== false || x.mode !== 'SHADOW' || x.signal !== 'POOL' || !Number.isSafeInteger(x.timestamp) || now-x.timestamp<0 || now-x.timestamp>240 || typeof x.local_pool_ok !== 'boolean') return null;
  const out={mode:'SHADOW',live:false,switching_allowed:false,signal:'POOL',timestamp:x.timestamp,local_pool_ok:x.local_pool_ok};
  for(const key of ['remaining_shadow_atoms','estimated_daily_atoms','indicative_window_seconds','history_samples']) {
    if(x[key]===null || x[key]===undefined) out[key]=null;
    else if(Number.isSafeInteger(x[key]) && x[key]>=0) out[key]=x[key]; else return null;
  }
  if(out.indicative_window_seconds!==null && out.indicative_window_seconds>7200) return null;
  const p=x.probability_30m;
  if(p==null) out.probability_30m=null; else if(typeof p==='number' && Number.isFinite(p) && p>=0 && p<=1) out.probability_30m=p; else return null;
  return out;
}
export async function pearlIngest(request,env,now=Math.floor(Date.now()/1000)) {
  const respond=(s,status)=>new Response(s,{status,headers:{'Cache-Control':'no-store'}});
  if(request.method!=='POST') return respond('Method not allowed',405);
  if(!env.PEARL_STATUS || !env.PEARL_PUSH_SECRET) return respond('Not configured',503);
  if(!secretOK(request.headers.get('X-Pearl-Secret'),env.PEARL_PUSH_SECRET)) return respond('Forbidden',403);
  try {
    const reader=request.body.getReader(); const chunks=[]; let size=0;
    for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>2048){await reader.cancel();return respond('Too large',413);}chunks.push(value);}
    const data=new Uint8Array(size);let offset=0;for(const chunk of chunks){data.set(chunk,offset);offset+=chunk.byteLength;}
    const snapshot=pearlSnapshot(JSON.parse(new TextDecoder().decode(data)),now);
    if(!snapshot)return respond('Invalid snapshot',400);
    const old=await env.PEARL_STATUS.get(PEARL_KEY,'json');
    if(old && old.timestamp>=snapshot.timestamp)return respond('Duplicate or older',200);
    await env.PEARL_STATUS.put(PEARL_KEY,JSON.stringify(snapshot),{expirationTtl:900});
    return respond('OK',200);
  }catch{return respond('Unavailable or invalid',400);}
}
export async function pearlReply(env, now=Math.floor(Date.now()/1000)) {
  const rows=[[{text:'🔄 Обновить',callback_data:'pearl'},{text:'🏠 Меню',callback_data:'home'}]];
  let x=null;
  try {const raw=await env.PEARL_STATUS?.get(PEARL_KEY,'json'); if(raw && Number.isSafeInteger(raw.timestamp) && now-raw.timestamp>=0 && now-raw.timestamp<=600) x=pearlSnapshot(raw,raw.timestamp);}catch{}
  let text='💎 PEARL HUNTER | SHADOW\nАвтоматический SOLO не разрешён.';
  if(!x)text+='\nСвежих данных рига нет. Проверь связь HiveOS.';
  else {
    const prl=v=>v===null?'нет данных':(v/1e8).toFixed(8)+' PRL';
    text+='\n\n'+(x.local_pool_ok?'🟢 Peryn подтверждён':'⚠️ Peryn не подтверждён')+'\nВозраст: '+(now-x.timestamp)+' сек.'+'\nДоход/сут: '+prl(x.estimated_daily_atoms)+'\nВиртуальный резерв: '+prl(x.remaining_shadow_atoms)+'\nОкно (справочно): '+(x.indicative_window_seconds===null?'нет данных':Math.floor(x.indicative_window_seconds/60)+' мин.')+'\nШанс блока за 30 мин. (оценка): '+(x.probability_30m===null?'нет данных':(100*x.probability_30m).toFixed(5)+'%')+'\nИстория: '+(x.history_samples??'нет данных');
  }
  return {text,reply_markup:{inline_keyboard:rows}};
}
