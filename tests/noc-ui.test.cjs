'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {JSDOM}=require('jsdom'),root=path.resolve(__dirname,'../dist');
test('NOC UI: login, CEO divisions, two human confirmations, escaped reports and unchanged simulation storage',async()=>{
 const dom=new JSDOM(fs.readFileSync(path.join(root,'index.html'),'utf8'),{url:'http://127.0.0.1:5173',runScripts:'outside-only'}),w=dom.window,d=w.document,calls=[];let logged=false,configured=true,sequence=0;const plans=[];
 w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};w.HTMLDialogElement.prototype.close=function(){this.open=false;this.dispatchEvent(new w.Event('close'));};
 w.localStorage.setItem('dats-office-v2','simulation-state-sentinel');
 class Socket{static OPEN=1;constructor(url){this.url=url;this.readyState=1;setTimeout(()=>{this.onopen?.();if(url.endsWith('/ws/monitor'))this.onmessage?.({data:JSON.stringify([{node_id:1,status:'online',latency_ms:2}])});},0);}close(){this.readyState=3;setTimeout(()=>this.onclose?.(),0);}send(){}}
 w.WebSocket=Socket;
 let deferredLogin=null,deferredApproval=null;
 w.fetch=async(url,options={})=>{const body=options.body?JSON.parse(options.body):undefined;calls.push({url,method:options.method,body,headers:options.headers});let status=200,data={};
  if(url==='/api/noc/config')data={configured,manual_url:'http://100.64.0.1:7777',totp_enabled:true,captcha_enabled:false};
  else if(url==='/api/noc/session'){status=logged?200:401;data={authenticated:logged,csrf:'local-csrf'};}
  else if(url==='/api/noc/login'){if(deferredLogin)await deferredLogin;logged=true;data={authenticated:true,csrf:'local-csrf'};}
  else if(url==='/api/noc/logout'){logged=false;data={authenticated:false};}
  else if(url==='/api/noc/proxy/api/nodes')data=[{id:1,display_name:'VPS <img src=x>',hostname:'test',status:'online',role:'test',layer:'guest'}];
  else if(url==='/api/noc/ceo/status')data={configured:true};
  else if(url==='/api/noc/ceo/plans'&&options.method==='POST'){data={id:'plan-'+(++sequence),title:body.title,requires_commander:body.path.endsWith('noc-key')&&body.body.apply};plans.push({...data,method:body.method,path:body.path,status:'planned',created:Date.now()});}
  else if(url==='/api/noc/ceo/plans')data={plans};
  else if(url==='/api/noc/approvals'){if(deferredApproval)await deferredApproval;data={id:'approval-'+sequence,node_id:1,operation:'POST '+body.path};}
  else if(url.includes('/confirm'))data={approved:body.stage===2};
  else if(url==='/api/noc/ceo/request')data={reply:'CEO <img src=x onerror=alert(1)>',model:'test-model',division:body.division,plan:body.division==='production'?{id:'oracle-plan',title:'Metrics',requires_commander:false,expires:Date.now()+300000,operation:{method:'GET',path:'/api/nodes/1/metrics',body:{},nodeId:1}}:null};
  else if(url.endsWith('/metrics'))data={node_id:1,cpu_pct:12,mem_pct:34,status:'online'};
  else if(url.endsWith('/noc-key'))data={node_id:1,outcome:'SUCCESS'};
  return {ok:status<400,status,json:async()=>data};
 };
 w.eval(fs.readFileSync(path.join(root,'noc.js'),'utf8'));
 const click=s=>{const e=d.querySelector(s);assert(e,'Missing '+s);e.focus();e.click();return e;};
 const until=async(fn)=>{for(let i=0;i<100;i++){if(fn())return;await new Promise(r=>setTimeout(r,5));}throw Error('UI condition timeout');};
 const submit=s=>d.querySelector(s).dispatchEvent(new w.Event('submit',{cancelable:true,bubbles:true}));
 try{
  assert(d.querySelector('#noc-dialog').hidden===false);assert.equal(d.querySelector('#noc-dialog').open,false);
  const opener=click('.noc-launch');await until(()=>d.querySelector('#noc-message').textContent.includes('Masuk menggunakan'));
  const password=d.querySelector('#noc-login-form [name="password"]');password.value='test-password';d.querySelector('[name="totp_code"]').value='123456';submit('#noc-login-form');
  await until(()=>!d.querySelector('#noc-workspace').hidden&&d.querySelector('[data-noc-node]'));await new Promise(r=>setTimeout(r,15));
  assert.equal(password.value,'');assert.equal(d.querySelector('#noc-nodes img'),null);assert(d.querySelector('#noc-nodes').textContent.includes('<img'));
  click('[data-noc-tab="security"]');await new Promise(r=>setTimeout(r,10));click('[data-noc-action="key-apply"]');await until(()=>d.querySelector('#noc-approval-dialog').open);
  assert(d.querySelector('#noc-approval-body').textContent.includes('"apply": true'));
  const writes=()=>calls.filter(c=>c.url==='/api/noc/proxy/api/nodes/1/noc-key'&&c.body?.apply);
  assert.equal(writes().length,0);submit('#noc-approval-form');await until(()=>!d.querySelector('#noc-ack-label').hidden);assert.equal(writes().length,0);
  d.querySelector('#noc-ack').value='SAYA TAHU RISIKO';submit('#noc-approval-form');await until(()=>writes().length===1);await new Promise(r=>setTimeout(r,15));assert.equal(writes()[0].headers['X-NOC-CSRF'],'local-csrf');assert(writes()[0].headers['X-NOC-Approval']);assert(writes()[0].headers['X-NOC-Plan']);
  const approvalOpener=click('[data-noc-action="key-apply"]');await until(()=>d.querySelector('#noc-approval-dialog').open);click('#noc-approval-cancel');await until(()=>d.querySelector('#noc-message').textContent.includes('menolak'));assert.equal(writes().length,1);assert.equal(d.activeElement,approvalOpener);
  d.querySelector('#noc-ceo-goal').value='Cek metrik VPS';submit('#noc-ceo-form');await until(()=>d.querySelector('[data-noc-oracle]'));assert.equal(d.querySelector('#noc-ceo-reply img'),null);assert(d.querySelector('#noc-ceo-reply').textContent.includes('<img'));
  click('[data-noc-oracle]');await until(()=>d.querySelector('#noc-message').textContent.includes('rencana CEO diterima'));assert(calls.some(c=>c.url.endsWith('/metrics')&&c.headers['X-NOC-Plan']==='oracle-plan'));
  d.querySelector('#noc-division').value='development';submit('#noc-ceo-form');await until(()=>calls.filter(c=>c.url==='/api/noc/ceo/request').length===2);await new Promise(r=>setTimeout(r,15));assert.equal(d.querySelector('[data-noc-oracle]'),null);assert.equal(calls.filter(c=>c.url==='/api/noc/ceo/request').at(-1).body.division,'development');
  assert.equal(w.localStorage.length,1);assert.equal(w.localStorage.getItem('dats-office-v2'),'simulation-state-sentinel');
  // A delayed approval may not open over a closed NOC panel or run its operation.
  click('[data-noc-tab="security"]');await new Promise(r=>setTimeout(r,10));let releaseApproval;
  deferredApproval=new Promise(r=>{releaseApproval=r;});const approvalCount=calls.filter(c=>c.url==='/api/noc/approvals').length;
  click('[data-noc-action="key-apply"]');await until(()=>calls.filter(c=>c.url==='/api/noc/approvals').length>approvalCount);click('#noc-close');releaseApproval();deferredApproval=null;await new Promise(r=>setTimeout(r,15));assert.equal(d.querySelector('#noc-approval-dialog').open,false);assert.equal(writes().length,1);
  click('.noc-launch');await until(()=>d.querySelector('#noc-message').textContent.includes('Inventaris diterima'));await new Promise(r=>setTimeout(r,15));
  click('#noc-logout');await until(()=>!d.querySelector('#noc-login-area').hidden);assert.equal(d.querySelector('#noc-ceo-reply').textContent,'');
  // Login finishing after close must not expose a hidden workspace. Reopen checks the actual session.
  let releaseLogin;deferredLogin=new Promise(r=>{releaseLogin=r;});password.value='test-password';submit('#noc-login-form');await until(()=>calls.filter(c=>c.url==='/api/noc/login').length===2);
  click('#noc-close');assert.equal(password.value,'');assert(d.querySelector('#noc-workspace').hidden);click('.noc-launch');assert(d.querySelector('#noc-message').textContent.includes('Menunggu permintaan sebelumnya'));
  releaseLogin();deferredLogin=null;await until(()=>!d.querySelector('#noc-workspace').hidden);await new Promise(r=>setTimeout(r,15));click('#noc-logout');await until(()=>!d.querySelector('#noc-login-area').hidden);
  click('#noc-close');assert.equal(d.querySelector('#noc-dialog').open,false);assert.equal(d.activeElement,opener);
  configured=false;click('.noc-launch');await until(()=>d.querySelector('#noc-login-submit').disabled);assert(d.querySelector('#noc-message').textContent.includes('NOC_BASE_URL'));
 }finally{dom.window.close();}
});
