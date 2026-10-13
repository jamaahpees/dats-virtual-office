// Commander login for the dashboard. Separate session from the NOC relay cookie.
'use strict';
const crypto=require('node:crypto');
const fs=require('node:fs');
const net=require('node:net');
const path=require('node:path');
const ACK='SAYA TAHU RISIKO';
const COOKIE='dats_commander';
const SCRYPT={N:16384,r:8,p:1,keylen:32};

function fail(status,message){return Object.assign(Error(message),{status});}

function hashPassword(password,{salt=crypto.randomBytes(16)}={}){
 if(typeof password!=='string'||password.length<8||password.length>512)throw Error('Password harus 8-512 karakter.');
 const derived=crypto.scryptSync(password,salt,SCRYPT.keylen,SCRYPT);
 return ['scrypt',SCRYPT.N,SCRYPT.r,SCRYPT.p,salt.toString('base64'),derived.toString('base64')].join('$');
}

function verifyPassword(password,stored){
 if(typeof password!=='string'||typeof stored!=='string')return false;
 const parts=stored.split('$');
 if(parts.length!==6||parts[0]!=='scrypt')return false;
 const [,n,r,p,saltB64,hashB64]=parts;
 const N=Number(n),rValue=Number(r),pValue=Number(p);
 if(!Number.isInteger(N)||!Number.isInteger(rValue)||!Number.isInteger(pValue))return false;
 if(N<1024||N>2**20||rValue<1||rValue>32||pValue<1||pValue>16)return false;
 let expected,salt;
 try{salt=Buffer.from(saltB64,'base64');expected=Buffer.from(hashB64,'base64');}catch{return false;}
 if(!expected.length)return false;
 let actual;
 try{actual=crypto.scryptSync(password,salt,expected.length,{N,r:rValue,p:pValue});}catch{return false;}
 return actual.length===expected.length&&crypto.timingSafeEqual(actual,expected);
}

function safeEqual(a,b){
 if(typeof a!=='string'||typeof b!=='string')return false;
 const left=Buffer.from(a,'utf8'),right=Buffer.from(b,'utf8');
 if(left.length!==right.length||!left.length)return false;
 return crypto.timingSafeEqual(left,right);
}

const BASE32='ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
const STEP_MS=30000;

function base32Encode(buffer){
 let bits=0,value=0,output='';
 for(const byte of buffer){
  value=(value<<8)|byte;bits+=8;
  while(bits>=5){output+=BASE32[(value>>>(bits-5))&31];bits-=5;}
 }
 if(bits>0)output+=BASE32[(value<<(5-bits))&31];
 return output;
}

function base32Decode(text){
 const clean=String(text||'').toUpperCase().replace(/[^A-Z2-7]/g,'');
 if(!clean)return Buffer.alloc(0);
 let bits=0,value=0;const out=[];
 for(const char of clean){
  const index=BASE32.indexOf(char);
  if(index<0)return Buffer.alloc(0);
  value=(value<<5)|index;bits+=5;
  if(bits>=8){out.push((value>>>(bits-8))&0xff);bits-=8;}
 }
 return Buffer.from(out);
}

function generateTotpSecret(bytes=20){
 return base32Encode(crypto.randomBytes(bytes));
}

function totpCode(secret,at=Date.now(),digits=6){
 const key=base32Decode(secret);
 if(!key.length)return '';
 const counter=Math.floor(at/STEP_MS);
 const message=Buffer.alloc(8);
 message.writeBigUInt64BE(BigInt(counter));
 const digest=crypto.createHmac('sha1',key).update(message).digest();
 const offset=digest[digest.length-1]&0x0f;
 const binary=((digest[offset]&0x7f)<<24)|((digest[offset+1]&0xff)<<16)|((digest[offset+2]&0xff)<<8)|(digest[offset+3]&0xff);
 return String(binary%(10**digits)).padStart(digits,'0');
}

