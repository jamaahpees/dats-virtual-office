'use strict';

const BASE_PATH='/crypto';
const SUMMARY_PATH='/api/crypto/summary';
const MAX_REQUEST_BYTES=1024*1024;
const MAX_RESPONSE_BYTES=12*1024*1024;
const PAPER_POST_ROUTES=new Set([
 '/api/scan','/api/toggle_auto','/api/buy','/api/sell_partial',
 '/api/rebalance_lp','/api/execute_arb'
]);

function json(res,status,body){
 if(res.writableEnded||res.destroyed)return;
 const data=Buffer.from(JSON.stringify(body));
 res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Content-Length':data.length,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});
 res.end(data);
}

function failure(status=503){return {available:false,error:status===503?'Bot Crypto tidak tersedia dalam mode paper.':'Permintaan Crypto tidak dapat diproses.'};}

function isPaperPostRoute(pathname){
 return PAPER_POST_ROUTES.has(pathname)||/^\/api\/token\/[A-Za-z0-9_-]+\/auto_trade$/.test(pathname);
}

function redactState(state){
 if(state?.bot_status&&typeof state.bot_status==='object'){
  delete state.bot_status.rpc_url;
  delete state.bot_status.wallet;
 }
 delete state.connected_wallet;
 return state;
}

async function readRequest(req){
 const declared=Number(req.headers['content-length']||0);
 if(Number.isFinite(declared)&&declared>MAX_REQUEST_BYTES)throw Object.assign(Error('Request too large'),{status:413});
 const chunks=[];let size=0;
 for await(const chunk of req){size+=chunk.length;if(size>MAX_REQUEST_BYTES)throw Object.assign(Error('Request too large'),{status:413});chunks.push(chunk);}
 return Buffer.concat(chunks);
}

async function readResponse(response){
 const declared=Number(response.headers.get('content-length')||0);
 if(Number.isFinite(declared)&&declared>MAX_RESPONSE_BYTES)throw Error('Response too large');
 if(!response.body)return Buffer.alloc(0);
 const chunks=[];let size=0;
 for await(const chunk of response.body){const part=Buffer.from(chunk);size+=part.length;if(size>MAX_RESPONSE_BYTES)throw Error('Response too large');chunks.push(part);}
 return Buffer.concat(chunks);
}

function cryptoBridge(){
 return `<script>(function(){
  const nativeFetch=window.fetch.bind(window);
  window.fetch=function(input,init){
   const source=typeof input==='string'?input:input&&input.url;
   if(typeof source!=='string'||!source.startsWith('/api/'))return nativeFetch(input,init);
   const options={...(init||{}),credentials:'same-origin'};
   const target='/crypto'+source;
   const method=String(options.method||'GET').toUpperCase();
   if(method==='GET'||method==='HEAD')return nativeFetch(target,options);
   return nativeFetch('/api/auth/session',{credentials:'same-origin',cache:'no-store'}).then(function(session){
    return session.json().then(function(data){
     const headers=new Headers(options.headers||{});
     if(typeof data.csrf==='string'&&data.csrf)headers.set('X-DATS-CSRF',data.csrf);
     options.headers=headers;
     return nativeFetch(target,options);
    });
   });
  };
 })();</script>`;
}

