'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),http=require('node:http');
const {createOfficeApi}=require('../scripts/office-orchestrator.cjs');
async function fixture(t,{auth=true}={}){
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-native-chat-http-')),seen=[];
 let closed=false;
 const api=createOfficeApi({directory,autoStart:false,authorize:auth?(req,{mutating})=>{if(req.headers.authorization!=='Bearer fixture')throw Object.assign(Error('Login required'),{status:401});if(mutating&&req.headers['x-dats-csrf']!=='csrf-fixture')throw Object.assign(Error('CSRF'),{status:403});return {user:'commander-fixture'};}:undefined,chatOptions:{directory:path.join(directory,'chat'),env:{HEP_NATIVE_CHAT:'true'},nativeChat:{enabled:true,validate(){},invoke:async(payload,settings)=>{seen.push({payload,settings});return {text:'Advisory only',model:payload.preset,runId:'run_fixture'};},close(){closed=true;}}}});
 const server=http.createServer((req,res)=>api.handle(req,res));await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));const origin='http://127.0.0.1:'+server.address().port;
 t.after(async()=>{await api.close();await new Promise(resolve=>{server.close(resolve);server.closeAllConnections();});fs.rmSync(directory,{recursive:true,force:true});});
 const request=async(route,{method='GET',body,headers={}}={})=>{const response=await fetch(origin+route,{method,headers:{authorization:'Bearer fixture',...(method==='GET'?{}:{origin,'content-type':'application/json','x-dats-csrf':'csrf-fixture'}),...headers},...(body?{body:JSON.stringify(body)}:{})});return {status:response.status,data:await response.json()};};
 return {api,seen,request,isClosed:()=>closed};
}
test('native employee HTTP chat binds authenticated actor, request ID and canonical model; history is isolated',async t=>{
 const f=await fixture(t),sent=await f.request('/api/office/chat/preskal',{method:'POST',body:{text:'Tinjau aplikasi'},headers:{'x-dats-request-id':'chat-request-001'}});
 assert.equal(sent.status,200);assert.equal(f.seen.length,1);assert.equal(f.seen[0].settings.actor,'commander-fixture');assert.equal(f.seen[0].settings.requestId,'chat-request-001');assert(f.seen[0].settings.signal instanceof AbortSignal);assert.equal(f.seen[0].payload.preset,'dashboard-medium');
 assert.equal((await f.request('/api/office/chat/preskal')).data.messages.length,2);
 const replay=await f.request('/api/office/chat/preskal',{method:'POST',body:{text:'Tinjau aplikasi'},headers:{'x-dats-request-id':'chat-request-001'}});assert.equal(replay.status,200);assert.equal(f.seen.length,1);
 await f.api.close();assert.equal(f.isClosed(),true);
});
test('native chat rejects absent login, absent request ID, CSRF and caller actor before dispatch',async t=>{
 const f=await fixture(t);
 for(const [body,headers,status] of [[{text:'Hello'},{authorization:''},401],[{text:'Hello'},{},400],[{text:'Hello'},{'x-dats-csrf':'wrong','x-dats-request-id':'chat-request-002'},403],[{text:'Hello',actor:'evil'},{'x-dats-request-id':'chat-request-002'},400]])assert.equal((await f.request('/api/office/chat/preskal',{method:'POST',body,headers})).status,status);
 assert.equal(f.seen.length,0);
 const anonymous=await fixture(t,{auth:false});assert.equal((await anonymous.request('/api/office/chat/preskal',{method:'POST',body:{text:'Hello'},headers:{'x-dats-request-id':'chat-request-003'}})).status,401);assert.equal((await anonymous.request('/api/office/chat/preskal')).status,401);
});
