import test from 'node:test';
import assert from 'node:assert/strict';
import {pearlOwner,pearlSnapshot,pearlIngest,pearlReply} from './pearl-radar-bridge.mjs';
const now=1000, secret='a'.repeat(64);
const snapshot={mode:'SHADOW',live:false,switching_allowed:false,signal:'POOL',timestamp:now,local_pool_ok:true,remaining_shadow_atoms:2500000,estimated_daily_atoms:380000000,probability_30m:0.000036,history_samples:3,indicative_window_seconds:0};
function env(){let x=null;return {TELEGRAM_CHAT_ID:'123',PEARL_PUSH_SECRET:secret,PEARL_STATUS:{async get(){return x},async put(k,v){x=JSON.parse(v)}}};}
function req(x=snapshot,key=secret){return new Request('https://example.org/pearl/status',{method:'POST',headers:{'X-Pearl-Secret':key},body:JSON.stringify(x)});}
test('only owner in private chat',()=>{assert(pearlOwner(env(),123,123,'private'));assert(!pearlOwner(env(),456,456,'private'));assert(!pearlOwner(env(),123,456,'private'));assert(!pearlOwner(env(),123,123,'group'));});
test('snapshot strips unknown data and rejects live or stale',()=>{assert.equal(pearlSnapshot({...snapshot,secret:'private'},now).secret,undefined);for(const change of [{live:true},{timestamp:now+1},{timestamp:now-241},{remaining_shadow_atoms:-1},{signal:'SOLO'}])assert.equal(pearlSnapshot({...snapshot,...change},now),null);});
test('authenticated ingest and stale display',async()=>{const e=env();assert.equal((await pearlIngest(req(),e,now)).status,200);assert.match((await pearlReply(e,now+1)).text,/0.02500000 PRL/);assert.match((await pearlReply(e,now+601)).text,/Свежих данных рига нет/);});
test('wrong secret and invalid payload cannot write',async()=>{const e=env();assert.equal((await pearlIngest(req(snapshot,'b'.repeat(64)),e,now)).status,403);assert.equal((await pearlIngest(req({...snapshot,live:true}),e,now)).status,400);assert.equal(await e.PEARL_STATUS.get(),null);});
test('large payload and replay',async()=>{const e=env();assert.equal((await pearlIngest(req({...snapshot,extra:'x'.repeat(3000)}),e,now)).status,413);await pearlIngest(req(),e,now);await pearlIngest(req({...snapshot,remaining_shadow_atoms:1}),e,now);assert.equal((await e.PEARL_STATUS.get()).remaining_shadow_atoms,2500000);});
