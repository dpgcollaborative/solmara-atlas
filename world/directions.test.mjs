import assert from "node:assert/strict";
import test from "node:test";
import {readFileSync} from "node:fs";
import {source} from "./export.mjs";
import "../data/reference/explorer/navigation.js";
import "../data/reference/explorer/marindi/flight.js";
import "../orchard/route.js";
import "../orchard/walk.js";
import "./mobility.js";
import "./directions.js";
import "./travel.js";
const a={doorId:"a",path:[[37,51],[37,53],[42,58],[42,64]]};
const b={doorId:"b",path:[[81,77],[81,75],[81,64]]};
const pose={x:42,z:64};
function testNav(blocked=()=>false){
  return {
    free:(x,z)=>!blocked(x,z),
    route:(p,q)=>explorerPath([[p.x,p.z],[q.x,q.z]])
  };
}
test("a registered walk uses both mapped gates and every bend, without changing its source",()=>{
  const journey=worldDirections(testNav(),a,b,"walk");
  assert.deepEqual(journey.path.points,[[37,53],[42,58],[42,64],[81,64],[81,75]]);
  assert.equal(journey.departure,"gate");
  assert.equal(journey.arrival,"gate");
  assert.equal(a.path[0][1],51);
  const road=worldDirections(testNav(),pose,b,"drive");
  assert.deepEqual(road.path.points,[[42,64],[81,64]]);
  assert.equal(road.arrival,"street");
  assert.equal(road.mode,"drive");
});
test("no detour through a wall, over water or across the boundary",()=>{
  const nav=testNav((x,z)=>z>68&&z<69);
  const journey=worldDirections(nav,pose,b,"walk");
  assert.equal(journey.arrival,"street");
  assert.deepEqual(journey.path.points.at(-1),[81,64]);
  const cut={...b,path:[[81,77],[81,75],[81,1506],[81,64]]};
  assert.equal(worldDirections(testNav((x,z)=>z>1500),pose,cut,"walk").arrival,"street");
  assert.equal(worldDirections(testNav((x,z)=>x>52&&x<55),pose,b,"bike"),null);
  assert.equal(worldDirections({...nav,route:()=>null},a,b,"walk"),null);
});
test("a camera ray rejects a neighbour or a tree in front of the door",()=>{
  const data=worldPlan(source()).data;
  const nav=worldMobility({...data,buildings:[{ring:[[165,139],[165,141],[166,141],[166,139]]}]},{water:()=>false});
  assert.equal(nav.sight(164,140,169,140),false);
  assert.equal(nav.sight(164,141.2,169,141.2),true);
  nav.obstacles.push({x:165,z:141.2,radius:.4});
  assert.equal(nav.sight(164,141.2,169,141.2),false);
});
test("the hospital ride continues on foot with a continuous counter and pose",()=>{
  const base=source(readFileSync(new URL("../data/reference/explorer/district.js",import.meta.url),"utf8"));
  const plan=worldPlan({...base,region:{half:1500,halo:125}});
  const path=[[545.65,-832.37],[547.68,-831.82],[548.5,-830.32],[548.85,-818.59]];
  plan.doors.push({siteId:"HF-002",path});
  const nav={paths:{hospital:explorerPath([[20,-818.59],path.at(-1)])},free:()=>true};
  const travel=worldTravel(plan,nav,{ground:()=>0}),trip=travel.tour("hospital");
  const start=trip.at(0),finish=trip.at(trip.duration);
  assert.equal(start.mode,"bike");
  assert.equal(finish.mode,"walk");
  assert.deepEqual(trip.path.points.at(-1),path[1]);
  assert.ok(Math.hypot(finish.x-path[1][0],finish.z-path[1][1])<.01);
  assert.ok(Math.abs(trip.metres(trip.duration)-trip.path.length)<.001);
  let prev=start,at=0;
  for(let t=0;t<trip.duration;t+=1/60){
    const p=trip.at(t);
    const turn=Math.atan2(Math.sin(p.yaw-prev.yaw),Math.cos(p.yaw-prev.yaw));
    assert.ok(Math.hypot(p.x-prev.x,p.z-prev.z)<.18);
    assert.ok(Math.abs(turn)<.055);
    assert.ok(trip.metres(t)>=at-1e-6);
    at=trip.metres(t);prev=p;
  }
});
