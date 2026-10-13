'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{JSDOM}=require('jsdom');
const dir=path.resolve(__dirname,'../dist'),dom=new JSDOM(fs.readFileSync(path.join(dir,'index.html'),'utf8'),{url:'http://dats.test',runScripts:'outside-only'}),w=dom.window,d=w.document;
w.scrollTo=()=>{};w.fetch=async url=>url==='assets/office-config.json'?{ok:true,json:async()=>JSON.parse(fs.readFileSync(path.join(dir,url),'utf8'))}:{ok:false};
w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};w.HTMLDialogElement.prototype.close=function(){this.open=false;};
class AudioMock{constructor(){this.listeners={};this.currentTime=0;this.duration=60;}addEventListener(k,f){(this.listeners[k]||=[]).push(f);}play(){this.paused=false;return Promise.resolve();}pause(){this.paused=true;}}
w.Audio=AudioMock;w.eval(fs.readFileSync(path.join(dir,'office-core.js'),'utf8'));w.eval(fs.readFileSync(path.join(dir,'audio-player.js'),'utf8'));
w.eval(fs.readFileSync(path.join(dir,'app.js'),'utf8')+`;window.testCore=()=>core;window.testAudio=()=>datsAudioManager;window.testCalls=[];viewer={resume(){},pause(){},updateDesk(){},camera(){},focusAgent(){},mosqueReady:Promise.resolve(true),idleAgents:()=>['ceo','vps_ops'],prayer(ids){window.testCalls.push(['prayer',...ids]);return true;},cancelPrayers(){window.testCalls.push(['cancel-prayers']);return 2;},armDestination(id){window.testCalls.push(['move',id]);return true;},cancelDestination(){window.testCalls.push(['cancel-move']);},activity(id,kind){window.testCalls.push(['activity',id,kind]);return true;}};window.testViewer=viewer;`);
const settle=()=>new Promise(resolve=>setTimeout(resolve,20)),click=id=>{const el=d.querySelector(id);assert(el,'Missing control '+id);el.click();return el;};
(async()=>{try{
 await settle();const core=w.testCore(),before=JSON.stringify(core.s),audio=w.testAudio();
 assert.equal(w.datsAudioManager,audio,'Automatic prayer and demo must share the actual music player');
 await audio.play();click('#adzan-demo');await settle();assert.equal(audio.getState().adzanPlaying,true);assert.equal(audio.musicAudio.paused,true);
 click('#adzan-stop');assert.equal(audio.getState().adzanPlaying,false);assert.equal(audio.musicAudio.paused,false);
 click('#prayer-demo');await settle();assert.deepEqual(Array.from(w.testCalls[0]),['prayer','ceo','vps_ops']);assert.match(d.querySelector('#visual-status').textContent,/visual|simulasi/i);
 click('#prayer-stop');assert.deepEqual(Array.from(w.testCalls[1]),['cancel-prayers']);
 const select=d.querySelector('#visual-agent-select');assert(select);assert(select.querySelector('[value="ceo"]'));assert(select.querySelector('[value="vps_ops"]'));
 select.value='vps_ops';click('#visual-agent-move');await settle();assert.deepEqual(Array.from(w.testCalls[2]),['move','vps_ops']);assert.match(d.querySelector('#visual-status').textContent,/Escape/);
 click('#visual-agent-cancel');await settle();assert.deepEqual(Array.from(w.testCalls[3]),['cancel-move']);
 click('#visual-agent-home');await settle();assert.deepEqual(Array.from(w.testCalls[4]),['activity','vps_ops','desk']);
 assert.equal(JSON.stringify(core.s),before,'Visual controls must not create/complete tasks or alter approvals/schedules');
 assert.equal(w.localStorage.getItem('dats-prayer-schedule-v1'),null,'Demo cannot enable or invent a prayer schedule');
 core.createTask({agent:'vps_ops',skill:'vps_diagnose'},true);core.tick();assert(select.querySelector('[value="vps_ops"]').disabled,'Busy staff cannot be moved through the selector');
 w.testViewer.prayer=()=>false;click('#prayer-demo');await settle();assert.match(d.querySelector('#visual-status').textContent,/idle|gerak|tersedia/i);
 console.log('PASS visual controls: shared audio, adzan demo/stop, prayer demo/return, staff move/cancel/home, busy guard, unchanged runtime and schedule.');
}catch(error){console.error(error);process.exitCode=1;}finally{w.close();}})();
