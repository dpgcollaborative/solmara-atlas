import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {source} from "./export.mjs";
import "./plan.js";
import "./travel.js";
import "./chart.js";
import "../data/reference/explorer/navigation.js";
import "../data/reference/explorer/marindi/flight.js";
import "../orchard/route.js";
import "../orchard/walk.js";

const raw=source(readFileSync(new URL("../data/reference/explorer/district.js",import.meta.url),"utf8"));
const region={half:1500,halo:125};
const plan=worldPlan({...raw,region});
test("extended towns have one tile per structure, an overscan ring and searchable outer doors",()=>{
  assert.equal(plan.tiles.filter(s=>s.core).length,576);
  assert.equal(plan.tiles.length,676);
  assert.equal(plan.tiles.flatMap(s=>s.buildings).length,1578);
  assert.ok(plan.doors.length>1050);
  const outer=plan.doors.find(d=>Math.abs(d.x)>500);
  assert.equal(plan.search(outer.doorId)[0],outer);
  assert.equal(plan.bookmark("#ST-0516/"+outer.doorId,{}).door,outer);
  assert.equal(orchardRoute(plan.orchard).route.length.toFixed(1),"200.0");
  assert.deepEqual(plan.mounts,worldPlan(raw).mounts);
});
test("only the correct register and extent can enable regional coverage",()=>{
  assert.throws(()=>worldPlan({...source(),region}),/edition/);
  assert.throws(()=>worldPlan({...raw,region:{half:1499,halo:125}}),/tile|extent/);
});
test("the Atlas no-data value leaves coverage unknown",()=>{
  const rawGrid=raw.mobile;
  const grid=worldPlan({...raw,region,mobile:{...rawGrid,levels:rawGrid.levels.map(()=>-9999)}});
  assert.equal(grid.signal(0,0),"Unknown");
});
test("the extended map and free flight use the same local metres",()=>{
  const canvas={clientWidth:326,clientHeight:326,getBoundingClientRect:()=>({left:0,top:0,width:326,height:326}),
    ownerDocument:{createElement:()=>canvas},
    getContext:()=>new Proxy({measureText:()=>({width:17}),createRadialGradient:()=>({addColorStop(){}})},
      {get:(t,k)=>t[k]||(()=>{})})};
  const travel=worldTravel(plan,{},{ground:()=>0}),p={...travel.stops.air,x:1460,yaw:Math.PI/2};
  const pick=worldChart(plan)(canvas,p,null,true);
  assert.equal(Math.round(pick(303,43).x),1400);
  assert.equal(Math.round(pick(303,43).z),-1200);
  assert.equal(pick(-50,410).x,-1500);
  travel.step(p,{forward:1,fast:true},1);
  assert.equal(p.x,1500);
});
test("the full valley approach meets the original flight with no cut and reaches Stall 12",()=>{
  // The stall and square have a level datum in the Atlas renderer.
  const surface={ground:(x,z)=>Math.min(1,Math.max(0,(Math.hypot(x,z)-75)/55))*(Math.sin(x/90)*5+Math.cos(z/135)*2)};
  const {stops,tour}=worldTravel(plan,{},surface),full=tour("flight");
  const classic=worldTravel(worldPlan(raw),{},surface).tour("flight");
  assert.ok(full.duration>classic.duration+10);
  assert.deepEqual(full.at(0),stops.air);
  assert.ok(Math.max(Math.abs(stops.air.x),Math.abs(stops.air.z))>1050);
  assert.deepEqual(full.at(full.duration),classic.at(classic.duration));
  let p=full.at(0);
  for(let i=1;i<=full.duration*60;i++){
    const q=full.at(i/60);
    assert.ok(Math.hypot(q.x-p.x,q.z-p.z,q.height-p.height)<3.5,"track at "+i);
    assert.ok(Math.abs(q.yaw-p.yaw)<.04,"bearing at "+i);
    assert.ok(q.height>1.1&&Math.max(Math.abs(q.x),Math.abs(q.z))<=1500);
    p=q;
  }
});
