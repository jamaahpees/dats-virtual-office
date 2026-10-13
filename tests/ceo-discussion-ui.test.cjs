const {JSDOM}=require('jsdom'),fs=require('fs'),assert=require('node:assert/strict');
const dir=require('node:path').resolve(__dirname,'../dist')+require('node:path').sep;
const dom=new JSDOM(fs.readFileSync(dir+'index.html','utf8'),{url:'https://dats.test',runScripts:'outside-only'}),w=dom.window,d=w.document,calls=[];
w.scrollTo=()=>{};w.fetch=(url,options={})=>{
 if(url==='assets/office-config.json')return Promise.resolve({ok:true,json:async()=>JSON.parse(fs.readFileSync(dir+'assets/office-config.json'))});
 if(url==='/api/auth/session')return Promise.resolve({ok:false,status:401,json:async()=>({})});
 assert.equal(url,'/api/router/chat');assert.equal(options.method,'POST');
 return new Promise((resolve,reject)=>calls.push({body:JSON.parse(options.body),resolve,reject}));
};
w.HTMLDialogElement.prototype.showModal=function(){this.open=true};w.HTMLDialogElement.prototype.close=function(){this.open=false};
w.eval(fs.readFileSync(dir+'office-core.js','utf8'));w.eval(fs.readFileSync(dir+'app.js','utf8')+`;window.getCore=()=>core;viewer={updateDesk(){},resume(){},pause(){},camera(){},focusAgent(){},quality(){},activity(){return true}};`);
setTimeout(async()=>{try{
 const c=w.getCore(),click=s=>{const el=d.querySelector(s);assert(el,'Missing '+s);el.click();return el;};
 click('.ceo-launcher');click('[data-command-tab="discussion"]');assert(!d.querySelector('#command-discussion').hidden);assert.equal(d.activeElement.id,'ceo-discussion-message');
 const form=d.querySelector('#ceo-discussion-form'),input=d.querySelector('#ceo-discussion-message');input.value='Rancang aplikasi baru <img src=x onerror=alert(1)>';const pending=form.onsubmit({preventDefault(){},currentTarget:form});
 assert.equal(c.s.requests.length,0);assert.equal(c.s.tasks.length,0);assert.equal(c.s.chats.ceo.length,0);assert.equal(c.s.chats.ceoDiscussion.length,1);assert.equal(calls.length,1);assert(calls[0].body.prompt.includes('di luar production'));assert(calls[0].body.prompt.includes('Jangan membuat atau menjalankan task'));
 calls[0].resolve({ok:true,status:200,json:async()=>({reply:'Usulan <img src=x onerror=alert(1)>',model:'oracle-discussion'})});await pending;
 assert.equal(c.s.requests.length,0);assert.equal(c.s.tasks.length,0);assert.equal(c.s.chats.ceoDiscussion.length,2);assert(d.querySelector('#ceo-discussion-thread').textContent.includes('Usulan <img src=x onerror=alert(1)>'));assert.equal(d.querySelector('#ceo-discussion-thread img'),null);assert(!form.hasAttribute('aria-busy'));
 console.log('PASS CEO discussion UI: isolated room, Oracle consultation, escaped content, no production task or approval side effects.');
}catch(e){console.error(e);process.exitCode=1;}finally{dom.window.close();}},100);
