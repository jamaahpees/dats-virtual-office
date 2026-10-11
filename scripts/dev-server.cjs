// Buildless dashboard and same-origin, loopback-only NOC relay.
'use strict';
const http=require('node:http'),fs=require('node:fs/promises'),path=require('node:path');
const {createNocRelay}=require('./noc-relay.cjs');
const {createRouterAdvisor}=require('./router-advisor.cjs');
const {createOfficeApi}=require('./office-orchestrator.cjs');
const {createAuthGate}=require('./auth-gate.cjs');
const root=path.resolve(__dirname,'../dist');
const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.json':'application/json; charset=utf-8','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.webp':'image/webp','.txt':'text/plain; charset=utf-8','.glb':'model/gltf-binary'};
function createOfficeServer(options={}){
const relay=createNocRelay(options);
const router=createRouterAdvisor({invoke:options.routerInvoke});
const office=createOfficeApi(options.officeOptions||{});
const auth=createAuthGate(options.authOptions||{});
const server=http.createServer(async(req,res)=>{
 res.setHeader('Referrer-Policy','no-referrer');res.setHeader('X-Frame-Options','DENY');
 if(await auth.handle(req,res))return;
 if(!auth.gate(req,res,req.socket.localPort).allow)return;
 if(await relay.handle(req,res))return;
 if(await office.handle(req,res))return;
 if(await router.handle(req,res))return;
 if(!['GET','HEAD'].includes(req.method)){res.writeHead(405,{Allow:'GET, HEAD'});res.end();return;}
 try{
  const pathname=decodeURIComponent(new URL(req.url,'http://localhost').pathname);
  if(pathname.includes('\0'))throw Error('Invalid path');
  const file=path.resolve(root,'.'+(pathname==='/'?'/index.html':pathname));
  if(file!==root&&!file.startsWith(root+path.sep)){res.writeHead(403);res.end('Forbidden');return;}
  const stat=await fs.stat(file);if(!stat.isFile()){res.writeHead(404);res.end('Not found');return;}
  const body=req.method==='HEAD'?null:await fs.readFile(file);
  res.writeHead(200,{'Content-Type':mime[path.extname(file)]||'application/octet-stream','Content-Length':stat.size,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(body);
 }catch(error){const status=['ENOENT','ENOTDIR'].includes(error.code)?404:400;res.writeHead(status);res.end(status===404?'Not found':'Invalid request');}
});
server.on('upgrade',(req,socket,head)=>{
 const verdict=auth.gate(req,{writableEnded:true,writeHead(){},end(){}},req.socket.localPort);
 if(!verdict.allow){socket.destroy();return;}
 if(req.url.startsWith('/api/noc/ws/'))relay.upgrade(req,socket,head);else socket.destroy();
});
server.requestTimeout=120000;server.headersTimeout=15000;
return {server,relay,office,auth};
}
if(require.main===module){
 try{process.loadEnvFile(path.resolve(__dirname,'../.env.local'));}catch(e){if(e.code!=='ENOENT')throw e;}
 const args=process.argv.slice(2),i=args.indexOf('--port'),port=Number(i>=0?args[i+1]:process.env.DATS_PORT||12801);
 if(!Number.isInteger(port)||port<1||port>65535){console.error('Port harus 1–65535.');process.exit(1);}
 const {server,relay,office}=createOfficeServer();
 try{office.initialize();}catch(e){console.error(e.message);process.exit(1);}
server.on('error',error=>{console.error(error.code==='EADDRINUSE'?'Port sedang dipakai. Gunakan port lain: npm run dev -- --port 12802.':error.message);process.exitCode=1;});
server.listen(port,'127.0.0.1',()=>console.log(`DATS Office: http://127.0.0.1:${port}\nEdit file lalu refresh browser. Ctrl+C untuk berhenti.`));
 for(const signal of ['SIGINT','SIGTERM'])process.on(signal,async()=>{await office.close();await relay.close();server.close(()=>process.exit(0));server.closeAllConnections();});
}
module.exports={createOfficeServer};
