import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source} from "./export.mjs";
import {adapt} from "./region-pack.mjs";
import "../marindi/kit.js";
import "../explorer/navigation.js";
import "../explorer/frontage.js";
import "../explorer/surface.js";
import "./stream.js";
import "./architecture.js";
import "./landscape.js";
import "./mobility.js";
import "./verges.js";
import "./thresholds.js";

const T=runInThisContext(readFileSync(new URL("../miniature/vendor/three/three.min.js",import.meta.url),"utf8")+"\nTHREE");
const kit=MarindiKit(T);
function house(x=160,z=120){
  const entrance=[x,z],gate=[x,z+2];
  return {id:"test",entrance,ring:[[x-5,z],[x+5,z],[x+5,z-5],[x-5,z-5]],
    addresses:[{entrance,gate,path:[entrance,gate,[x,z+7]]}]};
}
function example({b=house(),roads=[],others=[],obstacles=[],floor=1.38,offset=.32,ground=(x,z)=>-.09*(z-120)}={}){
  const [x,z]=b.entrance;
  const entries=new Map([[b.id,{x,z,doorX:x+offset,doorZ:z-.91,y:floor}]]);
  const data={buildings:[b,...others],roads};
  const nav={obstacles};
  const surface={ground,water:()=>false};
  const result=worldThresholds(T,kit,{data,mounts:[]},surface,nav,entries);
  result.update(x,z,2);
  return {...result,entries};
}
function highest(group,x,z){
  group.updateMatrixWorld(true);
  return new T.Raycaster(new T.Vector3(x,300,z),new T.Vector3(0,-1,0)).intersectObject(group)[0]?.point.y;
}

test("a landing meets the illustrated porch and the flight grades to the downhill toe",()=>{
  const {group,height,entries}=example();
  assert.ok(entries.thresholds.has("test"));
  assert.ok(Math.abs(highest(group,160.32,120.4)-1.38)<.025);
  assert.equal(highest(group,160.32,119.7),undefined);
  assert.ok(Math.abs(highest(group,160.94,121)-2.1)<.45,"handrail");
  let previous=1.38,last,changes=0;
  for(let i=0;i<130;i++){
    const x=160.32,z=120+i*.04,top=highest(group,x,z);
    if(top===undefined)continue;
    assert.ok(top<=previous+.001 && previous-top<.22);
    assert.ok(Math.abs(height(x,z)-top)<.22);
    if(previous-top>.05)changes++;
    previous=top;last=z;
  }
  assert.ok(changes>=7 && previous+.09*last-.09*120<.23);
  assert.ok(Math.abs(height(160,129)+.81)<1e-8);
  assert.ok(Math.abs(height(175,120))<1e-8);
});

test("a short front yard turns the flight along the wall and keeps the footway clear",()=>{
  const b=house(),roads=[{width:6,points:[[140,126.4],[180,126.4]]}];
  b.addresses[0].gate=[157,121];
  const {group,entries,height}=example({b,roads,ground:()=>0,floor:1.75});
  assert.ok(entries.thresholds.has("test"));
  assert.ok(highest(group,158,120.7)>0);
  let prior=1.75;
  for(let i=0;i<90;i++){
    const h=height(160.32-i*.05,120.71);
    assert.ok(h<=prior+.001 && prior-h<.21);
    prior=h;
  }
  for(const m of group.children){
    const p=m.geometry.attributes.position;
    for(let i=0;i<p.count;i++)assert.ok(p.getZ(i)<126.4-3-1.66);
  }
});

test("an unrelated walk, street, obstruction or wall cannot be buried by the old stairs",()=>{
  const walk={...house(166,125),id:"other",ring:[[169,129],[170,129],[170,128],[169,128]],
    addresses:[{path:[[154,120.3],[166,120.3]]}]};
  const other={...walk,addresses:[],ring:[[158,123],[164,123],[164,120.6],[158,120.6]]};
  for(const fixture of [{others:[walk]},{others:[other]},{obstacles:[{x:160,z:120.33,radius:.4}]},
    {roads:[{width:2,points:[[150,121.2],[165,121.2]]}]}]){
    const {entries,group}=example(fixture);
    assert.ok(entries.thresholds.has("test"));
    assert.equal(group.children.length,0);
  }
});

