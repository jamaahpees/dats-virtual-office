'use strict';
(()=>{
 const $=selector=>document.querySelector(selector),html=(tag,attrs={},text='')=>{const el=document.createElement(tag);for(const[k,v]of Object.entries(attrs))if(v!==undefined)el.setAttribute(k,v);el.textContent=text;return el;};
 let csrf=window.datsCsrf||'',activeAgent=null,loadRevision=0;const pending=new Map(),controllers=new Set();
 function active(signal){if(signal?.aborted)throw Error('Pemantauan chat dihentikan; kirim ulang request yang sama.');}
 function nextRequestId(){if(typeof crypto.randomUUID==='function')return crypto.randomUUID();return 'chat-'+Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');}
 function operation(timeout=100000){const controller=new AbortController();controllers.add(controller);const timer=setTimeout(()=>controller.abort(),timeout);return {signal:controller.signal,finish(){clearTimeout(timer);controllers.delete(controller);}};}
 async function refreshCsrf(signal){try{const r=await fetch('/api/auth/session',{credentials:'same-origin',cache:'no-store',signal});active(signal);if(r.ok){const data=await r.json();active(signal);if(typeof data.csrf==='string'&&data.csrf)csrf=window.datsCsrf=data.csrf;}}catch{}return csrf;}
 async function request(url,options={}){
  const method=options.method||'GET',headers={...(options.headers||{})};active(options.signal);
  if(!['GET','HEAD'].includes(method)){if(!csrf)await refreshCsrf(options.signal);active(options.signal);if(csrf)headers['X-DATS-CSRF']=csrf;}
  let response=await fetch(url,{credentials:'same-origin',cache:'no-store',...options,headers});active(options.signal);
  if(response.status===403&&!['GET','HEAD'].includes(method)){const token=await refreshCsrf(options.signal);active(options.signal);if(token){headers['X-DATS-CSRF']=token;response=await fetch(url,{credentials:'same-origin',cache:'no-store',...options,headers:{...headers}});active(options.signal);}}
  const data=await response.json().catch(()=>({error:'Respons server tidak valid.'}));active(options.signal);
  if(!response.ok)throw Object.assign(Error(data?.error||'Permintaan chat gagal (HTTP '+response.status+').'),{status:response.status});
  if(!data||typeof data!=='object'||Array.isArray(data))throw Error('Respons server tidak valid.');return data;
 }
 function renderMessages(container,messages){container.replaceChildren();for(const message of messages||[]){const article=html('article',{class:'office-chat-message '+(message.role==='user'?'from-commander':'from-agent')});const head=html('header',{},message.role==='user'?'Commander':message.model||'Agent');const text=html('p',{},message.text||'');article.append(head,text);for(const id of message.attachmentIds||[]){const link=html('a',{href:'/api/office/attachments/'+encodeURIComponent(id),download:''},'Unduh lampiran');article.append(link);}if(message.status==='failed')article.append(html('small',{class:'chat-error'},message.requestId?(message.retryable===false?'Jawaban tidak tersedia; request ditolak atau dihentikan.':'Status request belum pasti. Kirim ulang request yang sama.'):'Belum terkirim ke Hermes.'));container.append(article);}}
 async function load(agentId){
  activeAgent=agentId;const revision=++loadRevision,container=$('#chat-history'),status=$('#chat-status');if(!container)return;
  const loading=operation(10000),current=()=>revision===loadRevision&&activeAgent===agentId&&$('#chat-history')===container;status.textContent='Memuat sesi Hermes…';
  try{
   const data=await request('/api/office/chat/'+encodeURIComponent(agentId),{signal:loading.signal});if(!current())return;if(!Array.isArray(data.messages))throw Error('Riwayat chat tidak valid.');
   renderMessages(container,data.messages);status.textContent='Sesi persisten Hermes · '+data.messages.length+' pesan';container.scrollTop=container.scrollHeight;
   const source=data.messages.find(m=>m.role==='user'&&['failed','sending'].includes(m.status)&&m.retryable!==false&&typeof m.requestId==='string'&&/^[A-Za-z0-9_-]{8,100}$/.test(m.requestId)&&typeof m.text==='string'&&m.text.length<=4000&&!data.messages.some(reply=>reply.role==='assistant'&&reply.replyTo===m.id));
   if(source&&!pending.has(agentId)&&Array.isArray(source.attachmentIds)&&source.attachmentIds.length<=10&&source.attachmentIds.every(id=>typeof id==='string'))pending.set(agentId,{requestId:source.requestId,text:source.text,files:[],uploaded:source.attachmentIds.map(id=>({id}))});
   const retry=pending.get(agentId);if(retry){const input=$('#chat-form')?.elements.message;if(input&&!input.value)input.value=retry.text;status.textContent='Status request sebelumnya belum pasti. Kirim ulang pesan yang sama untuk rekonsiliasi.';}
  }catch(error){if(current())status.textContent=error.message;}finally{loading.finish();}
 }
 async function upload(file,signal){return request('/api/office/attachments',{method:'POST',headers:{'Content-Type':'application/octet-stream','X-DATS-FILENAME':encodeURIComponent(file.name)},body:file,signal});}
 async function send(agentId,text,files=[]){
  const status=$('#chat-status'),container=$('#chat-history');let entry=pending.get(agentId);
  if(entry&&(entry.text!==text||entry.files.length!==files.length||entry.files.some((file,i)=>file!==files[i])))throw Error('Request sebelumnya belum pasti. Kirim ulang pesan dan lampiran yang sama dahulu.');
  if(entry?.promise)return entry.promise;
  if(!entry){entry={requestId:nextRequestId(),text,files:[...files],uploaded:[]};pending.set(agentId,entry);}
  const sending=operation(),current=()=>$('#chat-history')===container&&(!activeAgent||activeAgent===agentId);if(current())status.textContent='Mengirim pesan ke Hermes…';
  const run=async()=>{
   try{
    for(let i=entry.uploaded.length;i<entry.files.length;i++)entry.uploaded.push(await upload(entry.files[i],sending.signal));
    const data=await request('/api/office/chat/'+encodeURIComponent(agentId),{method:'POST',headers:{'Content-Type':'application/json','X-DATS-Request-ID':entry.requestId},body:JSON.stringify({text:entry.text,attachmentIds:entry.uploaded.map(x=>x.id)}),signal:sending.signal});
    if(!Array.isArray(data.messages))throw Error('Riwayat chat tidak valid.');pending.delete(agentId);
    if(current()){renderMessages(container,data.messages);container.scrollTop=container.scrollHeight;status.textContent='Terkirim · sesi Hermes tersimpan';}return data;
   }catch(error){if([400,409,413,415].includes(error.status))pending.delete(agentId);if(current())status.textContent=error.message;throw error;}
   finally{sending.finish();delete entry.promise;}
  };
  entry.promise=run();return entry.promise;
 }
 function bindAgent(agentId){load(agentId);const form=$('#chat-form');if(!form)return;form.onsubmit=async event=>{event.preventDefault();const input=form.elements.message,fileInput=form.elements.files,files=[...fileInput.files],text=input.value.trim();if(!text&&!files.length)return;const button=form.querySelector('button[type="submit"]');button.disabled=input.disabled=fileInput.disabled=true;try{await send(agentId,text||'Tolong tinjau lampiran yang didukung.',files);if(form.isConnected&&activeAgent===agentId)form.reset();}catch(error){window.dispatchEvent(new CustomEvent('office-chat-error',{detail:error.message}));}finally{button.disabled=input.disabled=fileInput.disabled=false;const dialog=form.closest('dialog'),pane=form.closest('.agent-pane');if(form.isConnected&&activeAgent===agentId&&(!dialog||dialog.open)&&(!pane||!pane.hidden))input.focus();}};}
 window.addEventListener('pagehide',()=>{for(const controller of controllers)controller.abort();});
 async function loadSettings(){return request('/api/office/chat/settings');}
 async function saveSettings(patch){return request('/api/office/chat/settings',{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(patch)});}
 async function saveAgent(agentId,patch){return request('/api/office/chat/agents/'+encodeURIComponent(agentId),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(patch)});}
 window.OfficeChatUI={request,renderMessages,load,send,bindAgent,loadSettings,saveSettings,saveAgent};
})();
