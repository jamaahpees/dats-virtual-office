'use strict';
const assert=require('node:assert/strict');
const AudioPlayer=require('../dist/audio-player.js');
let passed=0;
function test(name,fn){try{fn();passed++;console.log('PASS',name);}catch(error){console.error('FAIL',name,error);process.exitCode=1;}}
function audioFactory(){
 const elements=[];
 class AudioMock{
  constructor(src=''){this.src=src;this.paused=true;this.volume=1;this.muted=false;this.currentTime=0;this.duration=0;this.listeners={};this.pauseCount=0;this.playCount=0;elements.push(this);}
  play(){this.paused=false;this.playCount++;return Promise.resolve();}
  pause(){this.paused=true;this.pauseCount++;}
  addEventListener(name,fn){(this.listeners[name]||=[]).push(fn);}
  removeEventListener(name,fn){this.listeners[name]=(this.listeners[name]||[]).filter(listener=>listener!==fn);}
  emit(name){for(const fn of this.listeners[name]||[])fn({type:name,target:this});}
  finish(){this.paused=true;this.emit('ended');}
 }
 return {AudioMock,elements};
}
test('playlist initializes with required tracks',()=>{
 const {AudioMock}=audioFactory(),player=new AudioPlayer.DatsAudioManager({Audio:AudioMock});
 assert.equal(player.getState().tracks.length,2);
 assert.deepEqual(player.getState().tracks.map(track=>track.src),[
  'playlist sound/Digimon Masters Online Soundtrack - DATS Center.mp3',
  'playlist sound/Digimon Rumble Arena Soundtrack - Out in the Country.mp3'
 ]);
});
test('playback controls update track and playback state',()=>{
 const {AudioMock}=audioFactory(),player=new AudioPlayer.DatsAudioManager({Audio:AudioMock});
 player.play();assert.equal(player.getState().playing,true);
 player.next();assert.equal(player.getState().trackIndex,1);assert.equal(player.getState().playing,true);
 player.next();assert.equal(player.getState().trackIndex,0);
 player.prev();assert.equal(player.getState().trackIndex,1);
 player.selectTrack(0);assert.equal(player.getState().trackIndex,0);
 player.pause();assert.equal(player.getState().playing,false);
 assert.throws(()=>player.selectTrack(2),/track/i);
});
test('time state follows media progress and seek clamps to duration',()=>{
 const {AudioMock,elements}=audioFactory(),player=new AudioPlayer.DatsAudioManager({Audio:AudioMock}),audio=elements[0];
 audio.duration=241;audio.currentTime=37;audio.emit('loadedmetadata');audio.emit('timeupdate');
 assert.equal(player.getState().currentTime,37);assert.equal(player.getState().duration,241);
 player.seek(90);assert.equal(audio.currentTime,90);
 player.seek(-3);assert.equal(audio.currentTime,0);
 player.seek(999);assert.equal(audio.currentTime,241);
 assert.throws(()=>player.seek(NaN),/seek/i);
});
test('seek is unavailable until media duration is finite and positive',()=>{
 const {AudioMock,elements}=audioFactory(),player=new AudioPlayer.DatsAudioManager({Audio:AudioMock});
 assert.equal(player.seek(12),false);assert.equal(elements[0].currentTime,0);
 elements[0].duration=Infinity;assert.equal(player.seek(12),false);
});
test('stop pauses music and resets playback position',()=>{
 const {AudioMock,elements}=audioFactory(),player=new AudioPlayer.DatsAudioManager({Audio:AudioMock});
 player.play();elements[0].currentTime=42;player.stop();
 assert.equal(elements[0].paused,true);assert.equal(elements[0].currentTime,0);assert.equal(player.getState().playing,false);assert.equal(player.getState().currentTime,0);
});
test('playback and media errors are observable',async()=>{
 const {AudioMock,elements}=audioFactory(),player=new AudioPlayer.DatsAudioManager({Audio:AudioMock});let failure=null;player.on('error',error=>failure=error);
 elements[0].play=()=>Promise.reject(new Error('NotAllowedError'));
 await player.play();assert.equal(player.getState().playing,false);assert.match(failure.message,/NotAllowedError/);
 elements[0].emit('error');assert.match(failure.message,/audio|media/i);
});
test('volume and mute controls retain level',()=>{
 const {AudioMock,elements}=audioFactory(),player=new AudioPlayer.DatsAudioManager({Audio:AudioMock});
 player.setVolume(.4);assert.equal(player.getState().volume,.4);assert.equal(elements[0].volume,.4);
 player.toggleMute();assert.equal(player.getState().muted,true);assert.equal(elements[0].muted,true);
 player.toggleMute();assert.equal(player.getState().muted,false);
 assert.throws(()=>player.setVolume(2),/volume/i);
});
test('adzan pauses music, then resumes it after completion or stop',()=>{
 const {AudioMock,elements}=audioFactory(),player=new AudioPlayer.DatsAudioManager({Audio:AudioMock});
 player.play();player.playAdzan('adzan/mecca_56_22.mp3');
 assert.equal(elements[0].paused,true);assert.equal(elements[1].src,'adzan/mecca_56_22.mp3');assert.equal(elements[1].paused,false);
 elements[1].finish();assert.equal(elements[0].paused,false);assert.equal(player.getState().adzanPlaying,false);
 player.playAdzan();player.stopAdzan();assert.equal(elements[0].paused,false);
 player.pause();player.playAdzan();player.stopAdzan();assert.equal(elements[0].paused,true);
});
test('state persists track and volume, load handles invalid storage',()=>{
 const {AudioMock}=audioFactory(),player=new AudioPlayer.DatsAudioManager({Audio:AudioMock}),data=new Map(),storage={setItem:(k,v)=>data.set(k,v),getItem:k=>data.get(k)||null};
 player.selectTrack(1);player.setVolume(.3);player.saveState(storage);
 assert.equal(AudioPlayer.STORAGE_KEY,'dats-audio-state-v1');
 const restored=new AudioPlayer.DatsAudioManager({Audio:AudioMock});restored.loadState(storage);
 assert.equal(restored.getState().trackIndex,1);assert.equal(restored.getState().volume,.3);
 restored.loadState({getItem:()=>'{broken'});assert.equal(restored.getState().trackIndex,1);
});
console.log(passed,'audio player tests passed');
(async()=>{const {AudioMock,elements}=audioFactory(),player=new AudioPlayer.DatsAudioManager({Audio:AudioMock}),errors=[];player.on('error',error=>errors.push(error));await player.play();elements[1].play=()=>Promise.reject(new Error('NotAllowedError'));player.playAdzan();await new Promise(resolve=>setTimeout(resolve,0));assert.equal(player.getState().adzanPlaying,false,'Rejected adzan cannot keep music paused indefinitely');assert.equal(elements[0].paused,false);assert.match(errors[0]?.message||'',/NotAllowedError/);console.log('PASS rejected adzan restores music and exposes playback failure');})().catch(error=>{console.error(error);process.exitCode=1;});
