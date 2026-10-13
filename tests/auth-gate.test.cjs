'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const http=require('node:http');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {createAuthGate,hashPassword,verifyPassword,generateTotpSecret,totpCode,verifyTotp,otpauthUri,base32Encode,COOKIE}=require('../scripts/auth-gate.cjs');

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

test('TOTP matches RFC 6238 SHA-1 vectors for 6 digits',()=>{
 const secret=base32Encode(Buffer.from('12345678901234567890','ascii'));
 const vectors=[[59,'287082'],[1111111109,'081804'],[1111111111,'050471'],[1234567890,'005924'],[2000000000,'279037']];
 for(const [seconds,expected] of vectors)assert.equal(totpCode(secret,seconds*1000),expected);
});

test('TOTP verification enforces 6 digits, drift window and single use',()=>{
 const secret=generateTotpSecret();
 const now=1700000000000;
 const code=totpCode(secret,now);
 assert.equal(verifyTotp(secret,code,{at:now}).ok,true);
 assert.equal(verifyTotp(secret,'12345',{at:now}).ok,false);
 assert.equal(verifyTotp(secret,'abcdef',{at:now}).ok,false);
 assert.equal(verifyTotp(secret,code,{at:now,lastCounter:Math.floor(now/30000)}).ok,false,'kode yang sama tidak boleh dipakai ulang');
 const prior=totpCode(secret,now-30000);
 assert.equal(verifyTotp(secret,prior,{at:now}).ok,true,'satu langkah drift diterima');
 const stale=totpCode(secret,now-120000);
 assert.equal(verifyTotp(secret,stale,{at:now}).ok,false,'drift berlebih ditolak');
 assert.match(otpauthUri(secret),/^otpauth:\/\/totp\/DATS:commander\?secret=[A-Z2-7]+&issuer=DATS/);
});

test('login requires a valid unused TOTP code when configured',async t=>{
 const secret=generateTotpSecret();
 const hash=hashPassword('commander-pass-123');
 let now=1700000000000;
 const auth=createAuthGate({user:'commander',passwordHash:hash,totpSecret:secret,clock:()=>now});
 const server=http.createServer(async(req,res)=>{if(await auth.handle(req,res))return;res.writeHead(200);res.end('ok');});
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 t.after(()=>{server.closeAllConnections();return new Promise(r=>server.close(r));});
 const port=server.address().port;

 const session=await request(port,'/api/auth/session');
 assert.equal(JSON.parse(session.text).totpEnabled,true);

 let r=await request(port,'/api/auth/login',{method:'POST',body:JSON.stringify({username:'commander',password:'commander-pass-123'})});
 assert.equal(r.status,400,'TOTP wajib disertakan');

 r=await request(port,'/api/auth/login',{method:'POST',body:JSON.stringify({username:'commander',password:'commander-pass-123',totp:'000000'})});
 assert.equal(r.status,401,'kode salah ditolak');

 r=await request(port,'/api/auth/login',{method:'POST',body:JSON.stringify({username:'commander',password:'salah',totp:totpCode(secret,now)})});
 assert.equal(r.status,401,'password salah ditolak sebelum TOTP');

 const good=totpCode(secret,now);
 r=await request(port,'/api/auth/login',{method:'POST',body:JSON.stringify({username:'commander',password:'commander-pass-123',totp:good})});
 assert.equal(r.status,200);
 assert.ok(r.headers['set-cookie'][0].includes(COOKIE+'='));

 // Reuse of the same counter is refused even with the correct password.
 r=await request(port,'/api/auth/login',{method:'POST',body:JSON.stringify({username:'commander',password:'commander-pass-123',totp:good})});
 assert.equal(r.status,401,'kode TOTP tidak boleh dipakai dua kali');

 // The next time step is accepted.
 now+=30000;
 r=await request(port,'/api/auth/login',{method:'POST',body:JSON.stringify({username:'commander',password:'commander-pass-123',totp:totpCode(secret,now)})});
 assert.equal(r.status,200);
});

test('login without TOTP still works when no secret is configured',async t=>{
 const hash=hashPassword('commander-pass-123');
 const auth=createAuthGate({user:'commander',passwordHash:hash});
 const server=http.createServer(async(req,res)=>{if(await auth.handle(req,res))return;res.writeHead(200);res.end('ok');});
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 t.after(()=>{server.closeAllConnections();return new Promise(r=>server.close(r));});
 const port=server.address().port;
 const session=await request(port,'/api/auth/session');
 assert.equal(JSON.parse(session.text).totpEnabled,false);
 const r=await request(port,'/api/auth/login',{method:'POST',body:JSON.stringify({username:'commander',password:'commander-pass-123'})});
 assert.equal(r.status,200);
});