test("the public square, Orchard lane, hospital and protected entries retain their own treatment",()=>{
  for(const b of [house(5,65),house(-469,-166),{...house(),siteId:"HF-002"},{...house(),protected:true}]){
    const {entries,group}=example({b,ground:()=>0});
    assert.ok(!entries.thresholds.has("test"));
    assert.equal(group.children.length,0);
  }
});

test("local meshes retire above street level and return without changing collisions",()=>{
  const obstacles=[],scene=example({obstacles});
  const first=scene.group.children.slice();
  assert.ok(first.length && first.every(m=>m.isMesh&&m.geometry.attributes.position.array.every(Number.isFinite)));
  scene.update(160,120,1.9);
  assert.deepEqual(scene.group.children,first);
  scene.update(160,120,140);
  assert.equal(scene.group.children.length,0);
  scene.update(160,120,1.9);
  assert.equal(scene.group.children.length,first.length);
  assert.deepEqual(obstacles,[]);
});

test("shared walks are reserved once and remain clear even for the first owner",()=>{
  const b=house(),path=b.addresses[0].path;
  const other={...house(220,133),id:"second",addresses:[{path:[...path].reverse()}]};
  const {stats,entries,group}=example({b,others:[other]});
  assert.equal(stats.walkSegments,2);
  assert.ok(entries.thresholds.has(b.id));
  assert.equal(group.children.length,0);
});

test("mapped approaches stay open and tall entries meet their illustrated thresholds",t=>{
  const region=process.env.MARINDI_REGION;
  const raw=region?source(readFileSync(region,"utf8")):source();
  if(region){
    const text=readFileSync(new URL("../data/reference/explorer/surface.js",import.meta.url),"utf8");
    runInThisContext(adapt("surface.js",text));
  }
  const plan=worldPlan(raw),{data,tiles,mounts}=plan;
  const surface=explorerSurface(T,data),nav=worldMobility(data,surface);
  const buildings=worldArchitecture(T,kit,data,surface,tiles);
  const entries=buildings.group.userData.entrances;
  nav.obstacles.push(...worldLandscape(T,kit,data,surface,tiles,mounts).trunks);
  nav.obstacles.push(...worldVerges(T,kit,plan,surface,nav).obstacles);
  const before=nav.obstacles.length,start=performance.now();
  const scene=worldThresholds(T,kit,plan,surface,nav,entries);
  t.diagnostic(JSON.stringify({version:data.version,buildMs:Math.round(performance.now()-start),...scene.stats}));
  assert.equal(nav.obstacles.length,before);
  assert.equal(entries.thresholds.size,scene.stats.flights+scene.stats.omitted);
  assert.ok(scene.stats.flights>(region?2400:30));
  const {ground}=surface;
  for(const {path,width} of nav.roads){
    const edge=width/2+(width>3?1.66:0);
    for(let i=0;i<path.length;i+=.42){
      const p=path.at(i);
      for(const s of [-edge,0,edge]){
        const x=p.x+s*Math.cos(p.yaw),z=p.z+s*Math.sin(p.yaw);
        assert.equal(scene.height(x,z),ground(x,z));
      }
    }
  }
  let samples=0;
  for(const b of data.buildings){
    if(b.siteId)assert.ok(!entries.thresholds.has(b.id));
    if(!entries.thresholds.has(b.id) || samples>=14)continue;
    const e=entries.get(b.id),{doorX,doorZ,y}=e;
    if(y-ground(doorX,doorZ)<.8)continue;
    for(let k=0;k<36;k++){
      const a=k*Math.PI/18,x=doorX+1.55*Math.cos(a),z=doorZ+1.55*Math.sin(a);
      if(Math.abs(scene.height(x,z)-y)>.02 || y-ground(x,z)<.7)continue;
      scene.update(x,z,1.63);
      const hit=highest(scene.group,x,z);
      assert.ok(Math.abs(hit-y)<.04,JSON.stringify({id:b.id,x,z,y,hit}));
      buildings.update(x,z,1.63);
      assert.ok(entries.thresholds.has(b.id));
      samples++;
      break;
    }
  }
  assert.ok(samples>=5);
  for(const path of Object.values(nav.paths)){
    if(!path)continue;
    for(let i=0;i<path.length;i+=.35){
      const {x,z}=path.at(i);
      assert.equal(scene.height(x,z),ground(x,z));
    }
  }
  scene.update(0,0,400);
  assert.equal(scene.group.children.length,0);
  buildings.dispose();
});
