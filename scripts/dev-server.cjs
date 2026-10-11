// Development server for the buildless, browser-local office.
'use strict';
const http=require('node:http'),fs=require('node:fs/promises'),path=require('node:path');
const root=path.resolve(__dirname,'../dist'),args=process.argv.slice(2),i=args.indexOf('--port');
const port=Number(i>=0?args[i+1]:process.env.DATS_PORT||5173);
if(!Number.isInteger(port)||port<1||port>65535){console.error('Port harus 1–65535.');process.exit(1);}
const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.json':'application/json; charset=utf-8','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.webp':'image/webp','.txt':'text/plain; charset=utf-8','.glb':'model/gltf-binary'};
const server=http.createServer(async(req,res)=>{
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
server.on('error',error=>{console.error(error.code==='EADDRINUSE'?'Port sedang dipakai. Jalankan npm run dev -- --port 5174.':error.message);process.exitCode=1;});
server.listen(port,'127.0.0.1',()=>console.log(`DATS Office: http://127.0.0.1:${port}\nEdit file lalu refresh browser. Ctrl+C untuk berhenti.`));
