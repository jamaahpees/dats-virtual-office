(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.DatsEquranPrayer=factory();})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const BASE='https://equran.id/api/v2/shalat',PROVINCE='Kalimantan Utara',CITY='Kota Tarakan';
 const LOCATION={name:'Kota Tarakan, Kalimantan Utara',latitude:3.3,longitude:117.63};
 const LOCATION_BY_CITY={'kota tarakan':{latitude:3.3,longitude:117.63},'kota jakarta pusat':{latitude:-6.18,longitude:106.83},'kota surabaya':{latitude:-7.25,longitude:112.75},'kota makassar':{latitude:-5.1477,longitude:119.4327},'kota jayapura':{latitude:-2.53,longitude:140.71}};
 const SOURCE={type:'dated-manual',name:'EQuran.id · Jadwal Shalat Bulanan'};
 const norm=s=>String(s??'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('id-ID').trim();
 function list(data){if(!Array.isArray(data))throw Error('Respons daftar EQuran tidak valid.');return data.map(x=>typeof x==='string'?x:x?.nama??x?.name??'').filter(x=>typeof x==='string'&&x.trim());}
 function responseData(body){if(!body||typeof body!=='object'||Array.isArray(body)||body.code!==200||!Object.hasOwn(body,'data'))throw Error('Respons EQuran tidak valid.');return body.data;}
 function dateFrom(row,year,month){
  const candidates=[row.tanggal_lengkap,row.tanggal,row.date,row.tanggal_angka];
  for(const raw of candidates){if(typeof raw!=='string')continue;let m=raw.match(/(\d{4})-(\d{1,2})-(\d{1,2})/);if(m){const date=`${m[1]}-${m[2].padStart(2,'0')}-${m[3].padStart(2,'0')}`;if(Number(m[1])===year&&Number(m[2])===month)return date;continue;}
   m=raw.match(/(?:^|\D)(\d{1,2})[/-](\d{1,2})[/-](\d{4})(?:\D|$)/);if(m){const day=Number(m[1]),mon=Number(m[2]),yr=Number(m[3]);if(yr===year&&mon===month)return `${yr}-${String(mon).padStart(2,'0')}-${String(day).padStart(2,'0')}`;}
  }
  return null;
 }
 function time(value,label){if(typeof value!=='string')throw Error('Waktu '+label+' EQuran tidak valid.');const m=value.trim().match(/^(\d{1,2}):(\d{2})(?::\d{2})?$/);if(!m||Number(m[1])>23||Number(m[2])>59)throw Error('Waktu '+label+' EQuran tidak valid.');return `${String(Number(m[1])).padStart(2,'0')}:${m[2]}`;}
 async function fetchSchedule({provinsi=PROVINCE,kabkota=CITY,timezone='Asia/Makassar',fetch:fetcher=globalThis.fetch,now=new Date(),signal}={}){
  if(typeof fetcher!=='function')throw Error('Fetch EQuran tidak tersedia.');const instant=now instanceof Date?now:new Date(now);if(!Number.isFinite(instant.getTime()))throw Error('Tanggal jadwal tidak valid.');
  const tz=typeof timezone==='string'&&timezone.trim()?timezone.trim():'Asia/Makassar';
  const parts=Object.fromEntries(new Intl.DateTimeFormat('en',{timeZone:tz,year:'numeric',month:'2-digit'}).formatToParts(instant).map(p=>[p.type,p.value]));const year=Number(parts.year),month=Number(parts.month);
  const request=async(path,body)=>{const endpoint=path?`${BASE}/${path}`:BASE;const r=await fetcher(endpoint,{method:body?'POST':'GET',...(body?{headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{}),signal,mode:'cors',credentials:'omit',cache:'no-store'});if(!r?.ok)throw Error('EQuran gagal ('+(r?.status??'network')+').');return responseData(await r.json());};
  const provinces=list(await request('provinsi'));const province=provinces.find(x=>norm(x)===norm(provinsi));if(!province)throw Error(`Provinsi ${provinsi} tidak ditemukan di EQuran.`);
  const cities=list(await request('kabkota',{provinsi:province}));const city=cities.find(x=>norm(x)===norm(kabkota));if(!city)throw Error(`Kota/kabupaten ${kabkota} tidak ditemukan di EQuran.`);
  const payload=await request('',{provinsi:province,kabkota:city,bulan:month,tahun:year});
  if(!payload||typeof payload!=='object'||Array.isArray(payload)||!Array.isArray(payload.jadwal))throw Error('Data jadwal EQuran tidak valid.');
  const dates={};for(const row of payload.jadwal){if(!row||typeof row!=='object')throw Error('Baris jadwal EQuran tidak valid.');const date=dateFrom(row,year,month);if(!date||dates[date])throw Error('Tanggal jadwal EQuran hilang, ganda, atau di luar bulan.');dates[date]={subuh:time(row.subuh,'Subuh'),zuhur:time(row.dzuhur??row.zuhur,'Dzuhur'),asar:time(row.ashar??row.asar,'Ashar'),magrib:time(row.maghrib,'Maghrib'),isya:time(row.isya,'Isya')};}
  const days=new Date(Date.UTC(year,month,0)).getUTCDate();if(Object.keys(dates).length!==days)throw Error('Jadwal EQuran belum memuat seluruh tanggal bulan yang diminta.');
  const coordinates=LOCATION_BY_CITY[norm(city)]||LOCATION;
  return {enabled:false,timezone:tz,location:{name:`${city}, ${province}`,latitude:coordinates.latitude,longitude:coordinates.longitude,province,city},source:{type:'dated-manual',name:`EQuran.id · ${city}`},dates,month,year};
 }
 async function listCitiesWithCoordinates(provinsi,options={}){const names=await listCities(provinsi,options);const coordinateLookup=options.coordinateLookup||null;return names.map(name=>({name,coordinates:coordinateLookup?.(provinsi,name)||LOCATION_BY_CITY[norm(name)]||null}));}
 async function findCityByCoordinates(latitude,longitude,{fetch:fetcher=globalThis.fetch,signal,maxDistanceKm=80}={}){if(!Number.isFinite(latitude)||Math.abs(latitude)>90||!Number.isFinite(longitude)||Math.abs(longitude)>180)throw Error('Koordinat GPS/IP tidak valid.');const provinces=await listProvinces({fetch:fetcher,signal});let nearest=null;for(const provinsi of provinces){const cities=await listCitiesWithCoordinates(provinsi,{fetch:fetcher,signal});for(const city of cities){if(!city.coordinates)continue;const dLat=(city.coordinates.latitude-latitude)*Math.PI/180,dLon=(city.coordinates.longitude-longitude)*Math.PI/180,a=Math.sin(dLat/2)**2+Math.cos(latitude*Math.PI/180)*Math.cos(city.coordinates.latitude*Math.PI/180)*Math.sin(dLon/2)**2,distance=6371*2*Math.atan2(Math.sqrt(a),Math.sqrt(1-a));if(!nearest||distance<nearest.distanceKm)nearest={province:provinsi,city:city.name,latitude:city.coordinates.latitude,longitude:city.coordinates.longitude,distanceKm:distance};}}
  return nearest&&nearest.distanceKm<=maxDistanceKm?nearest:null;}
 async function directory(path,body,fetcher=globalThis.fetch,signal){const r=await fetcher(`${BASE}/${path}`,{method:body?'POST':'GET',...(body?{headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{}),signal,mode:'cors',credentials:'omit',cache:'no-store'});if(!r?.ok)throw Error('EQuran gagal ('+(r?.status??'network')+').');return list(responseData(await r.json()));}
 async function listProvinces(options={}){return directory('provinsi',null,options.fetch||globalThis.fetch,options.signal);}
 async function listCities(provinsi,options={}){if(typeof provinsi!=='string'||!provinsi.trim())throw Error('Provinsi wajib dipilih.');return directory('kabkota',{provinsi:provinsi.trim()},options.fetch||globalThis.fetch,options.signal);}
 async function locateByIp({fetch:fetcher=globalThis.fetch,signal}={}){if(typeof fetcher!=='function')throw Error('Fetch tidak tersedia.');const r=await fetcher('https://ipapi.co/json/',{signal,mode:'cors',credentials:'omit'});if(!r?.ok)throw Error('Gagal mendapatkan lokasi dari IP.');const data=await r.json();if(!Number.isFinite(data?.latitude)||!Number.isFinite(data?.longitude))throw Error('Koordinat IP tidak valid.');return {latitude:data.latitude,longitude:data.longitude,city:data.city||'',region:data.region||'',timezone:data.timezone||''};}
 async function locateByGps({geolocation=navigator.geolocation,timeout=10000}={}){if(!geolocation||typeof geolocation.getCurrentPosition!=='function')throw Error('Geolocation GPS tidak didukung peramban.');return new Promise((resolve,reject)=>{geolocation.getCurrentPosition(pos=>resolve({latitude:pos.coords.latitude,longitude:pos.coords.longitude,accuracy:pos.coords.accuracy}),err=>reject(Error('Akses lokasi GPS ditolak atau gagal: '+err.message)),{enableHighAccuracy:true,timeout,maximumAge:60000});});}
 async function fetchTarakanMonth(options={}){return fetchSchedule({...options,provinsi:PROVINCE,kabkota:CITY});}
 return {fetchSchedule,fetchTarakanMonth,listProvinces,listCities,listCitiesWithCoordinates,findCityByCoordinates,locateByIp,locateByGps,PROVINCE,CITY,LOCATION,SOURCE};
});
