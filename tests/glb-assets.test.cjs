'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../dist/assets/glb-assets.js'),'utf8');
function makeGlb(document){
 const json=Buffer.from(JSON.stringify(document));const paddedJson=Buffer.concat([json,Buffer.alloc((4-json.length%4)%4,0x20)]);
 const geometry=Buffer.alloc(36);[0,0,0,1,0,0,0,1,0].forEach((value,index)=>geometry.writeFloatLE(value,index*4));
 const total=12+8+paddedJson.length+8+geometry.length,out=Buffer.alloc(total);out.writeUInt32LE(0x46546c67,0);out.writeUInt32LE(2,4);out.writeUInt32LE(total,8);out.writeUInt32LE(paddedJson.length,12);out.writeUInt32LE(0x4e4f534a,16);paddedJson.copy(out,20);const binHeader=20+paddedJson.length;out.writeUInt32LE(geometry.length,binHeader);out.writeUInt32LE(0x004e4942,binHeader+4);geometry.copy(out,binHeader+8);return out.buffer.slice(out.byteOffset,out.byteOffset+out.byteLength);
}
(async()=>{const glb=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const valid={asset:{version:'2.0'},buffers:[{byteLength:36}],bufferViews:[{buffer:0,byteOffset:0,byteLength:36}],accessors:[{bufferView:0,componentType:5126,count:3,type:'VEC3',min:[0,0,0],max:[1,1,0]}],meshes:[{primitives:[{attributes:{POSITION:0}}]}],nodes:[{mesh:0}],scenes:[{nodes:[0]}],scene:0};
const info=glb.inspectGlb(makeGlb(valid));assert.equal(info.json.asset.version,'2.0');assert.equal(info.meshCount,1);
assert.throws(()=>glb.inspectGlb(new ArrayBuffer(20)),/GLB|glTF/i,'rejects invalid header');
const external={...valid,images:[{uri:'https://example.test/image.png'}]};assert.throws(()=>glb.inspectGlb(makeGlb(external)),/external|URI/i,'rejects network image references');
const externalBuffer={...valid,buffers:[{byteLength:36,uri:'model.bin'}]};assert.throws(()=>glb.inspectGlb(makeGlb(externalBuffer)),/external|URI/i,'rejects external buffer references');
const noMesh={asset:{version:'2.0'},scenes:[{nodes:[]}],scene:0};assert.throws(()=>glb.inspectGlb(makeGlb(noMesh)),/mesh/i,'rejects empty models');
assert.throws(()=>glb.inspectGlb(new ArrayBuffer(glb.MAX_GLB_BYTES+1)),/size|ukuran/i,'rejects oversized files before parsing');
assert.equal(glb.safeModelName('../../masjid\u0000.glb'),'masjid','model name is reduced to plain filename');
console.log('PASS GLB intake: glTF 2 binary validation, size and scene limits, local resources only, safe names.');
})().catch(error=>{console.error(error);process.exitCode=1;});