function rewriteHtml(html){
 const bridged=String(html).replace(/<head([^>]*)>/i,match=>match+cryptoBridge());
 return bridged.replace(/((?:href|src)\s*=\s*["'])\/(?!\/|crypto(?:\/|["']))/gi,'$1/crypto/');
}

function createCryptoRelay(options={}){
 const port=Number(options.port??process.env.DATS_CRYPTO_PORT??12803);
 if(!Number.isInteger(port)||port<1||port>65535)throw Error('DATS_CRYPTO_PORT tidak valid.');
 const fetchImpl=options.fetchImpl||globalThis.fetch;
 if(typeof fetchImpl!=='function')throw Error('Fetch backend Crypto tidak tersedia.');
 const base=`http://127.0.0.1:${port}`;

 async function upstream(pathname,search='',init={}){
  const target=new URL(pathname,base);target.search=search;
  const response=await fetchImpl(target.toString(),{...init,signal:init.signal||AbortSignal.timeout(5000),redirect:'manual'});
  return response;
 }

 async function summary(res){
  try{
   const response=await upstream('/api/state');
   if(!response.ok)throw Error('Bot unavailable');
   const state=await response.json();
   const bot=state?.bot_status,portfolio=state?.portfolio;
   if(bot?.is_running!==true||bot?.paper_trading!==true||!portfolio)throw Error('Bot is not running in paper mode');
   const numbers=['realized_profit_sol','unrealized_sol','win_rate_pct','open_positions_count','total_trades_count'].map(key=>Number(portfolio[key]));
   if(numbers.some(value=>!Number.isFinite(value)))throw Error('Invalid paper summary');
   const [realizedSol,unrealizedSol,winRatePct,openPositions,totalTrades]=numbers;
   const safeguards=(Array.isArray(state.safeguard_decisions)?state.safeguard_decisions:[]).slice(0,5).map(item=>({
    timestamp:typeof item.timestamp==='string'?item.timestamp.slice(0,40):'',
    action:typeof item.action==='string'?item.action.slice(0,40):'',
    subject:typeof item.subject==='string'?item.subject.slice(0,100):'',
    reasonCodes:Array.isArray(item.reason_codes)?item.reason_codes.filter(x=>typeof x==='string').slice(0,8).map(x=>x.slice(0,60)):[]
   }));
   json(res,200,{available:true,mode:'paper',botRunning:true,portfolio:{realizedSol,unrealizedSol,totalPnlSol:realizedSol+unrealizedSol,winRatePct,openPositions,totalTrades},safeguards});
  }catch{
   json(res,503,failure());
  }
 }

 async function paperModeReady(){
  const response=await upstream('/api/state');
  if(!response.ok)return false;
  const state=await response.json();
  return state?.bot_status?.is_running===true&&state?.bot_status?.paper_trading===true;
 }

 async function proxy(req,res,url){
  if(!['GET','HEAD','POST'].includes(req.method)){res.writeHead(405,{Allow:'GET, HEAD, POST','Cache-Control':'no-store'});res.end();return true;}
  let pathname;
  try{pathname=decodeURIComponent(url.pathname.slice(BASE_PATH.length)||'/');}catch{json(res,400,failure(400));return true;}
  if(!pathname.startsWith('/'))pathname='/'+pathname;
  if(pathname.includes('\\')||pathname.includes('\0')||pathname.split('/').some(part=>part==='.'||part==='..')){json(res,400,failure(400));return true;}
  if(pathname==='/real'||pathname.startsWith('/real/')||pathname==='/api/real'||pathname.startsWith('/api/real/')){json(res,403,{available:false,error:'Dashboard wallet nyata tidak tersedia melalui Office.'});return true;}
  if(req.method==='POST'&&!isPaperPostRoute(pathname)){json(res,403,{available:false,error:'Aksi ini tidak diizinkan melalui Office Crypto.'});return true;}
  try{if(!await paperModeReady()){json(res,503,failure());return true;}}catch{json(res,503,failure());return true;}
  let body;
  try{if(req.method==='POST')body=await readRequest(req);}catch(error){json(res,error.status||413,failure(error.status||413));return true;}
  const headers={};
  if(typeof req.headers['content-type']==='string')headers['content-type']=req.headers['content-type'].slice(0,128);
  if(typeof req.headers.accept==='string')headers.accept=req.headers.accept.slice(0,256);
  try{
   const response=await upstream(pathname,url.search,{method:req.method,headers,body:req.method==='POST'?body:undefined});
   let payload=await readResponse(response);
   const contentType=response.headers.get('content-type')||'application/octet-stream';
   if(contentType.toLowerCase().includes('text/html')){
    let html=payload.toString('utf8');
    html=rewriteHtml(html);
    payload=Buffer.from(html);
   }else if(pathname==='/api/state'&&contentType.toLowerCase().includes('application/json')){
    try{const state=redactState(JSON.parse(payload.toString('utf8')));payload=Buffer.from(JSON.stringify(state));}catch{json(res,502,failure());return true;}
   }
   const location=response.headers.get('location');
   const outHeaders={'Content-Type':contentType,'Content-Length':payload.length,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'SAMEORIGIN'};
   if(location){
    if(location.startsWith('/'))outHeaders.Location=BASE_PATH+location;
    else {json(res,502,failure());return true;}
   }
   res.writeHead(response.status,outHeaders);
   if(req.method==='HEAD')res.end();else res.end(payload);
  }catch{
   json(res,503,failure());
  }
  return true;
 }

 async function handle(req,res){
  let url;try{url=new URL(req.url,'http://localhost');}catch{json(res,400,failure(400));return true;}
  if(url.pathname===SUMMARY_PATH){
   if(req.method!=='GET'){res.writeHead(405,{Allow:'GET','Cache-Control':'no-store'});res.end();return true;}
   await summary(res);return true;
  }
  if(url.pathname===BASE_PATH||url.pathname.startsWith(BASE_PATH+'/'))return proxy(req,res,url);
  return false;
 }
 return {handle,port};
}

module.exports={createCryptoRelay,rewriteHtml,isPaperPostRoute,redactState};
