// Verify the exported binary against the neutral inputs without a renderer.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {join} from "node:path";

const [root,file]=process.argv.slice(2);
const manifest=JSON.parse(readFileSync(join(root,"manifest.json")));
function load(record){
  const body=readFileSync(join(root,record.path));
  assert.equal(createHash("sha256").update(body).digest("hex"),record.digest);
  return JSON.parse(body);
}
const {roads,bridges}=load(manifest.network),grid=load(manifest.terrain);
const buildings=manifest.tiles.flatMap(t=>load(t).buildings);
assert.ok(buildings.length>0);
assert.ok(roads.length>0);
assert.equal(bridges.length,2);
assert.equal(manifest.axis,"X east, Y up, Z south");
assert.equal(manifest.units,"m");
const glb=readFileSync(file);
const u32=i=>glb.readUInt32LE(i);
assert.equal(glb.toString("ascii",0,4),"glTF");
assert.equal(u32(4),2);
assert.equal(u32(8),glb.length);
assert.equal(glb.toString("ascii",16,20),"JSON");
const second=20+u32(12),base=second+8;
const doc=JSON.parse(glb.toString("utf8",20,second));
assert.equal(u32(second+4),0x004e4942);
assert.equal(base+u32(second),glb.length);
assert.equal(doc.buffers.length,1);
assert.ok(!doc.buffers[0].uri);
assert.equal(doc.scenes[doc.scene].nodes.length,doc.nodes.length);

function floats(index,type,width){
  const a=doc.accessors[index],view=doc.bufferViews[a.bufferView];
  assert.equal(a.type,type);
  assert.equal(a.componentType,5126);
  assert.ok(!view.byteStride || view.byteStride===4*width);
  const offset=base+(view.byteOffset||0)+(a.byteOffset||0);
  assert.ok(offset+4*width*a.count<=glb.length);
  return new Float32Array(glb.buffer,glb.byteOffset+offset,width*a.count);
}
const byId=new Map();
let triangles=0;
for(const node of doc.nodes){
  assert.ok(!node.matrix && !node.scale && !node.translation && !node.rotation);
  const ids=JSON.parse(node.extras.ids);
  for(const id of ids){
    assert.ok(!byId.has(id),id);
    byId.set(id,[]);
  }
  for(const p of doc.meshes[node.mesh].primitives){
    assert.ok(p.attributes.COLOR_0!==undefined);
    assert.ok((p.mode??4)===4);
    const pos=floats(p.attributes.POSITION,"VEC3",3);
    const owner=floats(p.attributes._OWNER,"SCALAR",1);
    assert.equal(pos.length,owner.length*3);
    const indices=doc.accessors[p.indices],view=doc.bufferViews[indices.bufferView];
    const Index=({5121:Uint8Array,5123:Uint16Array,5125:Uint32Array})[indices.componentType];
    const offset=base+(view.byteOffset||0)+(indices.byteOffset||0);
    const ix=new Index(glb.buffer,glb.byteOffset+offset,indices.count);
    assert.equal(indices.count%3,0);
    triangles+=indices.count/3;
    for(let i=0;i<ix.length;i+=3){
      assert.ok(ix[i]<owner.length);
      assert.equal(owner[ix[i]],owner[ix[i+1]]);
      assert.equal(owner[ix[i]],owner[ix[i+2]]);
    }
    for(let i=0;i<owner.length;i++){
      const v=pos.subarray(3*i,3*i+3);
      assert.ok(v.every(Number.isFinite));
      byId.get(ids[owner[i]]).push(v);
    }
  }
}
function contains(points,x,z){
  return points.some(p=>Math.hypot(p[0]-x,p[2]-z)<.001);
}
function grade([x,z]){
  const u=Math.min(grid.cols-1,Math.max(0,(x-grid.x)/grid.step));
  const v=Math.min(grid.rows-1,Math.max(0,(z-grid.z)/grid.step));
  const i=Math.min(Math.floor(u),grid.cols-2),j=Math.min(Math.floor(v),grid.rows-2);
  const k=j*grid.cols+i;
  const row=p=>grid.heights[p]*(1-u+i)+grid.heights[p+1]*(u-i);
  return row(k)*(1-v+j)+row(k+grid.cols)*(v-j);
}
assert.equal(byId.size,buildings.length+roads.length+bridges.length+2);
for(const b of buildings){
  const points=byId.get(b.structureId);
  for(const [x,z] of b.ring)assert.ok(contains(points,x,z),b.structureId);
  const h=points.map(p=>p[1]);
  assert.ok(Math.abs(Math.max(...h)-Math.max(...b.ring.map(grade))-b.height_m)<.001,b.structureId);
  assert.ok(Math.min(...h)<=Math.min(...b.ring.map(grade)),b.structureId);
}
for(const r of roads)assert.ok(byId.get(r.id).length>=4,r.id);
for(const b of bridges){
  const p=byId.get(b.id);
  assert.ok(p.length>=12 && p.some(([x,,z])=>Math.hypot(b.x-x,b.z-z)<9),b.id);
}
const land=byId.get("terrain");
assert.ok(contains(land,grid.x,grid.z));
assert.ok(contains(land,grid.x+(grid.cols-1)*grid.step,grid.z+(grid.rows-1)*grid.step));
assert.ok(byId.get("river").length>20);
if(manifest.bounds[2]===1500){
  const stages=byId.get("river").slice().sort((a,b)=>a[0]-b[0]);
  for(let i=1;i<stages.length;i++)assert.ok(stages[i][1]>=stages[i-1][1]-.0001,
    "Marindi River flows uphill at "+stages[i][0]);
}
console.log("Verified metre-scale GLB", {structures:buildings.length,roads:roads.length,
  bridges:bridges.length,meshes:doc.meshes.length,triangles,bytes:glb.length});
