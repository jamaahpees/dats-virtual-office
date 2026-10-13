'use strict';
const assert=require('node:assert/strict');
const {fetchTarakanMonth}=require('../dist/equran-prayer.js');
const today='2026-10-12';
const rows=Array.from({length:31},(_,i)=>({tanggal_lengkap:`${2026}-${10}-${i+1}`,subuh:'04:40',dzuhur:'12:00',ashar:'15:14',maghrib:'18:01',isya:'19:09'}));
const calls=[];
async function fetch(url,options={}){
 calls.push({url,options});
 if(url.endsWith('/provinsi'))return {ok:true,status:200,json:async()=>({code:200,data:['Kalimantan Utara']})};
 if(url.endsWith('/kabkota'))return {ok:true,status:200,json:async()=>({code:200,data:['Kota Tarakan']})};
 return {ok:true,status:200,json:async()=>({code:200,data:{provinsi:'Kalimantan Utara',kabkota:'Kota Tarakan',bulan:10,tahun:2026,jadwal:rows}})};
}
async function run(){
 const result=await fetchTarakanMonth({fetch,now:new Date(today+'T04:00:00+08:00')});
 assert.equal(result.location.name,'Kota Tarakan, Kalimantan Utara');assert.equal(result.source.name,'EQuran.id · Kota Tarakan');assert.equal(result.enabled,false,'Import never enables automatic events');assert.equal(result.dates[today].zuhur,'12:00');assert.equal(calls.length,3);assert.equal(JSON.parse(calls[2].options.body).kabkota,'Kota Tarakan');assert.equal(JSON.parse(calls[2].options.body).provinsi,'Kalimantan Utara');
 const emptyFetch=async()=>({ok:true,status:200,json:async()=>({code:200,data:[]})});
 await assert.rejects(fetchTarakanMonth({fetch:emptyFetch,now:new Date(today)}),/Tarakan|provinsi/i);
 const {fetchSchedule,listProvinces,listCities}=require('../dist/equran-prayer.js');
 const provList=await listProvinces({fetch});assert.deepEqual(provList,['Kalimantan Utara']);
 const cityList=await listCities('Kalimantan Utara',{fetch});assert.deepEqual(cityList,['Kota Tarakan']);
 const jakartaSchedule=await fetchSchedule({provinsi:'DKI Jakarta',kabkota:'Kota Jakarta Pusat',timezone:'Asia/Jakarta',fetch:async url=>{
  if(url.endsWith('/provinsi'))return {ok:true,status:200,json:async()=>({code:200,data:['DKI Jakarta']})};
  if(url.endsWith('/kabkota'))return {ok:true,status:200,json:async()=>({code:200,data:['Kota Jakarta Pusat']})};
  return {ok:true,status:200,json:async()=>({code:200,data:{provinsi:'DKI Jakarta',kabkota:'Kota Jakarta Pusat',bulan:10,tahun:2026,jadwal:rows}})};
 },now:new Date(today)});
 assert.equal(jakartaSchedule.timezone,'Asia/Jakarta');assert.equal(jakartaSchedule.location.name,'Kota Jakarta Pusat, DKI Jakarta');assert.equal(jakartaSchedule.location.latitude,-6.18);assert.equal(jakartaSchedule.location.city,'Kota Jakarta Pusat');assert.equal(jakartaSchedule.source.name,'EQuran.id · Kota Jakarta Pusat');
 async function invalidFetch(url){
  const body=url.endsWith('/provinsi')?{code:200,data:['Kalimantan Utara']}:url.endsWith('/kabkota')?{code:200,data:['Kota Tarakan']}:{code:200,data:{provinsi:'Kalimantan Utara',kabkota:'Kota Tarakan',bulan:10,tahun:2026,jadwal:rows.map((r,i)=>i===11?{...r,subuh:'25:99'}:r)}};
  return {ok:true,status:200,json:async()=>body};
 }
 await assert.rejects(fetchTarakanMonth({fetch:invalidFetch,now:new Date(today)}),/waktu|invalid/i);
 console.log('PASS EQuran: selectable province/city/month, timezone and location helpers, validated date mapping, and opt-in automation.');
}
run().catch(error=>{console.error(error);process.exitCode=1;});
