'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {JSDOM}=require('jsdom'),root=path.resolve(__dirname,'../dist'),dom=new JSDOM('<button id="factory-open">Factory</button><dialog id="dialog"><div id="dialog-content"></div></dialog>',{url:'https://dats.test',runScripts:'outside-only'}),w=dom.window,d=w.document;
w.HTMLDialogElement.prototype.showModal=function(){this.open=true};w.HTMLDialogElement.prototype.close=function(){this.open=false};
const spec={displayName:'Writer',mission:'Write docs',instructions:'Use evidence',soul:'You are writer',modelPreset:'dashboard-low',deliverables:['Review']};
let employee={id:'writer-1',templateId:'technical-writer',revision:1,lifecycle:'active',activeVersion:1,nextVersion:2,candidate:null,versions:[{version:1,spec,digest:'v1',evaluation:{passed:true}}],tasks:[],runtimeStatus:'unverified'};
let snapshot={catalog:[{id:'technical-writer',displayName:'Technical Writer',division:'development'}],employees:[],combos:['dashboard-low','dashboard-medium','dashboard-high','dashboard-ceo-oracle']};const calls=[];
const settle=()=>new Promise(r=>setTimeout(r,10));
function json(data,status=200){return {ok:status<400,status,json:async()=>data};}
w.fetch=async(url,options={})=>{calls.push({url,options});if(url==='/api/auth/session')return json({csrf:'csrf'});if(options.method==='GET')return url.endsWith('/factory')?json(snapshot):json(employee);const body=JSON.parse(options.body||'{}');if(url.endsWith('/employees')&&options.method==='POST'){employee={...employee,id:body.id,revision:0,lifecycle:'draft',candidate:{version:1,spec,digest:'candidate',evaluation:null},versions:[],tasks:[]};snapshot.employees.push(employee);return json(employee);}
 if(url.endsWith('/writer-1')&&options.method==='PATCH'){employee={...employee,revision:employee.revision+1,candidate:{version:2,spec:{...spec,...body.patch},digest:'candidate-2',evaluation:null}};snapshot.employees[0]=employee;return json(employee);}
 if(url.endsWith('/evaluate')){employee={...employee,revision:employee.revision+1,candidate:{...employee.candidate,evaluation:{passed:true}}};snapshot.employees[0]=employee;return json(employee);}
 if(url.endsWith('/activate')){employee={...employee,revision:employee.revision+1,lifecycle:'active',activeVersion:employee.candidate.version,versions:[...employee.versions,employee.candidate],candidate:null};snapshot.employees[0]=employee;return json(employee);}
 return json({error:'unexpected'},404);};
w.eval(fs.readFileSync(path.join(root,'factory-ui.js'),'utf8'));
async function run(){try{
 d.querySelector('#factory-open').click();await settle();assert(d.querySelector('#factory-dialog-panel'),'Factory UI opens from its button');
 assert(d.querySelector('#factory-template'),'Templates load from backend');assert(d.querySelector('#factory-create-form [name=displayName]'),'Commander can name a new hire');d.querySelector('#factory-create-form [name=displayName]').value='Budi Writer';
 d.querySelector('#factory-create-form [name=id]').value='writer-1';d.querySelector('#factory-create-form').dispatchEvent(new w.SubmitEvent('submit',{bubbles:true,cancelable:true}));await settle();
 assert(calls.some(c=>c.url==='/api/office/factory/employees'&&c.options.method==='POST'&&JSON.parse(c.options.body).displayName==='Budi Writer'));assert.match(d.querySelector('#factory-list').textContent,/Lv 1\/999/);assert.match(d.querySelector('#factory-list').textContent,/0 XP/);
 d.querySelector('#factory-profile-form [name=soul]').value='Updated writer soul';d.querySelector('#factory-profile-form').dispatchEvent(new w.SubmitEvent('submit',{bubbles:true,cancelable:true}));await settle();
 assert(calls.some(c=>c.url.endsWith('/writer-1')&&c.options.method==='PATCH'));assert(d.querySelector('[data-factory-evaluate]'));
 d.querySelector('[data-factory-evaluate]').click();await settle();d.querySelector('[data-factory-activate]').click();await settle();
 assert.equal(employee.lifecycle,'active');assert(calls.every(c=>!c.options.method||c.options.method==='GET'||c.options.headers?.['X-DATS-CSRF']==='csrf'),'Mutations carry Commander CSRF');assert(!d.querySelector('[data-factory-delete]'),'No history deleting action');
 console.log('PASS factory UI: server-backed catalog, create/edit candidate, evaluate/activate, CSRF mutation, and no history deletion.');
}catch(e){console.error(e);process.exitCode=1;}finally{dom.window.close();}}
run();
