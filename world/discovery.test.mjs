import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source} from "./export.mjs";
import {adapt} from "./region-pack.mjs";
import "./discovery.js";
import "./driving.js";
import "./flying.js";

const region=process.env.MARINDI_REGION;
const view="../data/reference/explorer/";
const read=path=>readFileSync(new URL(path,import.meta.url),"utf8");
for(const path of ["../miniature/vendor/three/three.min",...["kit","people","vehicles","flight"].map(s=>view+"marindi/"+s),
  view+"navigation",view+"surface","../orchard/route","../orchard/walk","../orchard/houses","../orchard/life",
  "../orchard/gardens","../orchard/street","../orchard/public","mobility","travel","scene","landscape","verges","hospital"]){
  const text=read(path+".js");
  runInThisContext(region&&path===view+"surface"?adapt("surface.js",text):text,{filename:path});
}
const plan=worldPlan(source(region?readFileSync(region,"utf8"):read(view+"district.js")));
const surface=explorerSurface(THREE,plan.data),kit=MarindiKit(THREE);
const {local}=worldOrchard(THREE,kit,plan.orchard);
const nav=worldMobility(plan.data,surface,local);
if(region)nav.obstacles.push(...worldHospital(THREE,kit,plan,surface).obstacles);
nav.obstacles.push(...worldLandscape(THREE,kit,plan.data,surface,plan.tiles,plan.mounts).trunks);
nav.obstacles.push(...worldVerges(THREE,kit,plan,surface,nav).obstacles);
nav.obstacles.push(...plan.mounts.map(m=>({...m,radius:1.55})));
const travel=worldTravel(plan,nav,surface);
const create=()=>worldDiscovery(plan,nav,travel);
const ids=["river","island","school","orchard","market","stall"];

test("only voluntary travel earns stamps, never a jump, tour, idle frame or wrong mode",()=>{
  const trail=create(),p=travel.stops.air;
  assert.equal(trail.status(p).active,false);
  assert.equal(trail.status(p).target,null);
  trail.start();
  const first=trail.status(p).target;
  const jump={...p,x:first.x,z:first.z};
  const launch=trail.nearby();
  for(let i=0;i<20;i++){
    travel.step(launch,{forward:1},.05);
    assert.equal(trail.update(launch,.05,true).earned,0);
  }
  for(const manual of [true,false,true])assert.equal(trail.update(jump,.05,manual).earned,0);
  const tour=travel.tour("flight");
  for(let t=0;t<tour.duration;t+=.05)assert.equal(trail.update(tour.at(t),.05,false).earned,0);
  for(const mode of ["walk","fly"]){
    const q={...trail.nearby(),mode};
    for(let i=0;i<1000;i++){
      q.x+=(first.x-q.x)*.01;q.z+=(first.z-q.z)*.01;
      assert.equal(trail.update(q,.05,mode==="walk").earned,0);
    }
  }
  trail.stop();
  assert.equal(trail.status(p).target,null);
  const other=create();
  assert.equal(other.status(p).earned,0);
});

test("guidance points right for a target clockwise across north and left on the other side",()=>{
  const trail=create(),p=trail.nearby();
  const {x,z}=trail.status(p).target;
  for(const yaw of [-.25,.25,2*Math.PI-.25]){
    const target=trail.status({...p,x,z:z+25,yaw}).target;
    assert.equal(target.distance,25);
    assert.ok(Math.abs(target.direction+(yaw>.25?yaw-2*Math.PI:yaw))<1e-8);
  }
  p.x=999;
  assert.notEqual(trail.nearby().x,p.x);
});

for(const [dt,fast] of [[1/60,false],[.09,false],[.05,true]])test("six nearby starts with "+(fast?"Shift + Up":"Up")+" on the G2 map at dt="+dt,t=>{
  const trail=create(),times=[];
  const marker=worldDiscoveryMarker(THREE,surface);
  assert.equal(marker.group.visible,false);
  const {stops}=travel;
  for(const [index,id] of ids.entries()){
    const p=trail.nearby(),state=trail.status(p),{target}=state;
    assert.equal(state.total,6);
    assert.deepEqual(state.stamps.map(s=>s.id),ids);
    assert.equal(target.id,id);
    assert.equal(p.mode,["fly","drive","bike","walk","walk","walk"][index]);
    assert.equal(target.mode,p.mode);
    assert.ok(target.title&&target.action);
    assert.ok(Math.abs(target.direction)<1e-5);
    assert.ok(target.distance>12);
    if(id==="river")assert.ok(explorerPath(plan.data.river).nearest(p.x,p.z).distance<.1);
    if(id==="orchard")assert.equal(target.title,plan.search("D-0516-10584")[0].title);
    if(id==="market")assert.equal(target.z,plan.search("MK-001")[0].z);
    if(id==="stall")assert.equal(target.z,stops.stall.z);
    marker.update(target,p,0);
    assert.ok(marker.group.visible);
    assert.equal(marker.group.position.x,target.x);
    assert.equal(marker.group.position.z,target.z);
    const camera=new THREE.PerspectiveCamera(p.fov,.6,.065,20500);
    camera.position.set(p.x,surface.ground(p.x,p.z)+p.height,p.z);
    camera.rotation.set(p.pitch,-p.yaw,0,"YXZ");
    camera.updateMatrixWorld();
    const screen=marker.group.position.clone().project(camera);
    assert.ok(Math.abs(screen.x)<.7&&Math.abs(screen.y)<.8&&screen.z<1,id);
    let elapsed=0,closest=Infinity,s=trail.update(p,dt,true);
    assert.equal(s.earned,index);
    while(!s.event&&elapsed<48){
      if(p.mode!=="fly")assert.ok(nav.free(p.x,p.z,p.mode),id);
      if(id==="island"){
        const bridge=plan.data.bridges.find(b=>b.name==="Island Road");
        closest=Math.min(closest,Math.hypot(p.x-bridge.x,p.z-bridge.z));
      }
      travel.step(p,{forward:1,fast},dt);
      s=trail.update(p,dt,true);
      elapsed+=dt;
    }
    assert.equal(s.event?.id,id);
    assert.equal(s.earned,index+1);
    if(id==="island")assert.ok(closest<2);
    assert.equal(trail.update(p,dt,true).event,null);
    marker.update(s.target,p,elapsed);
    assert.equal(marker.group.visible,!s.done);
    times.push([id,elapsed.toFixed(1)]);
    trail.stop();
    assert.equal(trail.status(p).target,null);
    trail.start();
    assert.equal(trail.status(p).earned,index+1);
  }
  assert.equal(trail.status(stops.stall).done,true);
  assert.equal(trail.nearby(),null);
  trail.reset();
  assert.equal(trail.status(stops.air).target.id,ids[0]);
  assert.equal(trail.status(stops.air).earned,0);
  t.diagnostic(JSON.stringify(times));
});
