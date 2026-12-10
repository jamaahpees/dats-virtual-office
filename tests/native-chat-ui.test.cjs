'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{JSDOM}=require('jsdom');
const code=fs.readFileSync(path.join(__dirname,'../dist/office-chat.js'),'utf8'),wait=()=>new Promise(resolve=>setTimeout(resolve,15));
const response=(data,status=200)=>({ok:status<400,status,json:async()=>data});
function fixture(t,upstream,prepare){
 const dom=new JSDOM('<dialog open><p id="chat-status" role="status"></p><div id="chat-history"></div><form id="chat-form"><textarea name="message"></textarea><input name="files" type="file" multiple><button type="submit">Kirim</button></form></dialog>',{url:'http://127.0.0.1:12801',runScripts:'outside-only'}),w=dom.window,d=w.document,calls=[];
 w.datsCsrf='fixture-csrf';w.fetch=async(url,options={})=>{calls.push({url,options});return upstream(url,options);};if(prepare)prepare(w);w.eval(code);
 t.after(()=>{w.dispatchEvent(new w.Event('pagehide'));w.close();});return {w,d,calls,ui:w.OfficeChatUI};
}
test('network retry keeps one request ID and renders only the confirmed escaped response',async t=>{
 let posts=0;const h=fixture(t,async(url,options)=>{assert.equal(url,'/api/office/chat/employee-1');if(++posts===1)throw Error('offline');return response({messages:[{role:'assistant',text:'Native <img src=x>'}],reply:{text:'Native <img src=x>'}});});
 await assert.rejects(()=>h.ui.send('employee-1','Immutable text'));assert.equal(h.calls.length,1);await h.ui.send('employee-1','Immutable text');
 assert.match(h.calls[0].options.headers['X-DATS-Request-ID'],/^[A-Za-z0-9_-]{8,100}$/);assert.equal(h.calls[0].options.headers['X-DATS-Request-ID'],h.calls[1].options.headers['X-DATS-Request-ID']);assert.equal(h.calls[0].options.body,h.calls[1].options.body);assert.equal(h.d.querySelector('#chat-history img'),null);assert.match(h.d.querySelector('#chat-history').textContent,/Native <img/);
});
test('CSRF refresh retries the same stable chat request and immutable body',async t=>{
 let posts=0;const h=fixture(t,async(url)=>{if(url==='/api/auth/session')return response({csrf:'refreshed'});return ++posts===1?response({error:'CSRF'},403):response({messages:[],reply:{text:'OK'}});});
 await h.ui.send('employee-1','CSRF retry');const calls=h.calls.filter(c=>c.url==='/api/office/chat/employee-1');assert.equal(calls.length,2);assert.ok(calls[0].options.headers['X-DATS-Request-ID']);assert.equal(calls[0].options.headers['X-DATS-Request-ID'],calls[1].options.headers['X-DATS-Request-ID']);assert.equal(calls[0].options.body,calls[1].options.body);assert.equal(calls[1].options.headers['X-DATS-CSRF'],'refreshed');
});
test('concurrent retries share one submission and unresolved payload cannot be replaced',async t=>{
 let resolve;const h=fixture(t,()=>new Promise(done=>{resolve=done;}));const first=h.ui.send('employee-1','Same'),retry=h.ui.send('employee-1','Same');await wait();assert.equal(h.calls.length,1);
 await assert.rejects(()=>h.ui.send('employee-1','Changed'),/sebelumnya|belum pasti/i);assert.equal(h.calls.length,1);resolve(response({messages:[],reply:{text:'OK'}}));await Promise.all([first,retry]);
 const previous=h.calls[0].options.headers['X-DATS-Request-ID'],next=h.ui.send('employee-1','Next');await wait();assert.notEqual(h.calls[1].options.headers['X-DATS-Request-ID'],previous);resolve(response({messages:[],reply:{text:'OK'}}));await next;
});
test('loading a failed native source restores an explicit same-ID retry without dispatch',async t=>{
 const source={id:'source-1',role:'user',text:'Recovered source',status:'failed',retryable:true,requestId:'recovered-request-0001',attachmentIds:[]};const h=fixture(t,async(url,options)=>options.method==='POST'?response({messages:[source,{role:'assistant',text:'Confirmed',replyTo:source.id}],reply:{text:'Confirmed'}}):response({messages:[source]}));
 await h.ui.load('employee-1');assert.equal(h.calls.length,1);assert.equal(h.d.querySelector('textarea').value,source.text);assert.match(h.d.querySelector('#chat-status').textContent,/request.*sama|pesan.*sama/i);
 await h.ui.send('employee-1',source.text);assert.equal(h.calls[1].options.headers['X-DATS-Request-ID'],source.requestId);
});
test('retry reuses already uploaded files and keeps the original attachment IDs',async t=>{
 let posts=0;const h=fixture(t,async(url)=>{if(url==='/api/office/attachments')return response({id:'attachment-1'});return ++posts===1?response({error:'uncertain'},503):response({messages:[],reply:{text:'Confirmed'}});}),file=new h.w.File(['private content'],'brief.txt');
 await assert.rejects(()=>h.ui.send('employee-1','Read attachment',[file]));await h.ui.send('employee-1','Read attachment',[file]);
 assert.equal(h.calls.filter(c=>c.url==='/api/office/attachments').length,1);const sends=h.calls.filter(c=>c.url==='/api/office/chat/employee-1');assert.equal(sends[0].options.body,sends[1].options.body);assert.deepEqual(JSON.parse(sends[1].options.body).attachmentIds,['attachment-1']);
});
test('unsupported native attachments remain uploaded and a corrected text request gets a new ID',async t=>{
 let posts=0;const h=fixture(t,async url=>url==='/api/office/attachments'?response({id:'attachment-1'}):++posts===1?response({error:'Native chat hanya mendukung teks; lampiran tetap tersimpan.'},415):response({messages:[],reply:{text:'Text accepted'}})),file=new h.w.File(['private content'],'brief.txt');
 await assert.rejects(()=>h.ui.send('employee-1','Read attachment',[file]),error=>error.status===415);await h.ui.send('employee-1','Text only');
 const sends=h.calls.filter(c=>c.url==='/api/office/chat/employee-1');assert.notEqual(sends[0].options.headers['X-DATS-Request-ID'],sends[1].options.headers['X-DATS-Request-ID']);assert.deepEqual(JSON.parse(sends[0].options.body).attachmentIds,['attachment-1']);assert.deepEqual(JSON.parse(sends[1].options.body).attachmentIds,[]);assert.equal(h.calls.filter(c=>c.options.method==='DELETE').length,0);
});
test('pagehide aborts sending and rejects a late response without visual success',async t=>{
 let resolve,signal;const timers=new Set(),h=fixture(t,(url,options)=>{signal=options.signal;return new Promise(done=>{resolve=done;});},w=>{
  const schedule=w.setTimeout.bind(w),cancel=w.clearTimeout.bind(w);w.setTimeout=(callback,delay,...args)=>{const id=schedule(callback,delay,...args);if(delay===100000)timers.add(id);return id;};w.clearTimeout=id=>{timers.delete(id);cancel(id);};
 });
 const pending=h.ui.send('employee-1','Long chat');await wait();assert.ok(signal);assert.equal(timers.size,1);h.w.dispatchEvent(new h.w.Event('pagehide'));assert.equal(signal.aborted,true);resolve(response({messages:[{role:'assistant',text:'Too late'}],reply:{text:'Too late'}}));await assert.rejects(()=>pending);assert.equal(timers.size,0);assert.ok(!h.d.querySelector('#chat-history').textContent.includes('Too late'));
});
test('late loading of another employee cannot overwrite the active chat panel',async t=>{
 let finishA;const h=fixture(t,url=>url.endsWith('/employee-a')?new Promise(resolve=>{finishA=resolve;}):response({messages:[{role:'assistant',text:'Employee B'}]}));
 h.ui.bindAgent('employee-a');h.ui.bindAgent('employee-b');await wait();finishA(response({messages:[{role:'assistant',text:'Employee A stale'}]}));await wait();assert.match(h.d.querySelector('#chat-history').textContent,/Employee B/);assert.ok(!h.d.querySelector('#chat-history').textContent.includes('Employee A stale'));
});
