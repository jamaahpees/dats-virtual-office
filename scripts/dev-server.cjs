// Buildless dashboard with a loopback tunnel gate and a same-origin NOC relay.
'use strict';
const http=require('node:http'),fs=require('node:fs/promises'),path=require('node:path');
const net=require('node:net');
const {createNocRelay}=require('./noc-relay.cjs');
const {createRouterAdvisor}=require('./router-advisor.cjs');
const {createOfficeApi}=require('./office-orchestrator.cjs');
const {createAuthGate}=require('./auth-gate.cjs');
const {createCryptoRelay}=require('./crypto-relay.cjs');
const {createHermesNativeGateway}=require('./hermes-native-api.cjs');
const {createNativeAdvisory}=require('./hermes-native-advisory.cjs');
const {createHepControlApi}=require('./hermes-control-api.cjs');
const root=path.resolve(__dirname,'../dist'),projectRoot=path.resolve(__dirname,'..');
const audioRoots=new Map([['/playlist sound/',path.join(projectRoot,'playlist sound')],['/adzan/',path.join(projectRoot,'adzan')]]);
async function staticFile(pathname){
 for(const [prefix,base] of audioRoots){
  if(!pathname.startsWith(prefix))continue;
  const relative=pathname.slice(prefix.length);
  if(!relative||relative.includes('/')||relative==='.'||relative==='..')return null;
  const file=path.resolve(base,relative);
  if(!file.startsWith(base+path.sep))return null;
  const [realBase,realFile]=await Promise.all([fs.realpath(base),fs.realpath(file)]);
  if(realFile!==realBase&&!realFile.startsWith(realBase+path.sep))return null;
  const stat=await fs.stat(realFile);
  if(!stat.isFile()||path.extname(realFile).toLowerCase()!=='.mp3')return null;
  return {file:realFile,stat};
 }
 const file=path.resolve(root,'.'+(pathname==='/'?'/index.html':pathname));
 if(file!==root&&!file.startsWith(root+path.sep))return null;
 const stat=await fs.stat(file);if(!stat.isFile())return null;
 return {file,stat};
}
function tailscaleIPv4(value){const p=String(value).split('.').map(Number);return net.isIP(value)===4&&p[0]===100&&p[1]>=64&&p[1]<=127;}
function isAllowedClient(req,listenHost,publicHosts=new Set()){
 const tailnetHost=tailscaleIPv4(listenHost),port=req.socket.localPort;
 const authority=(req.headers.host||'').toLowerCase();
 const allowedAuthorities=tailnetHost?new Set([`${listenHost}:${port}`.toLowerCase()]):new Set([`${listenHost}:${port}`.toLowerCase(),`localhost:${port}`,`127.0.0.1:${port}`,`[::1]:${port}`]);
 const peer=(req.socket.remoteAddress||'').replace(/^::ffff:/,'').split('.').map(Number);
 const tailnetPeer=peer.length===4&&peer[0]===100&&peer[1]>=64&&peer[1]<=127;
 const loopbackPeer=['127.0.0.1','::1','::ffff:127.0.0.1'].includes(req.socket.remoteAddress||'');
 const proxyHeaders=['cf-connecting-ip','cf-ray','cf-visitor','forwarded','x-forwarded-for','x-forwarded-host'];
 const ray=req.headers['cf-ray'],clientIp=req.headers['cf-connecting-ip'];
 const publicProxy=publicHosts.has(authority)&&loopbackPeer&&typeof ray==='string'&&ray.length>0&&ray.length<=128&&net.isIP(clientIp)>0&&req.headers['x-forwarded-proto']==='https';
 if(publicProxy)return true;
 return allowedAuthorities.has(authority)&&(tailnetHost?tailnetPeer:loopbackPeer)&&!proxyHeaders.some(name=>req.headers[name]!==undefined)&&req.headers['x-forwarded-proto']===undefined;
}
const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.json':'application/json; charset=utf-8','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.webp':'image/webp','.txt':'text/plain; charset=utf-8','.glb':'model/gltf-binary','.mp3':'audio/mpeg'};
function createOfficeServer(options={}){
const listenHost=options.listenHost||'127.0.0.1';
const relay=createNocRelay(options);
const auth=createAuthGate(options.authOptions||{});
const office=createOfficeApi({...options.officeOptions,chatOptions:options.chatOptions,authorize:auth.enabled?auth.authorize:null});
const hep=createHepControlApi({directory:path.join(options.officeOptions?.directory||path.join(projectRoot,'logs/office-runtime'),'hep-extension'),...options.hepOptions,operationalRuntime:()=>office.initialize(),peekOperationalRuntime:()=>office.runtime,authorize:auth.enabled?auth.authorize:null});
const router=createRouterAdvisor({invoke:options.routerInvoke,getProfile:id=>office.initialize().factory.profile(id)});
const crypto=createCryptoRelay(options.cryptoOptions||{});
const hermesNative=createHermesNativeGateway({...options.hermesNativeOptions,authorize:auth.enabled?auth.authorize:null});
const nativeAdvisory=createNativeAdvisory({directory:options.officeOptions?.directory?path.join(options.officeOptions.directory,'native-advisory'):undefined,...options.nativeAdvisoryOptions,profile:()=>office.initialize().factory.profile('ceo'),authorize:auth.enabled?auth.authorize:null});
const server=http.createServer(async(req,res)=>{
 if(!isAllowedClient(req,listenHost,auth.publicHosts)){res.writeHead(403,{'Cache-Control':'no-store'});res.end('Host atau jalur proxy tidak diizinkan.');return;}
 res.setHeader('Referrer-Policy','no-referrer');res.setHeader('X-Frame-Options','DENY');
 if(await auth.handle(req,res))return;
 const requestedPath=new URL(req.url,'http://localhost').pathname;
 const publicAudio=['GET','HEAD'].includes(req.method)&&(['/playlist%20sound/','/adzan/'].some(prefix=>requestedPath.startsWith(prefix)));
 if(!publicAudio&&!auth.gate(req,res,req.socket.localPort).allow)return;
 if(await crypto.handle(req,res))return;
 if(await relay.handle(req,res))return;
 if(await hermesNative.handle(req,res))return;
 if(await nativeAdvisory.handle(req,res))return;
 if(await hep.handle(req,res))return;
 if(await office.handle(req,res))return;
 if(await router.handle(req,res))return;
 if(!['GET','HEAD'].includes(req.method)){res.writeHead(405,{Allow:'GET, HEAD'});res.end();return;}
 try{
  const pathname=decodeURIComponent(new URL(req.url,'http://localhost').pathname);
  if(pathname.includes('\0'))throw Error('Invalid path');
  const result=await staticFile(pathname);if(!result){res.writeHead(404);res.end('Not found');return;}
  const {file,stat}=result,body=req.method==='HEAD'?null:await fs.readFile(file);
  res.writeHead(200,{'Content-Type':mime[path.extname(file).toLowerCase()]||'application/octet-stream','Content-Length':stat.size,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(body);
 }catch(error){const status=['ENOENT','ENOTDIR'].includes(error.code)?404:400;res.writeHead(status);res.end(status===404?'Not found':'Invalid request');}
});
server.on('upgrade',(req,socket,head)=>{
 if(!isAllowedClient(req,listenHost,auth.publicHosts)){socket.destroy();return;}
 const verdict=auth.gate(req,{writableEnded:true,writeHead(){},end(){}},req.socket.localPort);
 if(!verdict.allow){socket.destroy();return;}
 if(req.url.startsWith('/api/noc/ws/'))relay.upgrade(req,socket,head);else socket.destroy();
});
server.requestTimeout=120000;server.headersTimeout=15000;
server.once('close',()=>{nativeAdvisory.close();hep.close();void office.close();});
return {server,relay,office,auth,crypto,nativeAdvisory,hep};
}
if(require.main===module){
 try{process.loadEnvFile(path.resolve(__dirname,'../.env.local'));}catch(e){if(e.code!=='ENOENT')throw e;}
 const args=process.argv.slice(2),i=args.indexOf('--port'),h=args.indexOf('--host'),port=Number(i>=0?args[i+1]:process.env.DATS_PORT||12801),host=h>=0?args[h+1]:process.env.DATS_HOST||'127.0.0.1';
 if(!Number.isInteger(port)||port<1||port>65535){console.error('Port harus 1–65535.');process.exit(1);}
 const isLoopback=['127.0.0.1','::1','localhost'].includes(host),octets=host.split('.').map(Number),isTailnet=net.isIP(host)===4&&octets[0]===100&&octets[1]>=64&&octets[1]<=127;
 if(!isLoopback&&!isTailnet){console.error('Host harus loopback atau alamat Tailscale 100.64.0.0/10; bind publik ditolak.');process.exit(1);}
 const {server,relay,office}=createOfficeServer({listenHost:host,authOptions:{tailscaleIp:isTailnet?host:''}});
 try{office.initialize();}catch(e){console.error(e.message);process.exit(1);}
server.on('error',error=>{console.error(error.code==='EADDRINUSE'?'Port sedang dipakai. Gunakan port lain: npm run dev -- --port 12802.':error.message);process.exitCode=1;});
server.listen(port,host,()=>console.log(`DATS Office: http://${host}:${port}\nEdit file lalu refresh browser. Ctrl+C untuk berhenti.`));
 for(const signal of ['SIGINT','SIGTERM'])process.on(signal,async()=>{await office.close();await relay.close();server.close(()=>process.exit(0));server.closeAllConnections();});
}
module.exports={createOfficeServer,isAllowedClient};
