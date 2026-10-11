// Commander login for the dashboard. Separate session from the NOC relay cookie.
'use strict';
const crypto=require('node:crypto');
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

function createAuthGate(options={}){
 const clock=options.clock||Date.now;
 const user=options.user||process.env.DATS_AUTH_USER||'commander';
 const stored=Object.hasOwn(options,'passwordHash')?options.passwordHash:process.env.DATS_AUTH_PASSWORD_HASH||'';
 const ttl=Number(options.sessionTtlMs||process.env.DATS_AUTH_SESSION_TTL_MS||43200000);
 const publicOrigin=options.publicOrigin??process.env.DATS_PUBLIC_ORIGIN??'';
 const sessions=new Map(),attempts=new Map();
 let publicHost=null;
 if(publicOrigin){
  let parsed;
  try{parsed=new URL(publicOrigin);}catch{throw Error('DATS_PUBLIC_ORIGIN harus origin https yang valid.');}
  if(parsed.protocol!=='https:'||parsed.username||parsed.password||parsed.pathname!=='/')throw Error('DATS_PUBLIC_ORIGIN harus origin https tanpa path/credential.');
  publicHost=parsed.host;
 }
 const enabled=Boolean(stored);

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
  const host=(req.headers.host||'').toLowerCase();
  return Boolean(publicHost)&&host===publicHost.toLowerCase();
 }
 function secure(req){return String(req.headers['x-forwarded-proto']||'').split(',')[0].trim()==='https';}
 function setCookie(res,value,maxAge,secureFlag){
  res.setHeader('Set-Cookie',`${COOKIE}=${value}; HttpOnly; SameSite=Strict; Path=/; Max-Age=${maxAge}${secureFlag?'; Secure':''}`);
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
<button type="submit">Masuk</button><small id="m" role="status"></small></form>
<script>const f=document.getElementById('f'),m=document.getElementById('m');f.addEventListener('submit',async e=>{e.preventDefault();m.textContent='Memeriksa…';const b=new FormData(f);
try{const r=await fetch('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:b.get('username'),password:b.get('password')})});
const d=await r.json();if(!r.ok)throw Error(d.error||'Login gagal.');location.reload();}catch(err){m.textContent=err.message;}});</script></body></html>`;
 }
 function normalize(req,port){
  // Downstream modules validate loopback host/origin; a verified public request is rewritten.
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
   send(res,200,{authenticated:Boolean(s),user:s?s.user:null,csrf:s?s.csrf:null,enabled});
   return true;
  }
  if(path==='/api/auth/login'&&req.method==='POST'){
   if(!enabled)throw fail(503,'Login belum dikonfigurasi. Set DATS_AUTH_PASSWORD_HASH.');
   limited('login:'+(req.socket.remoteAddress||''),10,300000);
   const body=await readJson(req);
   if(!body||typeof body!=='object'||Array.isArray(body)||Object.keys(body).sort().join(',')!=='password,username')throw fail(400,'Payload login tidak valid.');
   const {username,password}=body;
   if(typeof username!=='string'||typeof password!=='string'||username.length>80||password.length>512)throw fail(400,'Payload login tidak valid.');
   const ok=username===user&&verifyPassword(password,stored);
   if(!ok)throw fail(401,'Username atau password salah.');
   const id=crypto.randomBytes(32).toString('base64url');
   const session={id,user,csrf:crypto.randomBytes(24).toString('base64url'),created:clock()};
   sessions.set(id,session);
   setCookie(res,id,Math.floor(ttl/1000),secure(req));
   send(res,200,{authenticated:true,user,csrf:session.csrf});
   return true;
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
  if(!isPublic(req))return {allow:true,public:false};
  if(!enabled){
   send(res,503,{error:'Publikasi ditolak: login Commander belum dikonfigurasi (DATS_AUTH_PASSWORD_HASH).'});
   return {allow:false,public:true};
  }
  const url=new URL(req.url,'http://localhost'),path=url.pathname;
  if(path.startsWith('/api/auth/'))return {allow:true,public:true};
  const s=lookup(req);
  if(!s){
   if(path.startsWith('/api/')){
    send(res,401,{error:'Login Commander diperlukan.'});
    return {allow:false,public:true};
   }
   res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});
   res.end(loginPage());
   return {allow:false,public:true};
  }
  // /api/noc/* carries its own X-NOC-CSRF token and session; only the office/router
  // APIs rely on this gate's CSRF header.
  const needsDatsCsrf = !['GET','HEAD'].includes(req.method) && !path.startsWith('/api/noc/');
  if(needsDatsCsrf){
   const csrf=req.headers['x-dats-csrf'];
   if(!safeEqual(typeof csrf==='string'?csrf:'',s.csrf)){
    send(res,403,{error:'Token CSRF tidak valid.'});
    return {allow:false,public:true};
   }
  }
  normalize(req,port);
  return {allow:true,public:true};
 }
 return {handle,authorize,gate,enabled,publicHost,verifyPassword,hashPassword,lookup,sessions,ACK};
}

module.exports={createAuthGate,hashPassword,verifyPassword,COOKIE,ACK};

if(require.main===module){
 const args=process.argv.slice(2);
 if(args.includes('--hash')){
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
