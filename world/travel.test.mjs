import test from "node:test";
import assert from "node:assert/strict";
import "../explorer/navigation.js";
import "../marindi/flight.js";
import "../orchard/route.js";
import "../orchard/walk.js";
import "./plan.js";
import "./mobility.js";
import "./travel.js";
import {source} from "./export.mjs";
const plan=worldPlan(source()),surface={ground:()=>0,water:()=>false};
const nav=worldMobility(plan.data,surface),travel=worldTravel(plan,nav,surface);
test("the bicycle can accelerate from rest at high display rates",()=>{
  for(const fps of [60,90,120,144]){
    const p={...travel.tour("ride").at(0),speed:0};
    for(let i=0;i<fps;i++)travel.step(p,{forward:1},1/fps);
    assert.ok(p.speed>3.3,"bike stalled at "+fps+" fps");
  }
});
test("guided visits stay within one kilometre and arrive at their landmarks",()=>{
  for(const name of ["flight","walk","ride","drive","crossing","orchard"]){
    const tour=travel.tour(name);
    assert.ok(tour.duration>5);
    for(let i=0;i<=400;i++){
      const p=tour.at(tour.duration*i/400);
      for(const k of ["x","z","yaw","height","pitch","fov"])assert.ok(Number.isFinite(p[k]),name+" "+k);
      assert.ok(Math.max(Math.abs(p.x),Math.abs(p.z))<=500.01 && p.height>1.1,name);
      if(["drive","bike"].includes(p.mode))assert.ok(nav.free(p.x,p.z,p.mode),name+" at "+i);
    }
    const p=tour.at(tour.duration);
    if(name==="flight"||name==="walk")assert.ok(Math.hypot(p.x,p.z+5)<1.2);
  }
});
test("ground controls cannot move outside the district or drive into the hall",()=>{
  const p={...travel.stops.square,mode:"drive",x:0,z:69,speed:14,yaw:0};
  for(let i=0;i<80;i++)travel.step(p,{forward:1},.05);
  assert.ok(p.z>60);
  const a={...travel.stops.air,x:-499,yaw:-Math.PI/2};
  travel.step(a,{forward:1,fast:true},1);
  assert.equal(a.x,-500);
  const door=plan.search("4 Orchard Lane")[0];
  const landing=travel.door(door);
  assert.ok(nav.free(landing.x,landing.z,"walk"));
  assert.ok(Math.hypot(landing.x-door.x,landing.z-door.z)<10);
});
test("over open water, leave aerial mode on a usable street without adding a route across water",()=>{
  const aerial={...travel.stops.air,x:0,z:0};
  const coast=worldMobility(plan.data,{...surface,water:(x,z)=>Math.hypot(x,z)<25});
  assert.equal(coast.snap(0,0,"drive"),null);
  const local=worldTravel(plan,coast,surface);
  for(const mode of ["drive","bike","walk"]){
    const landing=local.landing(aerial,mode);
    assert.ok(landing&&coast.free(landing.x,landing.z,mode),mode);
    assert.ok(Math.hypot(landing.x,landing.z)<120&&Number.isFinite(landing.yaw),mode);
  }
  assert.equal(local.landing({...aerial,mode:"walk"},"drive"),null);
});
test("the market entrance and the ATM have independent arrivals",()=>{
  const a=travel.door(plan.search("AT-002")[0]),h=travel.door(plan.search("MK-001")[0]);
  assert.ok(a.x>13&&h.z>18);
  assert.ok(nav.free(a.x,a.z,"walk")&&nav.free(h.x,h.z,"walk"));
});
test("track physical height across the Salvet bridge and finish recording metres at the hall",async()=>{
  const {runInThisContext}=await import("node:vm");
  const {readFileSync}=await import("node:fs");
  await import("../explorer/surface.js");
  await import("../marindi/kit.js");
  const T=runInThisContext(readFileSync(new URL("../miniature/vendor/three/three.min.js",import.meta.url),"utf8")+"\nTHREE");
  const surface=explorerSurface(T,plan.data),moves=worldTravel(plan,nav,surface);
  const flight=moves.tour("flight");
  let y=surface.ground(moves.stops.air.x,moves.stops.air.z)+moves.stops.air.height;
  for(let i=0;i<1201;i++){
    const p=flight.at(.01*i),height=surface.ground(p.x,p.z)+p.height;
    assert.ok(Math.abs(height-y)<.45,"A sudden elevation change at "+i/100+" seconds");
    y=height;
  }
  const low=flight.at(17),start=low.height;
  moves.step(low,{turn:1},.016);
  assert.ok(Math.abs(start-low.height)<.01);
  const walk=moves.tour("walk");
  assert.equal(walk.metres(walk.duration-10),walk.path.length);
  assert.equal(walk.metres(walk.duration),walk.path.length);
});
test("the guided car keeps right on both crossings and remains inside the road",()=>{
  for(const name of ["drive","crossing"]){
    const t=travel.tour(name);
    for(const bridge of plan.data.bridges){
      const on=t.path.nearest(bridge.x,bridge.z);
      if(on.distance>1)continue;
      const p=t.at(on.along/13);
      const side=(p.x-bridge.x)*Math.cos(p.yaw)+(p.z-bridge.z)*Math.sin(p.yaw);
      assert.ok(side>1 && side<bridge.width/2-1);
    }
    let prev=t.at(0);
    for(let i=1;i<=2000;i++){
      const p=t.at(t.duration*i/2000);
      assert.ok(nav.free(p.x,p.z,"drive"),name+" "+i);
      assert.ok(Math.hypot(p.x-prev.x,p.z-prev.z)<1.02,"lane changed abruptly at "+i);
      prev=p;
    }
  }
});
