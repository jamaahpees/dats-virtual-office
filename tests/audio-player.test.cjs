'use strict';
const assert=require('node:assert/strict');
const AudioPlayer=require('../dist/audio-player.js');
let passed=0;
function test(name,fn){try{fn();passed++;console.log('PASS',name);}catch(error){console.error('FAIL',name,error);process.exitCode=1;}}
function audioFactory(){
 const elements=[];
 class AudioMock{
  constructor(src=''){this.src=src;this.paused=true;this.volume=1;this.muted=false;this.currentTime=0;this.listeners={};this.pauseCount=0;this.playCount=0;elements.push(this);}
  play(){this.paused=false;this.playCount++;return Promise.resolve();}
  pause(){this.paused=true;this.pauseCount++;}
  addEventListener(name,fn){this.listeners[name]=fn;}
  removeEventListener(name){delete this.listeners[name];}
  finish(){this.paused=true;this.listeners.ended?.();}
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
