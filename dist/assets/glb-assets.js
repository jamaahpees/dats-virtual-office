export const MAX_GLB_BYTES=20*1024*1024;
const GLB_MAGIC=0x46546c67,JSON_CHUNK=0x4e4f534a,BIN_CHUNK=0x004e4942;

function fail(message){throw new Error(message);}
function boundedArray(doc,key,max){
  const value=doc[key]??[];
  if(!Array.isArray(value)||value.length>max)fail(`GLB ${key} melewati batas.`);
  return value;
}

export function safeModelName(value){
  const name=String(value||'model').split(/[\\/]/).pop().replace(/\.glb$/i,'').replace(/[\u0000-\u001f\u007f]/g,'').trim().slice(0,80);
  return name||'Model GLB';
}

export function inspectGlb(input){
  const bytes=input instanceof ArrayBuffer?new Uint8Array(input):ArrayBuffer.isView(input)?new Uint8Array(input.buffer,input.byteOffset,input.byteLength):null;
  if(!bytes||bytes.byteLength<20)fail('File bukan GLB yang valid.');
  if(bytes.byteLength>MAX_GLB_BYTES)fail('Ukuran GLB melebihi batas 20 MB.');
  const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
  if(view.getUint32(0,true)!==GLB_MAGIC||view.getUint32(4,true)!==2||view.getUint32(8,true)!==bytes.byteLength)fail('Header GLB harus valid dan memakai glTF 2.0.');
  let offset=12,json=null,binCount=0;
  while(offset<bytes.byteLength){
    if(offset+8>bytes.byteLength)fail('Struktur chunk GLB terpotong.');
    const size=view.getUint32(offset,true),type=view.getUint32(offset+4,true),start=offset+8,end=start+size;
    if(size%4!==0||end>bytes.byteLength)fail('Panjang chunk GLB tidak valid.');
    if(offset===12&&type!==JSON_CHUNK)fail('Chunk JSON GLB harus menjadi chunk pertama.');
    if(type===JSON_CHUNK){if(json)fail('GLB hanya boleh memiliki satu chunk JSON.');const text=new TextDecoder().decode(bytes.subarray(start,end)).replace(/[\u0000\u0020]+$/g,'');try{json=JSON.parse(text);}catch{fail('Dokumen JSON GLB tidak valid.');}}
    if(type===BIN_CHUNK)binCount++;
    offset=end;
  }
  if(offset!==bytes.byteLength||!json||json.asset?.version!=='2.0')fail('Dokumen glTF 2.0 tidak lengkap.');
  const nodes=boundedArray(json,'nodes',500),meshes=boundedArray(json,'meshes',250),materials=boundedArray(json,'materials',128),textures=boundedArray(json,'textures',64),images=boundedArray(json,'images',64),buffers=boundedArray(json,'buffers',4),accessors=boundedArray(json,'accessors',1024);
  if(!meshes.length||!nodes.length)fail('GLB harus berisi setidaknya satu mesh.');
  if(binCount>1)fail('GLB hanya boleh memiliki satu buffer biner.');
  if(accessors.reduce((sum,item)=>sum+(Number.isSafeInteger(item?.count)&&item.count>0?item.count:0),0)>2_000_000)fail('Jumlah data geometri GLB terlalu besar.');
  if(meshes.reduce((sum,item)=>sum+(Array.isArray(item?.primitives)?item.primitives.length:0),0)>1000)fail('Jumlah primitive GLB terlalu besar.');
  for(const item of [...buffers,...images])if(item?.uri&& !item.uri.startsWith('data:'))fail('GLB tidak boleh memuat URI resource eksternal.');
  if(buffers.filter(item=>!item?.uri).length>1)fail('GLB memiliki lebih dari satu buffer tanpa URI.');
  return {json,meshCount:meshes.length,nodeCount:nodes.length,materialCount:materials.length,textureCount:textures.length,byteLength:bytes.byteLength};
}

export function createGlbAssetStore(indexedDBRef=globalThis.indexedDB){
  if(!indexedDBRef)return null;
  let dbPromise;
  const open=()=>dbPromise||(dbPromise=new Promise((resolve,reject)=>{
    const request=indexedDBRef.open('dats-office-glb-assets',1);
    request.onupgradeneeded=()=>{const db=request.result;if(!db.objectStoreNames.contains('models'))db.createObjectStore('models',{keyPath:'id'});};
    request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error||new Error('Penyimpanan GLB gagal dibuka.'));
  }));
  const transaction=async(mode,operation)=>{const db=await open();return new Promise((resolve,reject)=>{const tx=db.transaction('models',mode),request=operation(tx.objectStore('models'));request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error||new Error('Penyimpanan GLB gagal.'));tx.onabort=()=>reject(tx.error||new Error('Penyimpanan GLB dibatalkan.'));});};
  return {list:()=>transaction('readonly',store=>store.getAll()),put:record=>transaction('readwrite',store=>store.put(record)),delete:id=>transaction('readwrite',store=>store.delete(id)),close:()=>{dbPromise?.then(db=>db.close()).catch(()=>{});dbPromise=null;}};
}
