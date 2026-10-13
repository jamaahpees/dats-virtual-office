(function(root,factory){
 if(typeof module==='object'&&module.exports)module.exports=factory();
 else root.DatsAudioManager=factory().DatsAudioManager;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const STORAGE_KEY='dats-audio-state-v1';
 const DEFAULT_TRACKS=Object.freeze([
  {title:'DATS Center Theme',src:'playlist sound/Digimon Masters Online Soundtrack - DATS Center.mp3'},
  {title:'Out in the Country',src:'playlist sound/Digimon Rumble Arena Soundtrack - Out in the Country.mp3'}
 ]);
 const DEFAULT_ADZAN_SRC='adzan/mecca_56_22.mp3';

 class DatsAudioManager{
  constructor(options={}){
   const AudioCtor=options.Audio||(typeof Audio!=='undefined'?Audio:null);
   this.AudioCtor=AudioCtor;
   this.tracks=Array.isArray(options.tracks)&&options.tracks.length?options.tracks:[...DEFAULT_TRACKS];
   this.defaultAdzanSrc=options.adzanSrc||DEFAULT_ADZAN_SRC;
   this.trackIndex=0;
   this.volume=1;
   this.muted=false;
   this.playing=false;
   this.adzanPlaying=false;
   this._resumeOnAdzanEnd=false;
   this._adzanGeneration=0;
   this._events={};
   this.musicAudio=AudioCtor?new AudioCtor():null;
   this.adzanAudio=AudioCtor?new AudioCtor():null;
   if(this.musicAudio){
    this.musicAudio.src=this.tracks[this.trackIndex].src;
    this.musicAudio.volume=this.volume;
    this.musicAudio.muted=this.muted;
    this.musicAudio.addEventListener('ended',()=>this.next());
    for(const event of ['timeupdate','loadedmetadata','durationchange'])this.musicAudio.addEventListener(event,()=>this._emit(event,this.getState()));
    this.musicAudio.addEventListener('error',()=>this._emit('error',new Error('Gagal memuat lagu. Periksa koneksi dan URL audio.')));
   }
   if(this.adzanAudio){
    this.adzanAudio.addEventListener('ended',()=>this._onAdzanEnded());
    this.adzanAudio.addEventListener('error',()=>{this._onAdzanEnded();this._emit('error',new Error('Gagal memuat audio adzan.'));});
   }
  }

  on(event,fn){if(typeof fn==='function')(this._events[event]||=[]).push(fn);return this;}
  off(event,fn){if(this._events[event])this._events[event]=this._events[event].filter(h=>h!==fn);return this;}
  _emit(event,data){for(const fn of this._events[event]||[])try{fn(data);}catch{}}

  async play(){
   this.playing=true;
   if(this.musicAudio&&!this.adzanPlaying){
    try{await this.musicAudio.play();}
    catch(error){this.playing=false;this._emit('error',error instanceof Error?error:new Error(String(error||'Pemutaran ditolak oleh peramban')));}
   }
   return this.getState();
  }

  pause(){
   this.playing=false;
   if(this.musicAudio)this.musicAudio.pause();
   return this.getState();
  }

  stop(){
   this.playing=false;
   if(this.musicAudio){this.musicAudio.pause();try{this.musicAudio.currentTime=0;}catch{}}
   this._emit('timeupdate',this.getState());
   return this.getState();
  }

  seek(seconds){
   if(typeof seconds!=='number'||!Number.isFinite(seconds))throw new Error('Invalid seek position: '+seconds);
   if(!this.musicAudio)return false;
   const duration=Number(this.musicAudio.duration);
   if(!Number.isFinite(duration)||duration<=0)return false;
   try{this.musicAudio.currentTime=Math.max(0,Math.min(seconds,duration));}catch{return false;}
   this._emit('timeupdate',this.getState());
   return true;
  }

  next(){
   const nextIndex=(this.trackIndex+1)%this.tracks.length;
   return this.selectTrack(nextIndex);
  }

  prev(){
   const prevIndex=(this.trackIndex-1+this.tracks.length)%this.tracks.length;
   return this.selectTrack(prevIndex);
  }

  selectTrack(index){
   if(typeof index!=='number'||index<0||index>=this.tracks.length)throw new Error('Invalid track index: '+index);
   this.trackIndex=index;
   if(this.musicAudio){
    this.musicAudio.src=this.tracks[index].src;
    if(this.playing&&!this.adzanPlaying){
     try{
      const p=this.musicAudio.play();
      if(p&&typeof p.catch==='function')p.catch(()=>{});
     }catch{}
    }
   }
   return this.getState();
  }

  setVolume(val){
   if(typeof val!=='number'||!Number.isFinite(val)||val<0||val>1)throw new Error('Invalid volume range [0, 1]: '+val);
   this.volume=val;
   if(this.musicAudio)this.musicAudio.volume=val;
   if(this.adzanAudio)this.adzanAudio.volume=val;
   return this.getState();
  }

  toggleMute(){
   this.muted=!this.muted;
   if(this.musicAudio)this.musicAudio.muted=this.muted;
   if(this.adzanAudio)this.adzanAudio.muted=this.muted;
   return this.getState();
  }

  playAdzan(url){
   if(this.adzanPlaying)return this.getState();
   const generation=++this._adzanGeneration;
   const failed=error=>{if(generation!==this._adzanGeneration)return;this._onAdzanEnded();this._emit('error',error instanceof Error?error:new Error(String(error||'Audio adzan ditolak peramban')));};
   const src=url||this.defaultAdzanSrc;
   this._resumeOnAdzanEnd=this.playing;
   if(this.musicAudio)this.musicAudio.pause();
   this.adzanPlaying=true;
   if(this.adzanAudio){
    this.adzanAudio.src=src;
    this.adzanAudio.volume=this.volume;
    this.adzanAudio.muted=this.muted;
    try{
     const p=this.adzanAudio.play();
     if(p&&typeof p.catch==='function')p.catch(failed);
    }catch(error){failed(error);}
   }
   this._emit('adzanchange',this.getState());
   return this.getState();
  }

  _onAdzanEnded(){
   this._adzanGeneration++;
   this.adzanPlaying=false;
   if(this._resumeOnAdzanEnd&&this.playing){
    if(this.musicAudio){
     try{
      const p=this.musicAudio.play();
      if(p&&typeof p.catch==='function')p.catch(()=>{});
     }catch{}
    }
   }
   this._resumeOnAdzanEnd=false;
   this._emit('adzanchange',this.getState());
  }

  stopAdzan(){
   if(!this.adzanPlaying)return this.getState();
   if(this.adzanAudio)this.adzanAudio.pause();
   this._onAdzanEnded();
   return this.getState();
  }

  getState(){
   const currentTime=Number(this.musicAudio?.currentTime),duration=Number(this.musicAudio?.duration);
   return {
    tracks:[...this.tracks],
    trackIndex:this.trackIndex,
    currentTrack:this.tracks[this.trackIndex]||null,
    playing:this.playing,
    adzanPlaying:this.adzanPlaying,
    currentTime:Number.isFinite(currentTime)?currentTime:0,
    duration:Number.isFinite(duration)?duration:0,
    volume:this.volume,
    muted:this.muted
   };
  }

  saveState(storage){
   const target=storage||(typeof localStorage!=='undefined'?localStorage:null);
   if(!target)return null;
   const payload=JSON.stringify({
    trackIndex:this.trackIndex,
    volume:this.volume,
    muted:this.muted
   });
   try{
    target.setItem(STORAGE_KEY,payload);
   }catch{}
   return this.getState();
  }

  loadState(storage){
   const target=storage||(typeof localStorage!=='undefined'?localStorage:null);
   if(!target)return this.getState();
   try{
    const raw=target.getItem(STORAGE_KEY);
    if(!raw)return this.getState();
    const data=JSON.parse(raw);
    if(typeof data.trackIndex==='number'&&data.trackIndex>=0&&data.trackIndex<this.tracks.length){
     this.selectTrack(data.trackIndex);
    }
    if(typeof data.volume==='number'&&data.volume>=0&&data.volume<=1){
     this.setVolume(data.volume);
    }
    if(typeof data.muted==='boolean'&&data.muted!==this.muted){
     this.toggleMute();
    }
   }catch{}
   return this.getState();
  }
 }

 return {
  DatsAudioManager,
  STORAGE_KEY,
  DEFAULT_TRACKS,
  DEFAULT_ADZAN_SRC
 };
});
