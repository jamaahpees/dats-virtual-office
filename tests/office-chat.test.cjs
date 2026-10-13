'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {createOfficeChat}=require('../scripts/office-chat.cjs');

async function run(){
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-chat-'));
 try{
  const calls=[];
  const chat=createOfficeChat({directory,clock:()=>Date.parse('2026-10-12T00:00:00Z'),invoke:async input=>{calls.push(input);return {text:'Jawaban Hermes',model:'dashboard-medium'};}});
  const settings=chat.settings();assert.equal(settings.retentionDays,30);assert.equal(settings.maxUploadBytes,25*1024*1024);
  assert.throws(()=>chat.updateSettings({retentionDays:2}),/Pengaturan/);
  const uploaded=chat.addAttachment({filename:'brief.txt',contentType:'text/plain',data:Buffer.from('private context')});
  const reply=await chat.send('preskal','Tinjau berkas ini',[uploaded.id]);
  assert.equal(reply.messages.at(-1).text,'Jawaban Hermes');assert.equal(calls.length,1);
  assert.equal(calls[0].sessionId,'dats-preskal');assert.equal(calls[0].attachments[0].filename,'brief.txt');
  assert.equal(chat.messages('preskal').length,2);
  assert.equal(chat.readAttachment(uploaded.id).data.toString(),'private context');
  assert.throws(()=>chat.addAttachment({filename:'../x\u0000.exe',contentType:'application/x-exe',data:Buffer.from('no')}),/Nama berkas/);
  await assert.rejects(chat.send('unknown','hello'),/Agent/);
  await assert.rejects(chat.send('preskal','hello',['bad-id']),/Lampiran/);
  assert.throws(()=>chat.validateAgentPatch('preskal',{skills:['shell_exec']}),/Skill/);
  assert.throws(()=>chat.validateAgentPatch('preskal',{soul:'generalist'}),/Preferensi/);
  const before=chat.settings().agents.find(agent=>agent.id==='preskal');
  const low=chat.updateAgent('preskal',{preset:'dashboard-low'});
  assert.equal(low.soul,before.soul);assert.deepEqual(low.skills,before.skills);
  assert.throws(()=>chat.validateAgentPatch('preskal',{preset:'dashboard-high',skills:['trading_analysis']}),/Skill/);
  chat.updateSettings({retentionDays:7,expiryAction:'files-only',maxUploadBytes:10*1024*1024});
  assert.equal(chat.settings().retentionDays,7);assert.equal(chat.settings().maxUploadBytes,10*1024*1024);
  const stored=JSON.parse(fs.readFileSync(path.join(directory,'chat.json'),'utf8'));
  assert.equal(stored.messages.preskal.length,2);assert(fs.statSync(chat.attachmentPath(uploaded.id)).isFile());if(process.platform!=='win32')assert.equal(fs.statSync(chat.attachmentPath(uploaded.id)).mode&0o777,0o600);
  console.log('PASS office chat store: persistent per-agent sessions, safe private attachments, role-scoped skills, and configurable expiry settings.');
 }finally{fs.rmSync(directory,{recursive:true,force:true});}
}
run().catch(error=>{console.error(error);process.exitCode=1;});
