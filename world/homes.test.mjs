import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source} from "./export.mjs";
import {adapt} from "./region-pack.mjs";
import "./architecture.js";
import "./stream.js";
import "./mobility.js";
import "./thresholds.js";
import "./homes.js";

const region=process.env.MARINDI_REGION;
const read=path=>readFileSync(new URL(path,import.meta.url),"utf8");
const ref="../data/reference/explorer/";
for(const path of ["../miniature/vendor/three/three.min.js",ref+"marindi/kit.js",ref+"navigation.js",ref+"frontage.js",ref+"surface.js"]){
  const code=read(path);
  runInThisContext(region&&path.endsWith("surface.js")?adapt("surface.js",code):code,{filename:path});
}
const T=THREE,kit=MarindiKit(T);

// Local envelopes exercise the full poses without importing any meshes.
function forms(...sizes){
  const variants=sizes.map(([x,y,a,b])=>({min:[-x/2,0,a],max:[x/2,y,b]}));
  return {...variants[0],variants};
}
const fittings={
  "homes-board-door":forms(...[1.248,1.568,1.616].map(w=>[w,2.524,-.156,.156])),
  "homes-casement":forms(...[.12,.433,.12].map(z=>[1.44,1.62,-.392,z])),
  "homes-shutter":forms([2.412,1.616,0,.154],[3.119,1.616,0,.162],[2.412,1.616,0,.44]),
  "homes-louvres":forms(...[.78,1.44,1.44].map(w=>[w,1.62,-.168,.168])),
  "homes-balcony":forms(...Array(3).fill([4.2,3.12,-.95,.95])),
  "homes-common-lobby":{min:[-1.6,0,-2.2],max:[1.6,3.24,2.2]}
};
const plan=worldPlan(source(region?readFileSync(region,"utf8"):read(ref+"district.js")));
const surface=explorerSurface(T,plan.data);
const nav=worldMobility(plan.data,surface);
function fit(buildings,models){
  const items=[],travel={stops:{}};
  const place=(id,x,y,z,yaw,sx,sy,sz,opts)=>items.push({id,x,y,z,yaw,sx,sy,sz,opts});
  const result=worldHomes({buildings,models,travel,nav,place,plan,surface});
  return {...result,items,stop:travel.stops.frontage,balcony:travel.stops.balcony};
}
function at(item,u,v,d){
  const {x,y,z,yaw,sx,sy,sz}=item;
  return [x+Math.cos(yaw)*sx*u+Math.sin(yaw)*sz*d,y+v*sy,z-Math.sin(yaw)*sx*u+Math.cos(yaw)*sz*d];
}

test("no kit leaves the original facade and bookmarks alone",()=>{
  assert.equal(fit(null).items.length,0);
  assert.equal(fit(null,{}).stop,undefined);
});

function fixture(entrance,floor,apartment){
  const b={...plan.doors.find(d=>d.building.kind==="housing").building,detail:"plain",floors:2,
    housingKind:apartment?"apartments":"house",label:"Test",height_m:2*floor+.62,
    form:"flat",roof:"tile",base:"slab",wall:"masonry",entrance:[100+entrance,105],
    ring:apartment?[[100,105],[112,105],[110,100],[102,100]]:[[100,105],[112,105],[112,100],[100,100]]};
  const buildings=worldArchitecture(T,kit,plan.data,{ground:()=>0},[{id:"fixture",x:106,z:102,size:125,buildings:[b]}]);
  // Hold the choice of styling constant across the two clearances.
  const result=fit({fitHomes:visit=>buildings.fitHomes((p,n)=>visit({...p,seed:0},n))},fittings);
  buildings.dispose();
  return result.items.map(i=>i.id);
}

test("the full lobby recess fits both side walls of a tapering apartment",()=>{
  assert.ok(fixture(6,3,true).includes("homes-common-lobby"));
  for(const s of [1.9,10.1]){
    const names=fixture(s,3,true);
    assert.ok(!names.includes("homes-common-lobby"));
    assert.ok(names.includes("homes-board-door"));
  }
});

test("the balcony soffit clears the ground floor openings",()=>{
  assert.ok(fixture(6,3,false).includes("homes-balcony"));
  const low=fixture(6,2.7,false);
  assert.ok(!low.includes("homes-balcony"));
  assert.ok(low.includes("homes-board-door"));
  assert.ok(low.includes("homes-casement"));
});

