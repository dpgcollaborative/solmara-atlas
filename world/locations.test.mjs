import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {source,pack} from "./export.mjs";
import {locations} from "./locations.mjs";

const region=process.env.MARINDI_REGION;
const raw=source(readFileSync(region||new URL("../data/reference/explorer/district.js",import.meta.url),"utf8"));
const plan=worldPlan(raw);
const cuts=new Map(plan.doors.map(d=>[d.doorId,"clear"]));
const address=plan.search("4 Orchard Lane")[0];

test("map the door, even when its structure centre is in a neighbouring tile",()=>{
  const {manifest,files}=pack(raw),byId=new Map(),index=locations(plan,[],cuts);
  for(const tile of manifest.tiles)for(const b of JSON.parse(files.get(tile.path)).buildings){
    for(const d of b.doors)byId.set(d.doorId,{d,b,tile});
  }
  for(const [id,p] of Object.entries(index.doors)){
    const {d,b,tile}=byId.get(id);
    assert.deepEqual(p.entrance,d.entrance);
    assert.equal(p.structureId,b.structureId);
    assert.equal(p.tile,tile.id);
  }
  const inRange=({d})=>d.entrance.every(v=>Math.abs(v)<=plan.half);
  const local=[...byId.values()].filter(inRange);
  assert.equal(Object.keys(index.doors).length,local.length);
  assert.equal(local.length,region?8449:1050);
  if(region)assert.equal(local.filter(({tile})=>!tile.core).length,18);
});

test("show both market doors, the real access stop and separate illustrated planting",()=>{
  const point={x:22,z:88,radius:.45};
  const info=locations(plan,[point],cuts);
  const market=info.doors[plan.search("MK-001")[0].doorId];
  const atm=info.doors[plan.search("AT-002")[0].doorId];
  assert.equal(market.structureId,atm.structureId);
  assert.notDeepEqual(market.entrance,atm.entrance);
  assert.deepEqual(market.entrance,raw.journeys.walk.points.at(-1));
  assert.equal(info.doors[address.doorId].title,"4 Orchard Lane");
  assert.notDeepEqual(address.entrance,raw.journeys.walk.points[0]);
  assert.deepEqual(info.illustrativeTrees,[[22,88,.45]]);
  assert.ok(!JSON.stringify(info).includes("HH-"));
  assert.throws(()=>locations(plan,[],new Map()),/approach/);
  assert.throws(()=>locations({...plan,tiles:[]},[],cuts),/tile/);
});
