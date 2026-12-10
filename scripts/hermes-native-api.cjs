'use strict';
// Native API diagnostics only. No scheduler, model invocation or cutover side effect.
const net=require('node:net');
const FEATURES=['chat_completions','responses_api','run_submission','run_status','run_events_sse','run_stop','reasoning_streaming'];
const state=(status,reason)=>({status,reason,authority:'legacy-dats',features:{}});
function configured(env){
 try{
  if(!env.HEP_HERMES_BASE_URL||!env.HEP_HERMES_KEY_REF)return null;
  const url=new URL(env.HEP_HERMES_BASE_URL),host=url.hostname.replace(/^\[|\]$/g,''),parts=host.split('.').map(Number);
  const tailnet=net.isIP(host)===4&&parts[0]===100&&parts[1]>=64&&parts[1]<=127;
  if(!['http:','https:'].includes(url.protocol)||!(['127.0.0.1','::1'].includes(host)||tailnet)||url.username||url.password||url.search||url.hash||url.pathname!=='/'||!url.port)return null;
  const ref=env.HEP_HERMES_KEY_REF;
  if(!/^[A-Z][A-Z0-9_]{2,79}$/.test(ref)||typeof env[ref]!=='string'||!env[ref].trim()||env[ref].length>4096||/[\r\n]/.test(env[ref]))return null;
  return {url:new URL('/v1/capabilities',url).href,key:env[ref]};
 }catch{return null;}
}
async function boundedJson(response){
 if(!/^application\/json(?:;|$)/i.test(response.headers.get('content-type')||''))throw Error('Invalid content type');
 const reader=response.body.getReader(),chunks=[];let size=0;
 try{
  while(true){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>65536)throw Error('Response too large');chunks.push(Buffer.from(value));}
  return JSON.parse(Buffer.concat(chunks).toString('utf8'));
 }finally{await reader.cancel().catch(()=>{});}
}
function createHermesNativeClient(options={}){
 const env=options.env||process.env,request=options.fetch||globalThis.fetch,clock=options.clock||Date.now;
 const target=configured(env);let pending=null,cached=null;
 async function probe(){
  if(!target)return state('blocked','native-api-not-configured');
  let response;
  try{response=await request(target.url,{method:'GET',headers:{Authorization:'Bearer '+target.key,Accept:'application/json'},redirect:'error',signal:AbortSignal.timeout(3000)});}catch{return state('offline','native-api-unavailable');}
  if(!response.ok){await response.body?.cancel().catch(()=>{});return state(response.status===401||response.status===403?'blocked':'offline',response.status===401||response.status===403?'native-auth-required':response.status===404?'native-capability-unsupported':'native-api-unavailable');}
  let value;try{value=await boundedJson(response);}catch{return state('blocked','native-capability-invalid');}
  if(value?.auth?.type!=='bearer'||value.auth.required!==true)return state('blocked','native-auth-contract-invalid');
  if(value.object!=='hermes.api_server.capabilities'||!value.features||typeof value.features!=='object'||Array.isArray(value.features)||FEATURES.some(key=>value.features[key]!==undefined&&typeof value.features[key]!=='boolean'))return state('blocked','native-capability-invalid');
  return {status:'live',authority:'legacy-dats',observedAt:clock(),features:Object.fromEntries(FEATURES.filter(key=>Object.hasOwn(value.features,key)).map(key=>[key,value.features[key]])),nativeLifecycleActive:false};
 }
 return {async capabilities(){
  if(cached&&clock()-cached.at<5000)return structuredClone(cached.value);
  if(!pending)pending=probe().then(value=>{cached={at:clock(),value};return value;}).finally(()=>{pending=null;});
  return structuredClone(await pending);
 }};
}
function createHermesNativeGateway(options={}){
 const client=options.client||createHermesNativeClient(options);
 return {async handle(req,res){
  const url=new URL(req.url,'http://localhost');if(url.pathname!=='/api/office/hermes/capabilities')return false;
  const send=(status,body)=>{res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(JSON.stringify(body));};
  if(url.search){send(400,{status:'blocked',reason:'query-not-allowed'});return true;}
  if(req.method!=='GET'){send(405,{status:'blocked',reason:'read-only-endpoint'});return true;}
  try{options.authorize?.(req,{mutating:false});const value=await client.capabilities();send(value.status==='live'?200:503,value);}catch{send(401,{status:'blocked',reason:'authentication-required'});}
  return true;
 }};
}
module.exports={createHermesNativeClient,createHermesNativeGateway,configured,boundedJson};
