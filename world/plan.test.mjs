import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {source,pack,verify} from "./export.mjs";
import "./plan.js";
import "../orchard/route.js";
import "../explorer/navigation.js";
const district=source();
test("field district, one owner for every plan and one square km of tiles",()=>{
  const plan=worldPlan(district);
  assert.equal(verify().edition,"2026.8");
  assert.equal(plan.tiles.filter(s=>s.core).length,64);
  assert.equal(plan.tiles.filter(s=>s.core).reduce((a,s)=>a+s.size*s.size,0),1e6);
  assert.equal(plan.doors.length,895);
  assert.equal(plan.data.roads.length,554);
  assert.equal(new Set(plan.tiles.flatMap(s=>s.buildings.map(b=>b.structureId))).size,1332);
  assert.ok(plan.doors.every(d=>Math.max(Math.abs(d.x),Math.abs(d.z))<=500));
  assert.equal(plan.search("4 orchard lane")[0].doorId,"D-0516-10584");
  assert.equal(plan.search("at-002")[0].x,12.95);
  assert.equal(plan.search("MARKET HALL").length,2);
  const study=orchardRoute(plan.orchard);
  assert.ok(Math.abs(study.route.length-200)<.01);
  assert.equal(plan.signal(0,0),"Reliable 4G");
});
test("reject mismatched data and missing or duplicate keys before rendering",()=>{
  assert.throws(()=>worldPlan({...district,housingVersion:"2026.7-H1"}),/edition/i);
  assert.throws(()=>worldPlan({...district,additionalBuildings:[district.buildings[0]]}),/Duplicate/);
  assert.throws(()=>worldPlan({...district,buildings:district.buildings.filter(b=>b.siteId!=="MK-001")}),/market/i);
  const bad={...district.buildings[0],structureId:null};
  assert.throws(()=>worldPlan({...district,buildings:[bad,...district.buildings.slice(1)]}),/key/i);
  assert.throws(()=>source('globalThis.marindiDistrict = alert("bad")'),/JSON/);
});
test("neutral tile export reassembles the whole district and only changed tiles need regeneration",()=>{
  const out=pack(district);
  assert.equal(out.manifest.units,"m");
  assert.deepEqual(out.manifest.origin,district.center);
  assert.ok(out.manifest.tiles.every(t=>typeof t.digest==="string"&&out.files.has(t.path)));
  const ids=out.manifest.tiles.flatMap(t=>JSON.parse(out.files.get(t.path)).buildings.map(b=>b.structureId));
  assert.equal(ids.length,1332);
  assert.equal(new Set(ids).size,ids.length);
  const changed=structuredClone(district);
  changed.buildings[0].finish="#a17349";
  const updated=pack(changed);
  assert.equal(updated.manifest.tiles.filter((t,i)=>t.digest!==out.manifest.tiles[i].digest).length,1);
  const sorted=pack({...district,buildings:district.buildings.slice().reverse()});
  assert.deepEqual(sorted.manifest.tiles,out.manifest.tiles);
  const network=JSON.parse(out.files.get("network.json"));
  assert.equal(network.roads.length,554);
  assert.equal(network.bridges.length,2);
  assert.ok(!JSON.stringify(network).includes("HH-0000001\""+",\"destination"));
});
test("fitted veranda sockets face out, avoid registered doors and stay deterministic",()=>{
  const a=worldPlan(district),b=worldPlan({...district,buildings:district.buildings.slice().reverse()});
  assert.deepEqual(a.mounts,b.mounts);
  assert.ok(a.mounts.length>=3);
  for(const p of a.mounts){
    assert.ok(p.x>=-500&&p.x<=500&&p.z>=-500&&p.z<=500);
    assert.ok(a.doors.every(d=>Math.hypot(d.x-p.x,d.z-p.z)>2.5));
    assert.ok(a.data.buildings.some(b=>b.structureId===p.structureId && b.detail==="veranda"));
  }
});
test("G2 accepts its A4 and H3 pair together and rejects mixed neighbourhoods",()=>{
  const current={...district,version:"2026.8-G2",addressVersion:"2026.8-A4",housingVersion:"2026.8-H3"};
  assert.equal(worldPlan(current).data.version,"2026.8-G2");
  for(const k of ["version","addressVersion","housingVersion"]){
    assert.throws(()=>worldPlan({...current,[k]:district[k]}),/edition/i);
  }
  assert.equal(new Set(worldPlan(current).mounts.map(m=>m.structureId)).size,worldPlan(current).mounts.length);
});
test("a bookmark can select the current Orchard or resolve a register door by stable ID",()=>{
  const plan=worldPlan(district),stops={air:{},orchard:{}};
  assert.deepEqual(plan.bookmark("#orchard",stops),{id:"orchard"});
  assert.equal(plan.bookmark("#ST-0516/D-0516-10584",stops).door.title,"4 Orchard Lane");
  assert.deepEqual(plan.bookmark("#ST-0021/D-0516-10584",stops),{id:"air",missing:true});
  assert.deepEqual(plan.bookmark("#toString",stops),{id:"air",missing:true});
  assert.deepEqual(plan.bookmark("",stops),{id:"air"});
});