for(const streaming of [false,true])test("door recess and selected roof survive LOD changes, streaming "+streaming,()=>{
  const b={...plan.doors.find(d=>d.building.kind==="housing").building,detail:"plain",floors:1,
    label:"Test",height_m:4.8,form:"gable",roof:"tile",base:"slab",entrance:[105,106],
    ring:[[100,100],[100,106],[110,106],[110,100]]};
  const make=()=>worldArchitecture(T,kit,{...plan.data,region:streaming&&{half:1500}},
    {ground:()=>0},[{id:"fixture",x:105,z:103,size:125,buildings:[b]}]);
  const original=make(),fitted=make();
  const models={"homes-board-door":fittings["homes-board-door"]};
  const {items}=fit(fitted,models);
  assert.equal(items.length,1);
  assert.deepEqual(fitted.group.userData.entrances,original.group.userData.entrances);
  const door=fitted.group.userData.entrances.get(b.id),model=models[items[0].id].variants[items[0].opts.variant];
  const [x,y,z]=at(items[0],0,.024,.12);
  assert.ok(Math.hypot(x-door.doorX,y-door.y,z-door.doorZ)<1e-6);
  for(const height of [1.6,400,1.6]){
    for(const w of [original,fitted])w.update(105,107,height);
    const ray=new T.Raycaster(new T.Vector3(105,20,103),new T.Vector3(0,-1,0));
    const hit=w=>ray.intersectObjects(w.group.children.filter(m=>m.visible))[0];
    const a=hit(original),c=hit(fitted);
    assert.equal(a.point.y,c.point.y);
    if(streaming)assert.equal(c.object.userData.owners.find(o=>c.faceIndex<o.end).id,b.structureId);
    if(height<2){
      // The host can stay visible behind the joinery as it fades out,
      // but neither plaster nor painted trim can run through the leaf.
      const front=new T.Raycaster(new T.Vector3(x,1,107),new T.Vector3(0,0,-1));
      const hit=front.intersectObjects(fitted.group.children.filter(m=>m.visible))[0];
      assert.ok(hit.point.z<at(items[0],0,1,model.min[2])[2]);
      // Avoid bright seams at the lintel where a shorter strip of plaster
      // meets its full-height neighbour. Both follow one wall gradient.
      const {position,color}=hit.object.geometry.attributes;
      const level=[];
      for(let i=0;i<position.count;i++){
        if(Math.abs(position.getZ(i)-105.71)<.001&&Math.abs(position.getX(i)-105)<1&&
           Math.abs(position.getY(i)-2.68)<.001)level.push(color.getX(i));
      }
      assert.ok(level.length&&Math.min(...level)>Math.max(...level)*.78);
    }else if(streaming)assert.equal(original.stats.triangles,fitted.stats.triangles);
  }
  original.dispose();
  fitted.dispose();
});

