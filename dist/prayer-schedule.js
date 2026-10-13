(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.DatsPrayerSchedule=factory();})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const DEFAULT_ZONE='Asia/Makassar',KEY='dats-prayer-schedule-v1',NAMES=['subuh','zuhur','asar','magrib','isya'];
 const empty=()=>({enabled:false,timezone:DEFAULT_ZONE,location:null,source:{type:'dated-manual',name:''},dates:{}});
 function zoneTime(epochMs=Date.now(),zone=DEFAULT_ZONE){
  if(!Number.isFinite(epochMs))throw Error('invalid-clock');const tz=typeof zone==='string'&&zone.trim()?zone.trim():DEFAULT_ZONE;const p=Object.fromEntries(new Intl.DateTimeFormat('en-GB',{timeZone:tz,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(new Date(epochMs)).map(x=>[x.type,x.value]));
  const label=tz==='Asia/Jakarta'?'WIB · UTC+7':tz==='Asia/Jayapura'?'WIT · UTC+9':tz==='Asia/Makassar'?'WITA · UTC+8':tz;
  return {timezone:tz,label,date:`${p.year}-${p.month}-${p.day}`,time:`${p.hour}:${p.minute}:${p.second}`,hour:Number(p.hour),minute:Number(p.minute),second:Number(p.second)};
 }
 function makassarTime(epochMs=Date.now()){return zoneTime(epochMs,DEFAULT_ZONE);}
 function validateConfig(input={}){
  const errors=[],config={enabled:input.enabled===true,location:null,source:{type:'dated-manual',name:''},dates:{}};
  const timezone=typeof input.timezone==='string'&&input.timezone.trim()?input.timezone.trim():DEFAULT_ZONE;try{new Intl.DateTimeFormat('en',{timeZone:timezone});config.timezone=timezone;}catch{config.timezone=DEFAULT_ZONE;errors.push('Zona waktu IANA tidak valid.');}
  const location=input.location;if(!location||typeof location.name!=='string'||!location.name.trim()||!Number.isFinite(location.latitude)||Math.abs(location.latitude)>90||!Number.isFinite(location.longitude)||Math.abs(location.longitude)>180)errors.push('Lokasi dan koordinat wajib diisi.');else config.location={name:location.name.trim().slice(0,100),latitude:location.latitude,longitude:location.longitude};
  const source=input.source;if(!source||source.type!=='dated-manual'||typeof source.name!=='string'||!source.name.trim())errors.push('Sumber jadwal bertanggal wajib diisi.');else config.source={type:'dated-manual',name:source.name.trim().slice(0,200)};
  if(!input.dates||typeof input.dates!=='object'||Array.isArray(input.dates)||!Object.keys(input.dates).length)errors.push('Impor jadwal untuk tanggal tertentu.');
  else if(Object.keys(input.dates).length>370)errors.push('Maksimum 370 tanggal per impor.');
  else for(const [date,times]of Object.entries(input.dates)){
   const stamp=Date.parse(date+'T00:00:00Z');if(!/^\d{4}-\d{2}-\d{2}$/.test(date)||!Number.isFinite(stamp)||new Date(stamp).toISOString().slice(0,10)!==date){errors.push('Tanggal jadwal tidak valid: '+date.slice(0,30));continue;}
   const row={};let prior=-1;for(const name of NAMES){const value=times?.[name];if(typeof value!=='string'||!/^([01]\d|2[0-3]):[0-5]\d$/.test(value)){errors.push('Waktu '+name+' tidak valid pada '+date);continue;}const minutes=Number(value.slice(0,2))*60+Number(value.slice(3));if(minutes<=prior)errors.push('Urutan waktu tidak valid pada '+date);prior=minutes;row[name]=value;}config.dates[date]=row;
  }
  return {ready:errors.length===0,errors,config};
 }
 class OfficeClock{
  constructor(wallNow=()=>Date.now()){this.wallNow=wallNow;this.offsetMs=0;this.source='device';}
  sync(serverTime,sentAtMs,receivedAtMs){const serverMs=typeof serverTime==='number'?serverTime:Date.parse(serverTime);if(!Number.isFinite(serverMs)||!Number.isFinite(sentAtMs)||!Number.isFinite(receivedAtMs)||receivedAtMs<sentAtMs||receivedAtMs-sentAtMs>10000)return false;this.offsetMs=serverMs+(receivedAtMs-sentAtMs)/2-receivedAtMs;this.source='server-estimate';return true;}
  now(){return this.wallNow()+this.offsetMs;}
  read(timezone=DEFAULT_ZONE){return {...zoneTime(this.now(),timezone),source:this.source};}
 }
 class PrayerSchedule{
  constructor(config=empty()){this.fired=new Set();this.configure(config);}
  configure(config){const validation=validateConfig(config);this.config=validation.config;this.validation=validation;return validation;}
  status(now=Date.now()){const zone=this.config.timezone||DEFAULT_ZONE,clock=zoneTime(now,zone),available=!!this.config.dates[clock.date];return {ready:this.validation.ready,enabled:this.config.enabled&&this.validation.ready,available,date:clock.date,timezone:zone,label:clock.label,errors:[...this.validation.errors]};}
  tick(now=Date.now()){
   const status=this.status(now);if(!status.enabled||!status.available)return [];const zone=this.config.timezone||DEFAULT_ZONE,clock=zoneTime(now,zone),seconds=clock.hour*3600+clock.minute*60+clock.second,events=[];
   for(const name of NAMES){const value=this.config.dates[clock.date][name],atSeconds=Number(value.slice(0,2))*3600+Number(value.slice(3))*60,id=`prayer:${clock.date}:${name}:${zone}`;if(seconds<atSeconds||seconds-atSeconds>=60||this.fired.has(id))continue;this.fired.add(id);events.push({id,type:'prayer.started',name,at:now,date:clock.date,timezone:zone,location:{...this.config.location},source:{...this.config.source}});}
   while(this.fired.size>370*5)this.fired.delete(this.fired.values().next().value);return events;
  }
  save(storage){storage.setItem(KEY,JSON.stringify(this.config));return this.config;}
  static load(storage){try{const raw=storage.getItem(KEY);if(raw&&raw.length<=100000)return new PrayerSchedule(JSON.parse(raw));}catch{}return new PrayerSchedule();}
 }
 return {PrayerSchedule,OfficeClock,makassarTime,zoneTime,validateConfig,STORAGE_KEY:KEY,PRAYER_NAMES:NAMES,DEFAULT_ZONE,DEFAULT_CONFIG:empty()};
});
