'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {createOfficeServer}=require('../scripts/dev-server.cjs');

const state={
 bot_status:{name:'SolQuant',is_running:true,paper_trading:true,rpc_url:'secret-rpc',wallet:'secret-wallet'},
 portfolio:{realized_profit_sol:1.25,unrealized_sol:-0.25,balance_sol:4.5,total_portfolio_sol:5,win_rate_pct:75,open_positions_count:2,total_trades_count:8},
 safeguard_decisions:[{timestamp:'2026-10-12T00:00:00Z',action:'skip',subject:'POOL1',reason_codes:['stale_price'],secret:'hidden'}]
};

async function fixture(t,fetchImpl){
 const {server,relay,office}=createOfficeServer({cryptoOptions:{port:12803,fetchImpl}});
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 t.after(async()=>{server.closeAllConnections();await new Promise(resolve=>server.close(resolve));await office.close();await relay.close();});
 return 'http://127.0.0.1:'+server.address().port;
}

test('Crypto summary exposes only paper metrics and decisions from the bot state',async t=>{
 const calls=[];
 const origin=await fixture(t,async(url)=>{calls.push(new URL(url).pathname);return new Response(JSON.stringify(state),{status:200,headers:{'content-type':'application/json'}});});
 const response=await fetch(origin+'/api/crypto/summary');
 assert.equal(response.status,200);
 assert.deepEqual(calls,['/api/state']);
 const body=await response.json();
 assert.deepEqual(body,{available:true,mode:'paper',botRunning:true,portfolio:{realizedSol:1.25,unrealizedSol:-0.25,totalPnlSol:1,winRatePct:75,openPositions:2,totalTrades:8},safeguards:[{timestamp:'2026-10-12T00:00:00Z',action:'skip',subject:'POOL1',reasonCodes:['stale_price']}]});
 assert.doesNotMatch(JSON.stringify(body),/secret-rpc|secret-wallet|hidden/);
});

test('Crypto summary fails closed when the bot is offline or not in paper mode',async t=>{
 let stateReply={...state,bot_status:{...state.bot_status,is_running:false}};
 const origin=await fixture(t,async()=>new Response(JSON.stringify(stateReply),{status:200}));
 let response=await fetch(origin+'/api/crypto/summary');
 assert.equal(response.status,503);
 assert.equal((await response.json()).available,false);
 stateReply={...state,bot_status:{...state.bot_status,paper_trading:false}};
 response=await fetch(origin+'/api/crypto/summary');
 assert.equal(response.status,503);
 assert.equal((await response.json()).available,false);
});

test('Office Full view proxies the bot under one same-origin route and rewrites API calls',async t=>{
 const calls=[];
 const origin=await fixture(t,async(url,init)=>{calls.push({url:new URL(url),method:init?.method||'GET'});if(new URL(url).pathname==='/api/state')return new Response(JSON.stringify(state),{status:200,headers:{'content-type':'application/json'}});return new Response('<!doctype html><html><head><title>Bot</title></head><body><script>fetch(\'/api/state\');</script><a href="/demo">Demo</a></body></html>',{status:200,headers:{'content-type':'text/html; charset=utf-8'}});});
 const response=await fetch(origin+'/crypto/');
 assert.equal(response.status,200);
 assert.equal(response.headers.get('x-frame-options'),'SAMEORIGIN');
 const body=await response.text();
 assert.match(body,/const target='\/crypto'\+source/);
 assert.match(body,/X-DATS-CSRF/);
 assert.match(body,/href="\/crypto\/demo"/);
 assert.equal(calls[0].url.pathname,'/api/state');
 assert.equal(calls[1].url.origin,'http://127.0.0.1:12803');
 assert.equal(calls[1].url.pathname,'/');
});

test('Crypto Full view fails closed outside active paper mode and blocks real-wallet routes',async t=>{
 let current={...state,bot_status:{...state.bot_status,paper_trading:false}};
 const origin=await fixture(t,async url=>new URL(url).pathname==='/api/state'?new Response(JSON.stringify(current),{status:200}):new Response('<html>private page</html>',{status:200,headers:{'content-type':'text/html'}}));
 let response=await fetch(origin+'/crypto/');
 assert.equal(response.status,503);
 assert.equal(await response.text(),JSON.stringify({available:false,error:'Bot Crypto tidak tersedia dalam mode paper.'}));
 current={...state};
 response=await fetch(origin+'/crypto/api/real/state');
 assert.equal(response.status,403);
 response=await fetch(origin+'/crypto/real');
 assert.equal(response.status,403);
});

test('Crypto Full view removes RPC credentials from browser state',async t=>{
 const origin=await fixture(t,async()=>new Response(JSON.stringify(state),{status:200,headers:{'content-type':'application/json'}}));
 const response=await fetch(origin+'/crypto/api/state');
 assert.equal(response.status,200);
 const body=await response.json();
 assert.equal(body.bot_status.rpc_url,undefined);
 assert.equal(body.bot_status.wallet,undefined);
 assert.equal(body.connected_wallet,undefined);
});

test('Crypto relay blocks wallet, deposit, copy-trade and arbitrary skill mutations',async t=>{
 const calls=[];
 const origin=await fixture(t,async(url,init)=>{calls.push({path:new URL(url).pathname,method:init?.method||'GET'});return new Response(JSON.stringify(state),{status:200,headers:{'content-type':'application/json'}});});
 for(const path of ['/api/connect_wallet','/api/deposit','/api/gmgn/execute','/api/inspector_traders/wallet/copy_trade']){
  const response=await fetch(origin+'/crypto'+path,{method:'POST',body:'{}'});
  assert.equal(response.status,403,path);
 }
 assert.deepEqual(calls,[],'blocked actions must not reach the bot');
 const allowed=await fetch(origin+'/crypto/api/buy',{method:'POST',body:'{}'});
 assert.equal(allowed.status,200,'paper-only order endpoint remains available in paper mode');
});

test('Crypto proxy rejects unsupported methods and maps upstream failure to unavailable',async t=>{
 const origin=await fixture(t,async()=>{throw Error('connection refused');});
 let response=await fetch(origin+'/crypto/api/state',{method:'PUT'});
 assert.equal(response.status,405);
 response=await fetch(origin+'/api/crypto/summary');
 assert.equal(response.status,503);
 assert.equal((await response.json()).available,false);
});