test("G2 fronts use the playable homes across the map, preserving doors and pedestrian space",()=>{
  const buildings=worldArchitecture(T,kit,plan.data,surface,plan.tiles);
  const old=structuredClone(buildings.group.userData.entrances);
  const {items,stop,stats,balcony}=fit(buildings,fittings);
  assert.deepEqual(buildings.group.userData.entrances,old);
  assert.deepEqual(nav.obstacles,[]);
  assert.equal(stop.mode,"walk");
  assert.ok(stop.title&&nav.free(stop.x,stop.z,"walk"));
  const visible=(item,view)=>Math.hypot(item.x-view.x,item.z-view.z)<item.opts.near&&
    Math.cos(Math.atan2(item.x-view.x,view.z-item.z)-view.yaw)>.8;
  assert.ok(items.some(t=>t.id==="homes-shutter"&&t.opts.variant===1&&visible(t,stop)));
  assert.ok(balcony.title&&nav.free(balcony.x,balcony.z,"walk"));
  assert.ok(items.some(t=>t.id==="homes-balcony"&&visible(t,balcony)));
  const home=new Map(plan.doors.filter(d=>d.building.kind==="housing").map(d=>[d.building.structureId,d.building]));
  const doors=new Set(),kinds=new Set(),poses=new Set(),districts=new Set();
  for(const item of items){
    const {id,opts,sx,sy,sz}=item,b=home.get(opts.structureId);
    kinds.add(id);
    assert.ok(b&&old.has(b.id));
    assert.ok(opts.near>0&&opts.near<opts.aerial&&opts.aerial<opts.far);
    assert.ok([sx,sy,sz].every(s=>s>0&&Number.isFinite(s)));
    poses.add(id+"-"+opts.variant);
    const e=old.get(b.id),{min,max}=fittings[id].variants?.[opts.variant]||fittings[id];
    const [,y]=at(item,0,min[1],0);
    assert.ok(y>=e.y-.2&&y+sy*(max[1]-min[1])<=e.y+b.height_m);
    if(id==="homes-balcony"){
      // These hosts already have a guard and an upper-floor gallery.
      assert.notEqual(b.detail,"veranda");
      assert.notEqual(b.housingKind,"apartments");
      assert.ok(b.floors>1&&y>e.y+2.55);
      assert.deepEqual([sx,sy,sz],[1,1,1]);
      assert.ok(opts.variant===0||opts.variant===1);
    }
    if(id==="homes-board-door"||id==="homes-common-lobby"){
      assert.ok(!doors.has(b.structureId));
      doors.add(b.structureId);
      districts.add(b.entrance.map(v=>Math.floor((v+plan.half)/1000)).join("/"));
      if(id==="homes-board-door"){
        const [u,h,v]=at(item,0,.024,.12);
        assert.ok(Math.hypot(e.doorX-u,e.doorZ-v,e.y-h)<1e-6,b.label);
      }else{
        const [u,h,v]=at(item,0,.10,2.2);
        assert.ok(Math.hypot(e.doorX-u,e.doorZ-v,e.y-h)<1e-6,b.label);
      }
    }
    for(const u of [min[0],max[0]])for(const d of [min[2],max[2]]){
      const [x,,z]=at(item,u,0,d);
      const inside=b.ring.filter(([a,c],i)=>{
        const [r,t]=b.ring[(i+1)%b.ring.length];
        return (c>z)!==(t>z)&&x<a+(r-a)*(z-c)/(t-c);
      }).length%2;
      assert.ok(inside,id+" outside "+b.label);
    }
  }
  assert.deepEqual(kinds,new Set(Object.keys(fittings)));
  for(const name of ["shutter","casement","louvres"])for(const v of [0,1,2])
    assert.ok(poses.has("homes-"+name+"-"+v));
  assert.ok(poses.has("homes-board-door-2"));
  assert.equal(districts.size,region?9:1);
  assert.ok(doors.size>home.size*.8);
  assert.equal(stats.doors,doors.size);
  assert.ok(stats.windows>doors.size);
  if(region){
    const b=plan.search(stop.title)[0].building;
    const camera=new T.PerspectiveCamera(stop.fov,1.6,.065,20500);
    const eye=surface.ground(stop.x,stop.z)+stop.height;
    camera.position.set(stop.x,eye,stop.z);
    camera.lookAt(stop.x+Math.sin(stop.yaw),eye+Math.tan(stop.pitch),stop.z-Math.cos(stop.yaw));
    camera.updateMatrixWorld(true);
    const point=new T.Vector3();
    for(const [x,z] of b.ring){
      point.set(x,surface.ground(x,z),z).project(camera);
      assert.ok(Math.abs(point.x)<.95&&Math.abs(point.y)<.98,"house corner clipped");
    }
    const steps=worldThresholds(T,kit,plan,surface,nav,buildings.group.userData.entrances);
    steps.update(stop.x,stop.z,stop.height);
    let seen=0;
    for(const mesh of steps.group.children){
      const positions=mesh.geometry.attributes.position;
      for(let i=0;i<positions.count;i++){
        point.fromBufferAttribute(positions,i);
        if(Math.hypot(point.x-b.entrance[0],point.z-b.entrance[1])>4||
           point.y<surface.ground(point.x,point.z))continue;
        point.project(camera);
        assert.ok(Math.abs(point.y)<.98&&Math.abs(point.x)<.98,"entry step clipped");
        seen++;
      }
    }
    assert.ok(seen>0);
  }
  buildings.dispose();
});
