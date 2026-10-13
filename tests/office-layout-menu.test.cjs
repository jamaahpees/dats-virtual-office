'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{JSDOM}=require('jsdom');
const dir=path.resolve(__dirname,'../dist'),dom=new JSDOM(fs.readFileSync(path.join(dir,'index.html'),'utf8'),{url:'http://dats.test',runScripts:'outside-only'}),w=dom.window,d=w.document;
w.scrollTo=()=>{};w.fetch=async url=>url==='assets/office-config.json'?{ok:true,json:async()=>JSON.parse(fs.readFileSync(path.join(dir,url),'utf8'))}:{ok:false};
w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};w.HTMLDialogElement.prototype.close=function(){this.open=false;};
class AudioMock{constructor(){this.listeners={};this.currentTime=0;this.duration=60;}addEventListener(k,f){(this.listeners[k]||=[]).push(f);}play(){this.paused=false;return Promise.resolve();}pause(){this.paused=true;}}
w.Audio=AudioMock;w.eval(fs.readFileSync(path.join(dir,'office-core.js'),'utf8'));w.eval(fs.readFileSync(path.join(dir,'audio-player.js'),'utf8'));
w.eval(fs.readFileSync(path.join(dir,'app.js'),'utf8')+`;window.layoutCalls=[];viewer={resume(){},pause(){},updateDesk(){},camera(){},setLayoutMode(v){return v;},getMovableList(){return [{id:'mosque',name:'Masjid',category:'mosque',visible:true,isModified:false,position:{x:1,y:2,z:3},rotationY:Math.PI/2},{id:'desk-ceo',name:'Meja CEO',category:'furniture',visible:true,isModified:false,position:{x:4,y:0,z:5},rotationY:0}];},selectMovable(id){window.layoutCalls.push(['select',id]);return true;},selectedLayoutObject(){return {id:'mosque',name:'Masjid',visible:true,position:{x:1,y:2,z:3},rotationY:Math.PI/2};},setSelectedTransform(...args){window.layoutCalls.push(['transform',...args]);return true;},saveLayout(){return true;},restoreAll(){},resetLayout(){},resetLayoutObject(){},removeSelected(){return true;},restoreObject(){return true;},moveSelected(){},elevateSelected(){},rotateSelected(){},exportLayout(){return '{}';},importLayout(){return true;}};window.testViewer=viewer;`);
const settle=()=>new Promise(resolve=>setTimeout(resolve,25)),click=id=>{const el=d.querySelector(id);assert(el,'Missing control '+id);el.click();return el;};
(async()=>{try{
 await settle();assert(d.querySelector('#layout-open'),'Base must expose a dedicated object menu button');
 click('#layout-open');await settle();assert.equal(d.querySelector('#layout-panel').hidden,false,'Object menu opens without using the View details menu');
 assert(d.querySelector('#layout-search')&&d.querySelector('#layout-category'),'Object list needs search and category filtering');
 assert(d.querySelector('#layout-x')&&d.querySelector('#layout-y')&&d.querySelector('#layout-z')&&d.querySelector('#layout-rotation'),'Object menu needs direct numeric transforms');
 const search=d.querySelector('#layout-search');search.value='meja';search.dispatchEvent(new w.Event('input',{bubbles:true}));assert.deepEqual(Array.from(d.querySelector('#layout-object-select').options).map(x=>x.value),['','desk-ceo'],'Search filters object names');
 search.value='';search.dispatchEvent(new w.Event('input',{bubbles:true}));d.querySelector('#layout-category').value='mosque';d.querySelector('#layout-category').dispatchEvent(new w.Event('change',{bubbles:true}));assert.deepEqual(Array.from(d.querySelector('#layout-object-select').options).map(x=>x.value),['','mosque'],'Category filter limits the list');
 d.querySelector('#layout-object-select').value='mosque';d.querySelector('#layout-object-select').dispatchEvent(new w.Event('change',{bubbles:true}));await settle();
 d.querySelector('#layout-x').value='7.5';d.querySelector('#layout-y').value='2';d.querySelector('#layout-z').value='-4';d.querySelector('#layout-rotation').value='90';click('#layout-apply-transform');await settle();
 assert.deepEqual(Array.from(w.layoutCalls.at(-1)),['transform',7.5,2,-4,90],'Apply sends numeric world position and degree rotation through layout manager');
 assert.match(d.querySelector('#layout-status').textContent,/belum disimpan/i,'Direct transforms mark layout dirty');
 console.log('PASS Base object menu: open, searchable/category-filtered full registry, numeric transform apply, dirty-state feedback.');
}catch(error){console.error(error);process.exitCode=1;}finally{w.close();}})();