test('Commander can enroll TOTP in settings, then disable it with password and OTP',async t=>{
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-auth-'));
 const settingsPath=path.join(directory,'auth-settings.json'),secret=generateTotpSecret(),hash=hashPassword('commander-pass-123');
 let now=1700000000000;
 const auth=createAuthGate({user:'commander',passwordHash:hash,totpSecret:secret,totpEnabled:false,settingsPath,clock:()=>now});
 const server=http.createServer(async(req,res)=>{if(await auth.handle(req,res))return;res.writeHead(200);res.end('ok');});
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 t.after(()=>{server.closeAllConnections();return new Promise(r=>server.close(r)).finally(()=>fs.rmSync(directory,{recursive:true,force:true}));});
 const port=server.address().port;
 let r=await request(port,'/api/auth/login',{method:'POST',body:JSON.stringify({username:'commander',password:'commander-pass-123'})});
 assert.equal(r.status,200);const cookie=r.headers['set-cookie'][0].split(';')[0],csrf=JSON.parse(r.text).csrf;
 const headers={Cookie:cookie,'X-DATS-CSRF':csrf};
 r=await request(port,'/api/auth/totp',{headers});assert.equal(JSON.parse(r.text).enabled,false);
 r=await request(port,'/api/auth/totp/setup',{method:'POST',headers,body:JSON.stringify({password:'wrong-password'})});assert.equal(r.status,401);
 r=await request(port,'/api/auth/totp/setup',{method:'POST',headers,body:JSON.stringify({password:'commander-pass-123'})});assert.equal(r.status,200);
 const enrollment=JSON.parse(r.text);assert.match(enrollment.uri,/otpauth:\/\/totp/);assert.ok(enrollment.secret);
 r=await request(port,'/api/auth/totp/enable',{method:'POST',headers,body:JSON.stringify({password:'commander-pass-123',totp:totpCode(enrollment.secret,now)})});
 assert.equal(r.status,200);assert.equal(auth.totpEnabled,true);assert.equal(JSON.parse(r.text).reauthenticate,true);
 if(process.platform!=='win32')assert.equal(fs.statSync(settingsPath).mode&0o777,0o600);
 r=await request(port,'/api/auth/session',{headers:{Cookie:cookie}});assert.equal(JSON.parse(r.text).authenticated,false,'perubahan TOTP mencabut sesi sebelumnya');
 r=await request(port,'/api/auth/login',{method:'POST',body:JSON.stringify({username:'commander',password:'commander-pass-123'})});assert.equal(r.status,400,'login meminta TOTP setelah aktivasi');
 now+=30000;
 r=await request(port,'/api/auth/login',{method:'POST',body:JSON.stringify({username:'commander',password:'commander-pass-123',totp:totpCode(enrollment.secret,now)})});assert.equal(r.status,200);
 const nextCookie=r.headers['set-cookie'][0].split(';')[0],nextCsrf=JSON.parse(r.text).csrf;
 r=await request(port,'/api/auth/totp/disable',{method:'POST',headers:{Cookie:nextCookie,'X-DATS-CSRF':nextCsrf},body:JSON.stringify({password:'commander-pass-123',totp:totpCode(enrollment.secret,now)})});
 assert.equal(r.status,401,'kode yang sama tidak bisa dipakai ulang untuk menonaktifkan TOTP');
 now+=30000;
 r=await request(port,'/api/auth/totp/disable',{method:'POST',headers:{Cookie:nextCookie,'X-DATS-CSRF':nextCsrf},body:JSON.stringify({password:'commander-pass-123',totp:totpCode(enrollment.secret,now)})});
 assert.equal(r.status,200);assert.equal(auth.totpEnabled,false);assert.equal(JSON.parse(r.text).reauthenticate,true);
 const restarted=createAuthGate({user:'commander',passwordHash:hash,totpSecret:secret,totpEnabled:true,settingsPath,clock:()=>now});
 assert.equal(restarted.totpEnabled,false,'pengaturan tersimpan berlaku setelah restart');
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

test('public login rate limit uses Cloudflare client IP per visitor',async t=>{
 const auth=createAuthGate({publicOrigin:'https://dats.hanzserver.web.id',passwordHash:hashPassword('commander-pass-123')});
 const server=http.createServer(async(req,res)=>{if(await auth.handle(req,res))return;res.writeHead(404);res.end();});
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 t.after(()=>{server.closeAllConnections();return new Promise(r=>server.close(r));});
 const port=server.address().port,body=JSON.stringify({username:'commander',password:'wrong-pass'});
 for(let attempt=0;attempt<10;attempt++){
  const r=await request(port,'/api/auth/login',{method:'POST',headers:{Host:'dats.hanzserver.web.id','CF-Connecting-IP':'203.0.113.8'},body});
  assert.equal(r.status,401);
 }
 let r=await request(port,'/api/auth/login',{method:'POST',headers:{Host:'dats.hanzserver.web.id','CF-Connecting-IP':'203.0.113.8'},body});
 assert.equal(r.status,429);
 r=await request(port,'/api/auth/login',{method:'POST',headers:{Host:'dats.hanzserver.web.id','CF-Connecting-IP':'203.0.113.9'},body});
 assert.equal(r.status,401,'one visitor cannot exhaust another visitor rate limit');
});
