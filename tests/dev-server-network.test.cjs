'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const http=require('node:http');
const fs=require('node:fs/promises');
const path=require('node:path');
const {createOfficeServer,isAllowedClient}=require('../scripts/dev-server.cjs');

function get(port,host,extraHeaders={},pathname='/'){
 return new Promise((resolve,reject)=>http.get({host:'127.0.0.1',port,path:pathname,headers:{Host:host,...extraHeaders}},res=>{
  const chunks=[];res.on('data',chunk=>chunks.push(chunk));res.on('end',()=>resolve({status:res.statusCode,headers:res.headers,body:Buffer.concat(chunks).toString('utf8')}));
 }).on('error',reject));
}

test('Office accepts local Host and rejects public reverse-proxy Host',async t=>{
 const {server,relay,office}=createOfficeServer();
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const port=server.address().port;
 t.after(async()=>{server.closeAllConnections();await new Promise(resolve=>server.close(resolve));await office.close();await relay.close();});
 const local=await get(port,`127.0.0.1:${port}`);
 assert.equal(local.status,200);
 assert.match(local.body,/DATS/);
 const publicHost=await get(port,`dats.example.com:${port}`);
 assert.equal(publicHost.status,403);
 assert.match(publicHost.body,/Host|proxy/);
 const cloudflare=await get(port,`127.0.0.1:${port}`,{'cf-ray':'edge-request'});
 assert.equal(cloudflare.status,403);
});

test('Tailnet bind rejects forwarded proxy clients for HTTP and WebSocket guards',()=>{
 const host='100.84.59.110',port=12801;
 const request={headers:{host:`${host}:${port}`},socket:{localPort:port,remoteAddress:'100.64.0.12'}};
 assert.equal(isAllowedClient(request,host),true);
 assert.equal(isAllowedClient({...request,headers:{...request.headers,'cf-ray':'edge-id'}},host),false);
 assert.equal(isAllowedClient({...request,headers:{host:`dats.hanzserver.web.id:${port}`}},host),false);
 assert.equal(isAllowedClient({...request,socket:{...request.socket,remoteAddress:'172.16.0.4'}},host),false);
});

test('configured DATS hostname accepts only the loopback Cloudflare Tunnel peer',()=>{
 const headers={host:'dats.hanzserver.web.id','cf-ray':'edge-id','cf-connecting-ip':'203.0.113.8','x-forwarded-proto':'https'};
 const request={headers,socket:{localPort:12801,remoteAddress:'127.0.0.1'}};
 assert.equal(isAllowedClient(request,'127.0.0.1',new Set(['dats.hanzserver.web.id'])),true);
 assert.equal(isAllowedClient(request,'127.0.0.1',new Set()),false);
 assert.equal(isAllowedClient({...request,socket:{...request.socket,remoteAddress:'100.64.0.2'}},'127.0.0.1',new Set(['dats.hanzserver.web.id'])),false);
 assert.equal(isAllowedClient({...request,headers:{...headers,'x-forwarded-proto':'http'}},'127.0.0.1',new Set(['dats.hanzserver.web.id'])),false);
});

test('Cloudflare hostname reaches Commander auth only through a valid loopback tunnel request',async t=>{
 const {server,relay,office}=createOfficeServer({
  authOptions:{publicOrigin:'https://dats.hanzserver.web.id',passwordHash:''}
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const port=server.address().port;
 t.after(async()=>{server.closeAllConnections();await new Promise(resolve=>server.close(resolve));await office.close();await relay.close();});
 const host='dats.hanzserver.web.id';
 const trusted={'cf-ray':'edge-id','cf-connecting-ip':'203.0.113.8','x-forwarded-proto':'https'};
 const login=await get(port,host,trusted);
 assert.equal(login.status,503,'Cloudflare reaches Commander gate, which fails closed without configured credentials');
 const missingHeaders=await get(port,host);
 assert.equal(missingHeaders.status,403);
 const invalidClientIp=await get(port,host,{...trusted,'cf-connecting-ip':'not-an-ip'});
 assert.equal(invalidClientIp.status,403);
 const wrongHost=await get(port,'other.hanzserver.web.id',trusted);
 assert.equal(wrongHost.status,403);
});

test('dev-server serves .mp3 files with audio/mpeg Content-Type',async t=>{
 const {server,relay,office}=createOfficeServer();
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const port=server.address().port;
 t.after(async()=>{server.closeAllConnections();await new Promise(resolve=>server.close(resolve));await office.close();await relay.close();});
 const filename=`test-audio-${process.pid}-${Date.now()}.mp3`;
 const filePath=path.resolve(__dirname,'../dist',filename);
 await fs.writeFile(filePath,'dummy-mp3-binary');
 t.after(async()=>{try{await fs.unlink(filePath);}catch{}});
 const res=await get(port,`127.0.0.1:${port}`,{},`/${filename}`);
 assert.equal(res.status,200);
 assert.equal(res.headers['content-type'],'audio/mpeg');
});
