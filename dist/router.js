// Read-only model consultation, separate from OfficeCore's canonical task state.
(()=>{'use strict';
const $=s=>document.querySelector(s),form=$('#router-form'),status=$('#router-status'),answer=$('#router-answer');
if(!form||!status||!answer)return;
const button=form.querySelector('button[type="submit"]'),retry=$('#router-retry');
let pending=false;
async function request(url,options={},timeout=135000){
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeout);
 try{
  const method=(options.method||'GET').toUpperCase();
  if(!['GET','HEAD'].includes(method)){
   if(!window.datsCsrf){
    try{const s=await fetch('/api/auth/session',{credentials:'same-origin',cache:'no-store'});if(s.ok){const d=await s.json();if(d&&d.csrf)window.datsCsrf=d.csrf;}}catch{}
   }
   options={...options,headers:{...(options.headers||{}),...(window.datsCsrf?{'X-DATS-CSRF':window.datsCsrf}:{})}};
  }
  const response=await fetch(url,{...options,signal:controller.signal});
  let data;try{data=await response.json();}catch{throw Error('Respons server tidak terbaca. Coba lagi.');}
  if(!response.ok)throw Error(data.error||'Permintaan gagal. Coba lagi.');
  return data;
 }catch(error){if(error.name==='AbortError')throw Error('Waktu tunggu model habis. Coba lagi atau pilih combo lain.');throw error;}
 finally{clearTimeout(timer);}
}
async function load(){
 if(pending)return;
 retry.disabled=true;status.textContent='Memeriksa koneksi model…';
 try{
  const data=await request('/api/router/status',{cache:'no-store'},10000);
  status.textContent=data.configured?'Adapter 9router dikonfigurasi melalui CT105':'Adapter 9router belum dikonfigurasi';
  $('#router-upstream').textContent='Upstream: '+(data.upstream||'belum tersedia');
  $('#router-api').textContent='Dashboard API: '+(data.api||'/api/router/chat');
  button.disabled=!data.configured;
 }catch{status.textContent='Status 9router tidak tersedia. Periksa koneksi lagi.';button.disabled=true;}
 finally{retry.disabled=false;}
}
form.addEventListener('submit',async event=>{
 event.preventDefault();
 const combo=$('#router-combo').value,prompt=$('#router-prompt').value.trim();
 if(!prompt||pending||button.disabled)return;
 pending=true;button.disabled=true;retry.disabled=true;form.setAttribute('aria-busy','true');
 button.textContent='Menunggu…';answer.textContent='Menunggu jawaban '+combo+'…';
 try{
  const data=await request('/api/router/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({combo,prompt})});
  if(typeof data.reply!=='string'||!data.reply.trim())throw Error('Model memberikan jawaban kosong. Coba lagi atau pilih combo lain.');
  answer.textContent=`${data.combo||combo}${data.model?' · '+data.model:''}\n${data.reply}`;
 }catch(error){answer.textContent='Konsultasi gagal: '+error.message;}
 finally{
  pending=false;button.disabled=false;retry.disabled=false;button.textContent='Tanya model';form.setAttribute('aria-busy','false');
  answer.scrollTop=0;
 }
});
retry.addEventListener('click',load);
load();
})();