// Accepts the current step plus one step of drift, and refuses to reuse counters.
function verifyTotp(secret,code,{at=Date.now(),window=1,lastCounter=0}={}){
 if(typeof code!=='string'||!/^\d{6}$/.test(code))return {ok:false,counter:0};
 const step=Math.floor(at/STEP_MS);
 for(let drift=-window;drift<=window;drift++){
  const counter=step+drift;
  if(counter<=lastCounter)continue;
  if(safeEqual(totpCode(secret,counter*STEP_MS),code))return {ok:true,counter};
 }
 return {ok:false,counter:0};
}

function otpauthUri(secret,account='commander',issuer='DATS'){
 return `otpauth://totp/${encodeURIComponent(issuer)}:${encodeURIComponent(account)}?secret=${secret}&issuer=${encodeURIComponent(issuer)}&algorithm=SHA1&digits=6&period=30`;
}

function createAuthGate(options={}){
 const clock=options.clock||Date.now;
 const user=options.user||process.env.DATS_AUTH_USER||'commander';
 const stored=Object.hasOwn(options,'passwordHash')?options.passwordHash:process.env.DATS_AUTH_PASSWORD_HASH||'';
 let totpSecret=Object.hasOwn(options,'totpSecret')?options.totpSecret:process.env.DATS_AUTH_TOTP_SECRET||'';
 let totpEnabled=Object.hasOwn(options,'totpEnabled')?Boolean(options.totpEnabled):(process.env.DATS_AUTH_TOTP_ENABLED==='false'?false:Boolean(totpSecret));
 const settingsPath=options.settingsPath||process.env.DATS_AUTH_STATE_FILE||path.resolve(__dirname,'../logs/office-runtime/auth-settings.json');
 if(fs.existsSync(settingsPath)){
  const stat=fs.lstatSync(settingsPath);
  if(!stat.isFile()||stat.isSymbolicLink()||(process.platform!=='win32'&&(stat.mode&0o077)))throw Error('File pengaturan autentikasi harus regular file bermode 600.');
  let saved;try{saved=JSON.parse(fs.readFileSync(settingsPath,'utf8'));}catch{throw Error('File pengaturan autentikasi tidak valid.');}
  if(saved?.version!==1||typeof saved.enabled!=='boolean'||typeof saved.secret!=='string'||(saved.secret&&!base32Decode(saved.secret).length))throw Error('Schema pengaturan autentikasi tidak valid.');
  totpEnabled=saved.enabled;totpSecret=saved.secret;
 }
 const ttl=Number(options.sessionTtlMs||process.env.DATS_AUTH_SESSION_TTL_MS||43200000);
 const rawPublicOrigins=options.publicOrigins??process.env.DATS_PUBLIC_ORIGINS??options.publicOrigin??process.env.DATS_PUBLIC_ORIGIN??'';
 const cookieDomain=options.cookieDomain??process.env.DATS_COOKIE_DOMAIN??'';
 const tailscaleIp=options.tailscaleIp??process.env.DATS_HOST??'';
 const sessions=new Map(),attempts=new Map();
 const pendingTotp=new Map();
 let lastTotpCounter=0;
 const publicHosts=new Set();
 if(rawPublicOrigins){
  const list=(Array.isArray(rawPublicOrigins)?rawPublicOrigins:String(rawPublicOrigins).split(',')).map(s=>s.trim()).filter(Boolean);
  for(const origin of list){
   let parsed;
   try{parsed=new URL(origin);}catch{throw Error('Origin publik tidak valid: '+origin);}
   if(parsed.protocol!=='https:'||parsed.username||parsed.password||parsed.pathname!=='/'||parsed.search||parsed.hash)throw Error('Origin publik harus https tanpa path/query/credential: '+origin);
   publicHosts.add(parsed.host.toLowerCase());
  }
 }
 const publicHost=publicHosts.size?[...publicHosts][0]:null;
 if(cookieDomain&&!/^\\.?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$/i.test(cookieDomain))throw Error('DATS_COOKIE_DOMAIN tidak valid: '+cookieDomain);
 const enabled=Boolean(stored);
 function isTailscalePeer(address){
  const ip=String(address||'').replace(/^::ffff:/,'');
  const parts=ip.split('.').map(Number);
  return parts.length===4&&parts.every(n=>Number.isInteger(n)&&n>=0&&n<=255)&&parts[0]===100&&parts[1]>=64&&parts[1]<=127;
 }
 function isTailscale(req){return Boolean(tailscaleIp)&&req.headers.host===tailscaleIp+':'+req.socket.localPort&&isTailscalePeer(req.socket.remoteAddress);}

 function sessionId(req){
  const raw=(req.headers.cookie||'').split(';').map(v=>v.trim()).find(v=>v.startsWith(COOKIE+'='));
  return raw?raw.slice(COOKIE.length+1):'';
 }
 function lookup(req){
  const id=sessionId(req);
  if(!id)return null;
  const s=sessions.get(id);
  if(!s)return null;
  if(clock()-s.created>=ttl){sessions.delete(id);return null;}
  return s;
 }
 function limited(key,max,windowMs){
  const now=clock();
  for(const [k,v] of attempts)if(v.until<=now)attempts.delete(k);
  const entry=attempts.get(key);
  if(!entry)attempts.set(key,{count:1,until:now+windowMs});
  else if(++entry.count>max)throw fail(429,'Terlalu banyak percobaan. Coba lagi nanti.');
 }
 function isPublic(req){
  return publicHosts.has((req.headers.host||'').toLowerCase());
 }
 function secure(req){return String(req.headers['x-forwarded-proto']||'').split(',')[0].trim()==='https';}
 function clientAddress(req){
  const forwarded=req.headers['cf-connecting-ip'];
  if(isPublic(req)&&typeof forwarded==='string'&&net.isIP(forwarded)>0)return forwarded;
  return req.socket.remoteAddress||'';
 }
 function setCookie(res,value,maxAge,secureFlag){
  const domainAttr=cookieDomain?'; Domain='+cookieDomain:'';
  res.setHeader('Set-Cookie',`${COOKIE}=${value}; HttpOnly; SameSite=Strict; Path=/; Max-Age=${maxAge}${domainAttr}${secureFlag?'; Secure':''}`);
 }
 function saveTotpSettings(enabled,secret){
  fs.mkdirSync(path.dirname(settingsPath),{recursive:true,mode:0o700});
  const temporary=settingsPath+'.'+crypto.randomBytes(8).toString('hex')+'.tmp';
  try{fs.writeFileSync(temporary,JSON.stringify({version:1,enabled,secret})+'\n',{mode:0o600,flag:'wx'});if(process.platform!=='win32')fs.chmodSync(temporary,0o600);fs.renameSync(temporary,settingsPath);if(process.platform!=='win32')fs.chmodSync(settingsPath,0o600);}
  catch(error){try{fs.unlinkSync(temporary);}catch{}throw error;}
 }
 function send(res,status,body,headers={}){
  if(res.writableEnded)return;
  res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff',...headers});
  res.end(JSON.stringify(body));
 }
 async function readJson(req,limit=4096){
  let size=0;const chunks=[];
  for await(const part of req){size+=part.length;if(size>limit)throw fail(413,'Permintaan terlalu besar.');chunks.push(part);}
  try{return JSON.parse(Buffer.concat(chunks).toString('utf8')||'{}');}catch{throw fail(400,'JSON tidak valid.');}
 }
 function loginPage(){
  return `<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>DATS Command Center · Masuk</title>
<style>body{margin:0;font:15px/1.5 system-ui,sans-serif;background:#0b1220;color:#e2e8f0;display:grid;place-items:center;min-height:100vh}
form{background:#111c2f;border:1px solid #1f2b45;border-radius:14px;padding:28px 26px;width:min(92vw,340px)}
h1{font-size:17px;margin:0 0 4px}p{color:#94a3b8;font-size:13px;margin:0 0 18px}
label{display:block;font-size:13px;color:#94a3b8;margin-bottom:12px}
input{width:100%;box-sizing:border-box;margin-top:5px;padding:10px;border-radius:8px;border:1px solid #26344f;background:#0d1626;color:#e2e8f0}
button{width:100%;margin-top:6px;padding:11px;border:0;border-radius:8px;background:#22d3ee;color:#06202b;font-weight:600;cursor:pointer}
small{display:block;margin-top:14px;color:#64748b;font-size:12px}</style></head>
<body><form id="f"><h1>DATS Command Center</h1><p>Akses terbatas untuk Commander.</p>
<label>Username<input name="username" autocomplete="username" required></label>
<label>Password<input name="password" type="password" autocomplete="current-password" required></label>
${totpEnabled?'<label>Kode Authenticator (TOTP)<input name="totp" pattern="[0-9]{6}" inputmode="numeric" placeholder="6 digit" autocomplete="one-time-code" required></label>':''}
<button type="submit">Masuk</button><small id="m" role="status"></small></form>
<script>const f=document.getElementById('f'),m=document.getElementById('m');f.addEventListener('submit',async e=>{e.preventDefault();m.textContent='Memeriksa…';const b=new FormData(f);
const payload={username:b.get('username'),password:b.get('password')};
if(b.get('totp'))payload.totp=b.get('totp').trim();
try{const r=await fetch('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
const d=await r.json();if(!r.ok)throw Error(d.error||'Login gagal.');location.reload();}catch(err){m.textContent=err.message;}});</script></body></html>`;
 }
 function normalize(req,port){
  // Downstream modules validate loopback host/origin; verified private requests are rewritten.
  const loopback=`127.0.0.1:${port}`;
  req.headers.host=loopback;
  req.headers.origin=`http://${loopback}`;
 }
 async function handle(req,res,context={}){
  try{
  const url=new URL(req.url,'http://localhost'),path=url.pathname;
  if(!path.startsWith('/api/auth/'))return false;
  if(path==='/api/auth/session'&&req.method==='GET'){
   const s=lookup(req);
   send(res,200,{authenticated:Boolean(s),user:s?s.user:null,csrf:s?s.csrf:null,enabled,totpEnabled});
   return true;
  }
  if(path==='/api/auth/login'&&req.method==='POST'){
   if(!enabled)throw fail(503,'Login belum dikonfigurasi. Set DATS_AUTH_PASSWORD_HASH.');
   limited('login:'+clientAddress(req),10,300000);
   const body=await readJson(req);
   if(!body||typeof body!=='object'||Array.isArray(body))throw fail(400,'Payload login tidak valid.');
   const allowedKeys=totpEnabled?['password','totp','username']:['password','username'];
   const keys=Object.keys(body).sort();
   const validKeys=keys.join(',')===allowedKeys.join(',');
   if(!validKeys)throw fail(400,'Payload login tidak valid.');
   const {username,password,totp}=body;
   if(typeof username!=='string'||typeof password!=='string'||username.length>80||password.length>512)throw fail(400,'Payload login tidak valid.');
   const ok=username===user&&verifyPassword(password,stored);
   if(!ok)throw fail(401,'Username atau password salah.');
   if(totpEnabled){
    if(typeof totp!=='string'||!/^\d{6}$/.test(totp))throw fail(400,'Kode TOTP harus 6 digit.');
    const check=verifyTotp(totpSecret,totp,{at:clock(),window:1,lastCounter:lastTotpCounter});
    if(!check.ok)throw fail(401,'Kode TOTP tidak valid atau sudah digunakan.');
    lastTotpCounter=check.counter;
   }
   const id=crypto.randomBytes(32).toString('base64url');
   const session={id,user,csrf:crypto.randomBytes(24).toString('base64url'),created:clock()};
   sessions.set(id,session);
   setCookie(res,id,Math.floor(ttl/1000),secure(req));
   send(res,200,{authenticated:true,user,csrf:session.csrf});
   return true;
  }
  if(path==='/api/auth/totp'&&req.method==='GET'){
   const session=lookup(req);if(!session)throw fail(401,'Login Commander diperlukan.');
   send(res,200,{enabled:totpEnabled});return true;
  }
  if(path==='/api/auth/totp/setup'&&req.method==='POST'){
   const session=lookup(req);if(!session)throw fail(401,'Login Commander diperlukan.');
   if(!safeEqual(req.headers['x-dats-csrf']||'',session.csrf))throw fail(403,'Token CSRF tidak valid.');
   const body=await readJson(req);if(!body||Object.keys(body).sort().join(',')!=='password'||typeof body.password!=='string'||!verifyPassword(body.password,stored))throw fail(401,'Password Commander salah.');
   if(totpEnabled)throw fail(409,'TOTP sudah aktif.');
   const secret=generateTotpSecret();pendingTotp.set(session.id,{secret,expires:clock()+600000});
   send(res,200,{secret,uri:otpauthUri(secret,user),expiresIn:600});return true;
  }
  if(path==='/api/auth/totp/enable'&&req.method==='POST'){
   const session=lookup(req);if(!session)throw fail(401,'Login Commander diperlukan.');
   if(!safeEqual(req.headers['x-dats-csrf']||'',session.csrf))throw fail(403,'Token CSRF tidak valid.');
   const body=await readJson(req);if(!body||Object.keys(body).sort().join(',')!=='password,totp'||typeof body.password!=='string'||!verifyPassword(body.password,stored))throw fail(401,'Password Commander salah.');
   const pending=pendingTotp.get(session.id);if(!pending||pending.expires<=clock())throw fail(410,'Setup TOTP kedaluwarsa. Mulai setup kembali.');
   const check=verifyTotp(pending.secret,body.totp,{at:clock(),window:1,lastCounter:lastTotpCounter});if(!check.ok)throw fail(401,'Kode TOTP tidak valid atau sudah digunakan.');
   saveTotpSettings(true,pending.secret);totpSecret=pending.secret;totpEnabled=true;lastTotpCounter=check.counter;pendingTotp.clear();sessions.clear();setCookie(res,'',0,secure(req));
   send(res,200,{enabled:true,reauthenticate:true});return true;
  }
  if(path==='/api/auth/totp/disable'&&req.method==='POST'){
   const session=lookup(req);if(!session)throw fail(401,'Login Commander diperlukan.');
   if(!safeEqual(req.headers['x-dats-csrf']||'',session.csrf))throw fail(403,'Token CSRF tidak valid.');
   const body=await readJson(req);const keys=Object.keys(body||{}).sort().join(',');
   if(!body||typeof body!=='object'||Array.isArray(body)||keys!==(totpEnabled?'password,totp':'password')||typeof body.password!=='string'||!verifyPassword(body.password,stored))throw fail(401,'Password Commander salah.');
   if(totpEnabled){const check=verifyTotp(totpSecret,body.totp,{at:clock(),window:1,lastCounter:lastTotpCounter});if(!check.ok)throw fail(401,'Kode TOTP tidak valid atau sudah digunakan.');lastTotpCounter=check.counter;}
   saveTotpSettings(false,'');totpSecret='';totpEnabled=false;pendingTotp.clear();sessions.clear();setCookie(res,'',0,secure(req));
   send(res,200,{enabled:false,reauthenticate:true});return true;
  }
  if(path==='/api/auth/logout'&&req.method==='POST'){
   const id=sessionId(req);
   if(id)sessions.delete(id);
   setCookie(res,'',0,secure(req));
   send(res,200,{authenticated:false});
   return true;
  }
  throw fail(404,'Endpoint autentikasi tidak tersedia.');
  }catch(error){
   send(res,error.status||500,{error:error.status?error.message:'Autentikasi tidak tersedia.'});
   return true;
  }
 }
 // Returns the session for an authenticated request, or throws 401/403.
 function authorize(req,{mutating=false}={}){
  const s=lookup(req);
  if(!s)throw fail(401,'Login Commander diperlukan.');
  if(mutating){
   const csrf=req.headers['x-dats-csrf'];
   if(typeof csrf!=='string'||csrf.length>200||!safeEqual(csrf,s.csrf))throw fail(403,'Token CSRF tidak valid.');
  }
  return s;
 }
 function gate(req,res,port){
  const publicRequest=isPublic(req),tailnetRequest=isTailscale(req);
  if(!publicRequest&&!tailnetRequest){
   if(tailscaleIp&&req.headers.host===tailscaleIp+':'+port){send(res,403,{error:'Akses Tailscale ditolak.'});return {allow:false,public:false};}
   return {allow:true,public:false};
  }
  if(!enabled){
   send(res,503,{error:'Akses remote ditolak: login Commander belum dikonfigurasi (DATS_AUTH_PASSWORD_HASH).'});
   return {allow:false,public:publicRequest};
  }
  const url=new URL(req.url,'http://localhost'),path=url.pathname;
  if(path.startsWith('/api/auth/'))return {allow:true,public:publicRequest};
  const s=lookup(req);
  if(!s){
   if(path.startsWith('/api/')){
    send(res,401,{error:'Login Commander diperlukan.'});
    return {allow:false,public:publicRequest};
   }
   res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});
   res.end(loginPage());
   return {allow:false,public:publicRequest};
  }
  // /api/noc/* carries its own X-NOC-CSRF token and session; only the office/router
  // APIs rely on this gate's CSRF header.
  const needsDatsCsrf = !['GET','HEAD'].includes(req.method) && !path.startsWith('/api/noc/');
  if(needsDatsCsrf){
   const csrf=req.headers['x-dats-csrf'];
   if(!safeEqual(typeof csrf==='string'?csrf:'',s.csrf)){
    send(res,403,{error:'Token CSRF tidak valid.'});
    return {allow:false,public:publicRequest};
   }
  }
  normalize(req,port);
  return {allow:true,public:publicRequest};
 }
 return {handle,authorize,gate,enabled,publicHost,publicHosts,cookieDomain,verifyPassword,hashPassword,lookup,sessions,ACK,get totpEnabled(){return totpEnabled;},generateTotpSecret,otpauthUri,resetTotpCounter:()=>{lastTotpCounter=0;}};
}

module.exports={createAuthGate,hashPassword,verifyPassword,base32Encode,base32Decode,generateTotpSecret,totpCode,verifyTotp,otpauthUri,COOKIE,ACK,STEP_MS};

if(require.main===module){
 const args=process.argv.slice(2);
 if(args.includes('--totp-secret')){
  const secret=generateTotpSecret();
  const account=process.env.DATS_AUTH_USER||'commander';
  process.stdout.write(JSON.stringify({secret,account,uri:otpauthUri(secret,account),currentCode:totpCode(secret)},null,2)+'\n');
 }else if(args.includes('--hash')){
  let data='';
  process.stdin.setEncoding('utf8');
  process.stdin.on('data',chunk=>{data+=chunk;if(data.length>4096){console.error('Input terlalu panjang.');process.exit(1);}});
  process.stdin.on('end',()=>{
   try{process.stdout.write(hashPassword(data.replace(/\r?\n$/,''))+'\n');}
   catch(error){console.error(error.message);process.exit(1);}
  });
 }else{
  console.log('Pakai: node scripts/auth-gate.cjs --hash < password.txt');
 }
}
