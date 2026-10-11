/* Live NOC controller. No upstream credentials or approvals enter OfficeCore/localStorage. */
(()=>{'use strict';
const $=s=>document.querySelector(s),dialog=$('#noc-dialog'),approvalDialog=$('#noc-approval-dialog');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const stamp=t=>new Date(t).toLocaleString('id-ID',{timeZone:'Asia/Makassar'}),ACK='SAYA TAHU RISIKO';
let csrf='',config=null,nodes=[],selected=null,tab='overview',busy=false,opener=null,health=[],healthAt=0,monitor=null,metricStream=null,terminal=null,terminalId='',terminalOutput='',terminalConnected=false,aiPlan=null,decisions=[],pendingApproval=null,captchaToken='',widget=null,receivedAt=0,generation=0,oraclePlan=null,epoch=0,reopen=false;
const confirmations={confirm_1:true,confirm_2:true,ack_text:ACK};
function message(text,error=false){$('#noc-message').textContent=text;$('#noc-message').dataset.error=String(error);}
function state(text){$('#noc-state').textContent=text;}
function clearStreams(){monitor?.close();monitor=null;metricStream?.close();metricStream=null;terminal?.close();terminal=null;terminalConnected=false;}
function unauthenticated(){generation++;cancelApproval();csrf='';nodes=[];selected=null;aiPlan=null;oraclePlan=null;health=[];healthAt=0;receivedAt=0;decisions=[];terminalOutput='';clearStreams();$('#noc-ceo-reply').textContent='';$('#noc-ceo-proposal').replaceChildren();$('#noc-workspace').hidden=true;$('#noc-login-area').hidden=false;state('BELUM TERHUBUNG');}
async function api(route,method='GET',body,extra={}){
 const response=await fetch('/api/noc'+route,{method,credentials:'same-origin',headers:{Accept:'application/json',...(method!=='GET'?{'Content-Type':'application/json','X-NOC-CSRF':csrf}:{}),...extra},body:body===undefined?undefined:JSON.stringify(body)});
 let data;try{data=await response.json();}catch{throw Error('Relay lokal tidak tersedia. Jalankan npm run dev.');}
 if(!response.ok){if(response.status===401&&route!=='/login')unauthenticated();throw Error(data.message||'NOC menolak permintaan (HTTP '+response.status+').');}return data;
}
async function guarded(fn){if(busy)return;busy=true;try{return await fn();}catch(e){if(dialog.open)message(e.message,true);}finally{busy=false;if(reopen&&dialog.open){reopen=false;initialize();}}}
function json(value){const pre=document.createElement('pre');pre.className='noc-json';pre.textContent=JSON.stringify(value,null,2);return pre;}
function result(value){if(!dialog.open||!csrf)return;$('#noc-content').querySelector('.noc-result')?.remove();const block=document.createElement('div');block.className='noc-result';block.append(json(value));$('#noc-content').append(block);}
async function plan(method,path,body,title){const active=epoch,p=await api('/ceo/plans','POST',{method,path,body,title});if(active!==epoch||!dialog.open||!csrf)throw Error('Panel atau sesi berubah. Ajukan ulang rencana CEO.');if(p.reply)$('#noc-ceo-reply').textContent=p.reply;return p;}
async function approve(operation,p){
 const active=epoch,a=await api('/approvals','POST',{...operation,plan_id:p.id});if(active!==epoch||!dialog.open||!csrf)throw Error('Panel atau sesi berubah. Approval tidak dibuka.');const returnFocus=document.activeElement;
 $('#noc-approval-target').textContent=`${p.title} · Node ${a.node_id??'NOC'} · ${a.operation}`;
 $('#noc-approval-body').textContent=JSON.stringify(operation.body,null,2);
 $('#noc-approval-step').textContent='Konfirmasi 1 dari 2. Periksa target dan seluruh parameter. CEO menunggu keputusan Anda. Approval berlaku maksimal dua menit.';
 $('#noc-ack-label').hidden=true;$('#noc-ack').value='';$('#noc-approval-submit').textContent='Konfirmasi pertama';
 approvalDialog.showModal();$('#noc-approval-cancel').focus();
 return new Promise((resolve,reject)=>{pendingApproval={a,p,stage:1,resolve,reject,returnFocus};});
}
function cancelApproval(){if(!pendingApproval)return;const pending=pendingApproval;pendingApproval=null;approvalDialog.close();pending.returnFocus?.focus({preventScroll:true});api('/ceo/plans/'+pending.p.id+'/cancel','POST',{}).catch(()=>{});pending.reject(Error('Commander menolak atau membatalkan rencana CEO.'));}
$('#noc-approval-cancel').addEventListener('click',cancelApproval);approvalDialog.addEventListener('cancel',e=>{e.preventDefault();cancelApproval();});
$('#noc-approval-form').addEventListener('submit',async e=>{
 e.preventDefault();const p=pendingApproval;if(!p)return;const button=$('#noc-approval-submit');if(button.disabled)return;button.disabled=true;
 try{const r=await api('/approvals/'+p.a.id+'/confirm','POST',{stage:p.stage,...(p.stage===2?{ack_text:$('#noc-ack').value}:{})});
  if(pendingApproval!==p)return;
  if(r.approved){pendingApproval=null;approvalDialog.close();p.returnFocus?.focus({preventScroll:true});p.resolve(p.a.id);}
  else{p.stage=2;$('#noc-approval-step').textContent='Konfirmasi 2 dari 2. Persetujuan ini hanya berlaku untuk target dan parameter yang ditampilkan. Safeguard NOC tetap berlaku.';$('#noc-ack-label').hidden=false;$('#noc-approval-submit').textContent='Setujui & lanjutkan';$('#noc-ack').focus();}
 }catch(e){$('#noc-approval-step').textContent=e.message;}finally{button.disabled=false;}
});
async function execute(path,body,title){
 const p=await plan('POST',path,body,title),operation={method:'POST',path,body};message('CEO menyiapkan '+title+'.');
 const approval=p.requires_commander?await approve(operation,p):null;
 message('CEO meneruskan operasi ke NOC. Jangan mengulang sebelum hasil diterima.');
 const data=await api('/proxy'+path,'POST',body,{'X-NOC-Plan':p.id,...(approval?{'X-NOC-Approval':approval}:{})});
 receivedAt=Date.now();message('Respons NOC diterima '+stamp(receivedAt)+'. Periksa outcome pada laporan.');return data;
}
function stream(path,protocols){return new WebSocket(`${location.protocol==='https:'?'wss:':'ws:'}//${location.host}/api/noc${path}`,protocols);}
function startMonitor(){if(monitor||!csrf||!dialog.open)return;monitor=stream('/ws/monitor');const current=monitor;
 monitor.onmessage=e=>{if(monitor!==current)return;try{const list=JSON.parse(e.data);if(!Array.isArray(list))return;health=list;healthAt=Date.now();renderNodes();if(tab==='overview'&&!busy&&!$('#noc-content .noc-result'))renderOverview();state('NOC LIVE');}catch{message('Pesan monitor NOC tidak valid.',true);}};
 monitor.onclose=()=>{if(monitor===current){monitor=null;state('STREAM TERPUTUS');message('Stream NOC terputus. Data terakhir tetap ditandai waktu; pilih Muat ulang untuk menghubungkan kembali.',true);}};
 monitor.onerror=()=>{if(monitor===current)message('Stream monitor NOC tidak tersedia.',true);};
}
function renderNodes(){const focused=document.activeElement?.dataset?.nocNode;const search=$('#noc-search').value.toLowerCase();$('#noc-nodes').innerHTML=nodes.filter(n=>`${n.display_name} ${n.hostname} ${n.role}`.toLowerCase().includes(search)).map(n=>{const h=health.find(h=>h.node_id===n.id);return `<button class="noc-node" data-noc-node="${esc(n.id)}" aria-current="${selected?.id===n.id}"><b>${esc(n.display_name||n.hostname)}</b><small>#${esc(n.id)} · ${h?esc(h.status)+' · monitor':esc(n.status)+' · inventaris'}</small></button>`;}).join('')||'<p class="noc-note">Tidak ada VPS yang cocok.</p>';if(focused!==undefined)Array.from($('#noc-nodes').querySelectorAll('[data-noc-node]')).find(b=>b.dataset.nocNode===focused)?.focus({preventScroll:true});}
function heading(){const n=selected;$('#noc-node-heading').innerHTML=n?`<h3>${esc(n.display_name||n.hostname)}</h3><p>Node #${esc(n.id)} · ${esc(n.role)} · ${esc(n.layer)}${n.parent_id?' · parent #'+esc(n.parent_id):''}</p>`:'<h3>Pilih VPS</h3><p>Inventaris berasal dari NOC production.</p>';}
function renderOverview(){if(!selected)return;const n=selected,h=health.find(h=>h.node_id===n.id);$('#noc-content').innerHTML=`<p class="noc-note">${h?'Status monitor '+esc(h.status)+' · diterima '+esc(stamp(healthAt)):'Belum ada sampel monitor untuk node ini. Status inventaris bukan bukti koneksi terbaru.'}</p><div class="noc-cards"><article class="noc-card"><span>Node NOC</span><strong>#${esc(n.id)}</strong></article><article class="noc-card"><span>Latency monitor</span><strong>${h?.latency_ms!=null?esc(h.latency_ms)+' ms':'—'}</strong></article><article class="noc-card"><span>Jalur node</span><strong>${n.tailscale_ip?'Tailscale':'Inventory'}</strong></article></div><p class="noc-note">Tailscale: ${esc(n.tailscale_ip||'Tidak tercatat')}<br>Alamat publik: ${esc(n.public_ip||'Tidak tercatat')}</p><p class="noc-note">Production/NOC menjaga layanan aktif. Development mengerjakan source dan tes. Release mengelola pembaruan production dengan approval Commander.</p><div class="noc-actions"><button class="secondary" data-noc-action="telemetry">Telemetri host NOC</button><button class="secondary" data-noc-action="ai-status">Status AI NOC</button></div>`;}
function metricsView(data){if(tab!=='metrics')return;const values=[['CPU',data.cpu_pct,'%'],['Memori',data.mem_pct,'%'],['Load 1 menit',data.load_1m,''],['RAM terpakai',data.mem_used_mb,' MB'],['RX',data.net_rx_kbps,' kbps'],['TX',data.net_tx_kbps,' kbps']];$('#noc-content').innerHTML='<p class="noc-note">Sampel NOC · diterima '+esc(stamp(Date.now()))+' · '+esc(data.status)+'</p><div class="noc-cards">'+values.map(([name,v,suffix])=>`<article class="noc-card"><span>${name}</span><strong>${typeof v==='number'&&Number.isFinite(v)?esc(v.toFixed(1))+suffix:'—'}</strong></article>`).join('')+'</div>';$('#noc-content').append(json(data));}
async function renderTab(){
 metricStream?.close();metricStream=null;heading();document.querySelectorAll('[data-noc-tab]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.nocTab===tab)));const area=$('#noc-content'),n=selected,request=++generation;
 if(tab==='reports'){const r=await api('/ceo/plans');if(request!==generation)return;area.innerHTML='<p class="noc-note">Sumber: koordinator relay. Status “responded” berarti NOC memberi respons; hasil teknis mengikuti outcome NOC. Riwayat sesi hilang setelah relay restart/logout.</p>';for(const p of r.plans.slice().reverse()){const item=document.createElement('article');item.className='noc-report';item.innerHTML=`<h4>${esc(p.title)}</h4><p>${esc(p.status)} · ${esc(p.method)} ${esc(p.path)} · ${esc(stamp(p.created))}</p>`;if(p.result)item.append(json(p.result));area.append(item);}return;}
 if(!n){area.innerHTML='<p class="noc-note">Pilih VPS dari daftar.</p>';return;}
 if(tab==='overview'){renderOverview();return;}
 if(tab==='metrics'){
  area.innerHTML='<p class="noc-note">Meminta sampel NOC; pemeriksaan ini dapat membuka SSH baca-saja.</p>';
  const data=await api('/proxy/api/nodes/'+n.id+'/metrics');if(request!==generation)return;metricsView(data);
  if(!dialog.open)return;metricStream=stream('/ws/nodes/'+n.id+'/metrics');const current=metricStream;current.onmessage=e=>{if(metricStream!==current||selected?.id!==n.id)return;try{metricsView(JSON.parse(e.data));}catch{message('Sampel metrik tidak valid.',true);}};current.onclose=()=>{if(metricStream===current){metricStream=null;message('Stream metrik terputus. Sampel yang ditampilkan merupakan data terakhir.',true);}};return;
 }
 if(tab==='security'){
  area.innerHTML='<p class="noc-note">CVE dan preview kunci memakai pemeriksaan baca-saja. Apply akan menulis ke VPS dan wajib keputusan Commander.</p><div class="noc-actions"><button class="secondary" data-noc-action="cve">Ambil laporan CVE</button><button class="secondary" data-noc-action="scan">Minta CEO scan ulang</button><button class="secondary" data-noc-action="ai-plan">Minta CEO rencana AI</button><button class="secondary" data-noc-action="key-preview">Preview enrollment kunci</button><button class="secondary" data-noc-action="key-status">Status kunci NOC</button></div><div class="noc-actions"><button class="primary" data-noc-action="ai-apply" '+(!aiPlan?'disabled':'')+'>Ajukan apply rencana AI</button><button class="secondary" data-noc-action="key-apply">Ajukan enrollment kunci</button></div>';if(aiPlan)area.append(json(aiPlan));return;
 }
 if(tab==='pending'){
  area.innerHTML='<p class="noc-note">Memuat keputusan dari NOC…</p>';const data=await api('/proxy/api/nodes/'+n.id+'/pending');if(request!==generation)return;decisions=data.decisions||[];
  area.innerHTML='<p class="noc-note">Catatan khusus wajib. Konfirmasi keputusan dan eksekusi adalah dua operasi terpisah; masing-masing meminta keputusan Commander.</p><div class="noc-actions"><button class="secondary" data-noc-action="all-pending">Keputusan seluruh VPS</button><button class="primary" data-noc-action="execute-all">Ajukan eksekusi semua yang confirmed</button></div>'+decisions.map((d,i)=>`<article class="noc-decision"><h4>${esc(d.title||d.question||d.id)}</h4><p>${esc(d.severity)} · ${esc(d.status)} · ${esc(d.question||d.description||'')}</p><details><summary>Parameter keputusan NOC</summary><pre class="noc-json">${esc(JSON.stringify(d,null,2))}</pre></details><label class="noc-note">Catatan Commander<textarea data-noc-note="${i}" maxlength="2000" rows="2" aria-label="Catatan keputusan ${esc(d.id)}"></textarea></label><div class="noc-actions"><button class="secondary" data-noc-decision="${i}" data-decision-action="confirm">Ajukan konfirmasi</button><button class="secondary" data-noc-decision="${i}" data-decision-action="reject">Ajukan penolakan</button><button class="secondary" data-noc-decision="${i}" data-decision-action="reopen">Buka kembali</button><button class="primary" data-noc-decision="${i}" data-decision-action="execute" ${d.status!=='confirmed'?'disabled':''}>Ajukan eksekusi</button></div></article>`).join('');return;
 }
 if(tab==='terminal'){
  area.innerHTML='<p class="noc-note">Terminal Commander per baris. CEO mengajukan setiap perintah; koneksi dan input memerlukan approval. Broadcast dan input bebas dinonaktifkan. Output terminal tidak membuktikan exit status.</p><div class="noc-actions"><button class="secondary" data-noc-action="terminal-open">Ajukan koneksi terminal</button><button class="secondary" data-noc-action="terminal-close">Tutup terminal</button></div><pre class="noc-terminal" id="noc-terminal-output" role="log" aria-label="Output terminal NOC"></pre><form id="noc-terminal-form" class="noc-command"><input name="command" maxlength="4096" aria-label="Satu baris perintah terminal" placeholder="Perintah yang akan diajukan CEO…" autocomplete="off" required><button class="primary" type="submit">Ajukan ke Commander</button></form>';terminalView();
 }
}
function terminalView(){const output=$('#noc-terminal-output');if(output){output.textContent=terminalOutput;output.scrollTop=output.scrollHeight;}}
function appendTerminal(text){terminalOutput=(terminalOutput+text.replace(/\x1b\[[0-?]*[ -/]*[@-~]/g,'')).slice(-100000);terminalView();}
async function loadNodes(){const active=epoch,data=await api('/proxy/api/nodes');if(active!==epoch||!dialog.open||!csrf)return;if(!Array.isArray(data))throw Error('Schema inventaris NOC tidak sesuai.');nodes=data;selected=nodes.find(n=>n.id===selected?.id)||nodes[0]||null;renderNodes();await renderTab();if(active!==epoch||!dialog.open||!csrf)return;startMonitor();state('NOC TERHUBUNG');message('Inventaris diterima dari NOC. Status terbaru mengikuti stream monitor.');}
async function connected(session){if(!dialog.open)return;const active=epoch;csrf=session.csrf;$('#noc-workspace').hidden=false;$('#noc-login-area').hidden=true;$('#noc-login-form').reset();captchaToken='';await loadNodes();if(active!==epoch||!dialog.open||!csrf)return;const h=await api('/ceo/status');if(active!==epoch||!dialog.open||!csrf)return;$('#noc-hermes-status').textContent=h.configured?'Hermes CT105 · keputusan melalui SSH/Tailscale · tools eksekusi dinonaktifkan':'Hermes belum dikonfigurasi. Operasi menunggu keputusan CEO Hermes; hubungkan adapter terlebih dahulu.';}
async function setupCaptcha(){
 $('#noc-totp-label').hidden=!config.totp_enabled;$('#noc-login-form [name="totp_code"]').required=!!config.totp_enabled;
 if(!config.captcha_enabled)return;
 if(!config.sitekey){$('#noc-login-submit').disabled=true;throw Error('Captcha NOC aktif tetapi sitekey tidak tersedia. Perbaiki konfigurasi NOC secara manual.');}
 if(!window.turnstile){await new Promise((resolve,reject)=>{let script=$('#noc-turnstile-script');if(script){script.addEventListener('load',resolve,{once:true});script.addEventListener('error',reject,{once:true});return;}script=document.createElement('script');script.id='noc-turnstile-script';script.src='https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';script.onload=resolve;script.onerror=()=>{script.remove();reject(Error('Turnstile gagal dimuat.'));};document.head.append(script);});}
 if(widget!==null)window.turnstile.remove(widget);
 widget=window.turnstile.render('#noc-turnstile',{sitekey:config.sitekey,theme:'dark',callback:t=>{captchaToken=t;},'expired-callback':()=>{captchaToken='';},'error-callback':()=>{captchaToken='';message('Turnstile gagal. Host dashboard lokal harus diizinkan pada konfigurasi sitekey NOC.',true);}});
}
async function open(){
 if(dialog.open)return;opener=document.activeElement;if(typeof closeOfficePanels==='function')closeOfficePanels(false);dialog.showModal();$('#noc-close').focus();
 if(busy){reopen=true;message('Menunggu permintaan sebelumnya selesai; panel akan memeriksa sesi kembali.');return;}await initialize();
}
async function initialize(){
 await guarded(async()=>{const active=epoch;message('Memeriksa relay dan autentikasi NOC…');config=await api('/config');if(active!==epoch||!dialog.open)return;
  if(!config.configured){unauthenticated();$('#noc-manual').hidden=true;$('#noc-login-submit').disabled=true;message('Set NOC_BASE_URL di .env.local, lalu jalankan ulang npm run dev.',true);return;}
  $('#noc-manual').href=config.manual_url;$('#noc-manual').hidden=false;$('#noc-login-submit').disabled=false;
  try{const s=await api('/session');if(active===epoch&&dialog.open)await connected(s);}catch(e){if(active!==epoch||!dialog.open)return;if(csrf)throw e;message('Masuk menggunakan autentikasi NOC.');await setupCaptcha();}
 });
}
const ceoLink=document.createElement('button');ceoLink.type='button';ceoLink.dataset.openNoc='';ceoLink.textContent='CEO → NOC live';ceoLink.setAttribute('aria-haspopup','dialog');document.querySelector('.ceo-suggestions')?.append(ceoLink);
document.querySelectorAll('[data-open-noc]').forEach(b=>b.addEventListener('click',open));
$('#noc-close').addEventListener('click',()=>dialog.close());dialog.addEventListener('close',()=>{epoch++;generation++;reopen=false;$('#noc-login-form').reset();captchaToken='';clearStreams();cancelApproval();opener?.focus({preventScroll:true});});
$('#noc-login-form').addEventListener('submit',e=>{e.preventDefault();guarded(async()=>{if(config?.captcha_enabled&&!captchaToken)throw Error('Selesaikan Turnstile terlebih dahulu.');const active=epoch,form=e.target,data=new FormData(form);try{const s=await api('/login','POST',{password:data.get('password'),totp_code:data.get('totp_code')||'',turnstile_token:captchaToken});if(active===epoch&&dialog.open)await connected(s);}finally{form.querySelector('[name="password"]').value='';captchaToken='';if(widget!==null&&window.turnstile)window.turnstile.reset(widget);}});});
$('#noc-refresh').addEventListener('click',()=>guarded(loadNodes));$('#noc-logout').addEventListener('click',()=>guarded(async()=>{await api('/logout','POST',{});unauthenticated();await setupCaptcha();message('Sesi NOC ditutup.');}));$('#noc-search').addEventListener('input',renderNodes);
$('#noc-ceo-form').addEventListener('submit',e=>{e.preventDefault();guarded(async()=>{
 oraclePlan=null;$('#noc-ceo-proposal').replaceChildren();$('#noc-ceo-reply').textContent='CEO Hermes sedang menyusun keputusan. Belum ada operasi NOC yang dijalankan.';
 const active=epoch,r=await api('/ceo/request','POST',{goal:$('#noc-ceo-goal').value,division:$('#noc-division').value});if(active!==epoch||!dialog.open||!csrf)return;$('#noc-ceo-reply').textContent=r.reply;$('#noc-hermes-status').textContent='Hermes CT105 · model '+r.model+' · divisi '+r.division;
 if(r.plan){oraclePlan=r.plan;const area=$('#noc-ceo-proposal'),o=r.plan.operation;const summary=document.createElement('p');summary.className='noc-note';summary.textContent=`Rencana CEO: ${o.method} ${o.path} · ${r.plan.requires_commander?'menunggu keputusan Commander':'baca/pemeriksaan'} · kedaluwarsa ${stamp(r.plan.expires)}`;area.append(summary,json(o.body));const button=document.createElement('button');button.className='primary';button.dataset.nocOracle='delegate';button.textContent='Delegasikan rencana CEO';area.append(button);}
 });});
$('#noc-ceo-proposal').addEventListener('click',e=>{if(!e.target.closest('[data-noc-oracle]'))return;guarded(async()=>{
 const p=oraclePlan;if(!p)throw Error('Rencana CEO tidak tersedia.');const o=p.operation,operation={method:o.method,path:o.path,body:o.body};
 if(o.method==='TERMINAL'&&(!terminalConnected||selected?.id!==o.nodeId))throw Error('Hubungkan terminal ke node rencana terlebih dahulu, kemudian minta keputusan CEO ulang.');
 const a=p.requires_commander?await approve(operation,p):null;oraclePlan=null;$('#noc-ceo-proposal').replaceChildren();
 if(o.method==='TERMINAL'){if(!terminalConnected||terminal?.readyState!==WebSocket.OPEN)throw Error('Terminal terputus.');terminal.send(JSON.stringify({type:'stdin',session_id:terminalId,data:o.body.command+'\r',approval_id:a,plan_id:p.id}));message('Perintah rencana CEO dikirim. Verifikasi output terminal.');return;}
 const data=await api('/proxy'+o.path,o.method,o.method==='POST'?o.body:undefined,{'X-NOC-Plan':p.id,...(a?{'X-NOC-Approval':a}:{})});
 tab='reports';await renderTab();result(data);message('Respons atas rencana CEO diterima dari NOC; periksa outcome laporan.');
 });});
dialog.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;
 if(b.dataset.nocNode){guarded(async()=>{clearStreams();selected=nodes.find(n=>String(n.id)===b.dataset.nocNode);aiPlan=null;terminalOutput='';renderNodes();await renderTab();startMonitor();});return;}
 if(b.dataset.nocTab){guarded(async()=>{tab=b.dataset.nocTab;await renderTab();});return;}
 const action=b.dataset.nocAction,decisionIndex=b.dataset.nocDecision;if(!action&&decisionIndex===undefined)return;
 guarded(async()=>{
  if(!selected)throw Error('Pilih VPS terlebih dahulu.');const n=selected,prefix='/api/nodes/'+n.id;let data;
  if(decisionIndex!==undefined){const d=decisions[Number(decisionIndex)];if(!d)throw Error('Keputusan tidak tersedia.');const next=b.dataset.decisionAction;
   if(next==='execute')data=await execute(prefix+'/pending/'+encodeURIComponent(d.id)+'/execute',confirmations,'Eksekusi keputusan '+d.id+' di '+n.display_name);
   else{const note=$(`[data-noc-note="${decisionIndex}"]`).value;if(!note.trim())throw Error('Isi catatan khusus Commander.');data=await execute(prefix+'/pending/'+encodeURIComponent(d.id),{action:next,note,...(next==='confirm'?confirmations:{})},'Keputusan '+next+' untuk '+d.id);}
   await renderTab();result(data);return;
  }
  if(action==='telemetry')data=await api('/proxy/api/telemetry/local');
  if(action==='ai-status')data=await api('/proxy/api/ai/status');
  if(action==='cve')data=await api('/proxy'+prefix+'/cve');
  if(action==='scan')data=await execute(prefix+'/cve',{},'Pemeriksaan CVE '+n.display_name);
  if(action==='ai-plan'){aiPlan=await execute(prefix+'/cve/ai-plan',{cve_ids:[]},'Rencana AI CVE '+n.display_name);await renderTab();data=aiPlan;}
  if(action==='ai-apply'){
   if(!aiPlan||aiPlan.node_id!==n.id)throw Error('Minta rencana AI untuk node ini terlebih dahulu.');const steps=(aiPlan.steps||[]).filter(s=>s.executable).map(s=>({cve_id:s.cve_id,intent:s.intent,commands:s.commands.filter(c=>c.allowed).map(c=>c.command),verify_command:s.verify_command?.command||'',rollback_commands:s.rollback_commands.filter(c=>c.allowed).map(c=>c.command),service_impact:s.service_impact,risk:s.risk}));
   if(!steps.length)throw Error('Tidak ada langkah yang lolos safeguard NOC.');data=await execute(prefix+'/cve/ai-apply',{...confirmations,steps,backup_path:aiPlan.backup_path},'Apply rencana AI '+n.display_name);aiPlan=null;await renderTab();
  }
  if(action==='key-status')data=await api('/proxy/api/noc-key/status');
  if(action==='key-preview')data=await execute(prefix+'/noc-key',{apply:false},'Preview kunci '+n.display_name);
  if(action==='key-apply')data=await execute(prefix+'/noc-key',{apply:true,...confirmations},'Enrollment kunci '+n.display_name);
  if(action==='all-pending')data=await api('/proxy/api/pending');
  if(action==='execute-all')data=await execute(prefix+'/pending/execute-all',confirmations,'Eksekusi SEMUA keputusan confirmed di '+n.display_name);
  if(action==='terminal-close'){terminal?.close();terminal=null;terminalConnected=false;appendTerminal('\n[Terminal ditutup Commander]\n');}
  if(action==='terminal-open'){
   if(terminal)throw Error('Tutup terminal sebelumnya terlebih dahulu.');const operation={method:'WS',path:'/ws/terminal',body:{node_id:n.id}},p=await plan(operation.method,operation.path,operation.body,'Koneksi terminal '+n.display_name),a=await approve(operation,p);
   terminalId=crypto.randomUUID();terminal=stream('/ws/terminal',['noc','approval.'+a,'plan.'+p.id]);const current=terminal,sessionId=terminalId;
   current.onopen=()=>current.send(JSON.stringify({type:'init',session_id:sessionId,node_id:n.id,cols:100,rows:30}));
   current.onmessage=e=>{if(current!==terminal)return;try{const m=JSON.parse(e.data);if(m.type==='stdout')appendTerminal(m.data);else{if(m.type==='connected')terminalConnected=true;if(m.type==='closed')terminalConnected=false;appendTerminal('\n['+m.type+'] '+(m.message||m.hostname||'')+'\n');}}catch{message('Pesan terminal tidak valid.',true);}};
   current.onclose=()=>{if(terminal===current){terminal=null;terminalConnected=false;appendTerminal('\n[Stream terminal terputus]\n');}};current.onerror=()=>message('Terminal NOC gagal terhubung.',true);
  }
  if(data!==undefined)result(data);
 });
});
dialog.addEventListener('submit',e=>{if(e.target.id!=='noc-terminal-form')return;e.preventDefault();guarded(async()=>{
 if(!terminalConnected||terminal?.readyState!==WebSocket.OPEN)throw Error('Terminal belum terhubung.');const n=selected,current=terminal,sessionId=terminalId,input=e.target.elements.command,command=input.value,operation={method:'TERMINAL',path:'/ws/terminal',body:{node_id:n.id,command}};
 const p=await plan(operation.method,operation.path,operation.body,'Perintah terminal '+n.display_name),a=await approve(operation,p);if(terminal!==current||!terminalConnected||current.readyState!==WebSocket.OPEN)throw Error('Terminal berubah atau terputus. Perintah tidak dikirim.');
 current.send(JSON.stringify({type:'stdin',session_id:sessionId,data:command+'\r',approval_id:a,plan_id:p.id}));input.value='';message('Perintah dikirim melalui relay. Verifikasi output terminal; protokol tidak menyediakan exit status.');
});});
setInterval(()=>{if(dialog.open&&healthAt&&Date.now()-healthAt>15000)state('DATA MONITOR BASI');},5000);
})();
