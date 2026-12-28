import assert from "node:assert/strict";
import test from "node:test";
import {frames,rate,cut,valley} from "./reel.mjs";
import "../data/reference/explorer/district.js";
import "../explorer/navigation.js";
import "../marindi/flight.js";
import "../orchard/route.js";
import "../orchard/walk.js";
import "./plan.js";
import "./travel.js";
import "./mobility.js";
test("the film uses continuous registered routes with a separate actor clock",()=>{
  const plan=worldPlan(marindiDistrict),surface={ground:()=>0,water:()=>false};
  const travel=worldTravel(plan,worldMobility(plan.data,surface),surface);
  const modes=new Set(),skies=new Set();
  let prev;
  for(let i=0;i<frames;i++){
    const f=cut(travel,i/rate),p=f.pose;
    if(prev?.scene===f.scene)assert.ok(Math.hypot(p.x-prev.pose.x,p.z-prev.pose.z)<4,"camera jump at "+i/rate);
    assert.ok(Number.isFinite(p.x+p.z+p.height+p.pitch+p.yaw+f.time));
    assert.ok(Math.max(Math.abs(p.x),Math.abs(p.z))<=500);
    modes.add(p.mode);skies.add(f.weather);prev=f;
  }
  assert.equal(modes.size,4);assert.equal(skies.size,3);
  assert.ok(Math.hypot(prev.pose.x,prev.pose.z+5)<1.2);
});
test("the valley film contains the real drive, bike and foot legs and finishes inside the region",()=>{
  const plan=worldPlan({...marindiDistrict,region:{half:1500,halo:125}});
  const path=[[545.65,-832.37],[547.68,-831.82],[548.5,-830.32],[548.85,-818.59]];
  plan.doors.push({siteId:"HF-002",path});
  const nav={paths:{valley:explorerPath([[1455,1227],[287,243],[41,34]]),
    hospital:explorerPath([[-805,-818.59],path.at(-1)])},free:()=>true};
  const travel=worldTravel(plan,nav,{ground:()=>0});
  travel.stops.hospital={...travel.stops.bridge,x:557.9,z:-825.12};
  const modes=new Set();
  let prev;
  for(let i=0;i<frames;i++){
    const f=valley(travel,i/rate),p=f.pose;
    if(prev?.scene===f.scene)assert.ok(Math.hypot(p.x-prev.pose.x,p.z-prev.pose.z)<4,"camera jump at "+i/rate);
    assert.ok(Number.isFinite(p.x+p.z+p.height+p.pitch+p.yaw+f.time));
    assert.ok(Math.max(Math.abs(p.x),Math.abs(p.z))<=1500);
    modes.add(p.mode);prev=f;
  }
  assert.equal(modes.size,4);
});
