'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const http=require('node:http');
const {createAuthGate,hashPassword,verifyPassword,COOKIE}=require('../scripts/auth-gate.cjs');

// undici fetch ignores a Host override, so these tests drive raw http requests.
function request(port,path,{method='GET',headers={},body}={}){
 return new Promise((resolve,reject)=>{
  const payload=body===undefined?null:body;
  const finalHeaders={...(payload===null?{}:{'Content-Type':'application/json','Content-Length':Buffer.byteLength(payload)}),...headers};
  const req=http.request({host:'127.0.0.1',port,path,method,headers:finalHeaders,agent:false},res=>{
   const chunks=[];res.on('data',chunk=>chunks.push(chunk));
   res.on('end',()=>resolve({status:res.statusCode,headers:res.headers,text:Buffer.concat(chunks).toString('utf8')}));
  });
  req.on('error',reject);
  if(payload!==null)req.write(payload);
  req.end();
 });
}

test('scrypt hash and verification reject bad inputs and handle correct passwords',()=>{
 const hash=hashPassword('kunci-rahasia-commander');
 assert.ok(hash.startsWith('scrypt$16384$8$1$'));
 assert.equal(verifyPassword('kunci-rahasia-commander',hash),true);
 assert.equal(verifyPassword('salah',hash),false);
 assert.equal(verifyPassword('kunci-rahasia-commander','bukan-hash'),false);
 assert.throws(()=>hashPassword('pendek'),/8-512/);
});

test('auth gate: public host requires login; unauthenticated public api gets 401, html gets login page',async t=>{
 const hash=hashPassword('commander-pass-123');
 const auth=createAuthGate({publicOrigin:'https://dats.hanzserver.web.id',passwordHash:hash,user:'commander'});
 const server=http.createServer(async(req,res)=>{
  if(await auth.handle(req,res))return;
  const verdict=auth.gate(req,res,server.address().port);
  if(!verdict.allow)return;
  res.writeHead(200,{'Content-Type':'text/plain'});
  res.end('AUTHORIZED_CONTENT');
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 t.after(()=>{server.closeAllConnections();return new Promise(r=>server.close(r));});
 const port=server.address().port;
 const base='http://127.0.0.1:'+port;

 // 1. Loopback without public host header passes directly (local dev).
 let r=await request(port,'/');
 assert.equal(r.status,200);
 assert.equal(r.text,'AUTHORIZED_CONTENT');

 // 2. Public host header without auth -> HTML login page.
 r=await request(port,'/',{headers:{Host:'dats.hanzserver.web.id'}});
 assert.equal(r.status,200);
 assert.ok(r.text.includes('DATS Command Center'));

 // 3. Public host header on API path -> 401 JSON.
 r=await request(port,'/api/office/state',{headers:{Host:'dats.hanzserver.web.id'}});
 assert.equal(r.status,401);
 const j=JSON.parse(r.text);
 assert.match(j.error,/Commander/);

 // 4. Wrong credentials rejected.
 r=await request(port,'/api/auth/login',{
  method:'POST',
  body:JSON.stringify({username:'commander',password:'wrong-pass'})
 });
 assert.equal(r.status,401);

 // 5. Correct credentials issue session cookie.
 r=await request(port,'/api/auth/login',{
  method:'POST',
  body:JSON.stringify({username:'commander',password:'commander-pass-123'})
 });
 assert.equal(r.status,200);
 const setCookie=r.headers['set-cookie'][0];
 assert.ok(setCookie.includes(COOKIE+'='));
 assert.ok(setCookie.includes('HttpOnly'));
 assert.ok(setCookie.includes('SameSite=Strict'));
 const data=JSON.parse(r.text);
 assert.equal(data.authenticated,true);
 assert.ok(data.csrf);

 // 6. Authenticated public request now succeeds.
 r=await request(port,'/',{headers:{Host:'dats.hanzserver.web.id',Cookie:setCookie}});
 assert.equal(r.status,200);
 assert.equal(r.text,'AUTHORIZED_CONTENT');

 // 7. Public mutating request requires matching CSRF header.
 r=await request(port,'/api/some-action',{
  method:'POST',
  headers:{Host:'dats.hanzserver.web.id',Cookie:setCookie}
 });
 assert.equal(r.status,403);

 r=await request(port,'/api/some-action',{
  method:'POST',
  headers:{Host:'dats.hanzserver.web.id',Cookie:setCookie,'X-DATS-CSRF':data.csrf}
 });
 assert.equal(r.status,200);

 // 8. Logout invalidates the session.
 r=await request(port,'/api/auth/logout',{
  method:'POST',
  headers:{Cookie:setCookie}
 });
 assert.equal(r.status,200);
 r=await request(port,'/api/office/state',{headers:{Host:'dats.hanzserver.web.id',Cookie:setCookie}});
 assert.equal(r.status,401);
});

test('NOC panel keeps its own CSRF scheme while still requiring the Commander session',async t=>{
 const hash=hashPassword('commander-pass-123');
 const auth=createAuthGate({publicOrigin:'https://dats.hanzserver.web.id',passwordHash:hash,user:'commander'});
 const server=http.createServer(async(req,res)=>{
  if(await auth.handle(req,res))return;
  const verdict=auth.gate(req,res,server.address().port);
  if(!verdict.allow)return;
  res.writeHead(200,{'Content-Type':'application/json'});
  res.end('{"relay":"ok"}');
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 t.after(()=>{server.closeAllConnections();return new Promise(r=>server.close(r));});
 const port=server.address().port;

 // Unauthenticated NOC call on the public host is blocked by the session gate.
 let r=await request(port,'/api/noc/session',{headers:{Host:'dats.hanzserver.web.id'}});
 assert.equal(r.status,401);

 const login=await request(port,'/api/auth/login',{method:'POST',body:JSON.stringify({username:'commander',password:'commander-pass-123'})});
 const cookie=login.headers['set-cookie'][0].split(';')[0];

 // Mutating NOC request is allowed without X-DATS-CSRF; the relay enforces X-NOC-CSRF itself.
 r=await request(port,'/api/noc/approvals',{method:'POST',headers:{Host:'dats.hanzserver.web.id',Cookie:cookie},body:JSON.stringify({})});
 assert.equal(r.status,200);
 assert.equal(JSON.parse(r.text).relay,'ok');

 // Office mutations still demand the gate CSRF token.
 r=await request(port,'/api/office/plan',{method:'POST',headers:{Host:'dats.hanzserver.web.id',Cookie:cookie},body:JSON.stringify({prompt:'x'})});
 assert.equal(r.status,403);
});

test('public host fails closed with 503 if DATS_AUTH_PASSWORD_HASH is unset',async t=>{
 const auth=createAuthGate({publicOrigin:'https://dats.hanzserver.web.id',passwordHash:''});
 const server=http.createServer((req,res)=>{
  const verdict=auth.gate(req,res,server.address().port);
  if(!verdict.allow)return;
  res.writeHead(200);res.end('SHOULD_NOT_REACH');
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 t.after(()=>{server.closeAllConnections();return new Promise(r=>server.close(r));});
 const r=await request(server.address().port,'/',{headers:{Host:'dats.hanzserver.web.id'}});
 assert.equal(r.status,503);
 const j=JSON.parse(r.text);
 assert.match(j.error,/belum dikonfigurasi/);
});
