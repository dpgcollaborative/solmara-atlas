// Live GIS preflight. Pass the new bake explicitly. Does not launch a browser.
import assert from "node:assert/strict";
import {readFileSync,writeFileSync} from "node:fs";
import {locations} from "./locations.mjs";
import {runInThisContext} from "node:vm";
import {adapt,verifyRegion,expand,compact} from "./region-pack.mjs";
import {source,checkCurrent} from "./export.mjs";
if(![3,4].includes(process.argv.length))throw Error("Usage: node world/check-region.mjs REGION.js [NEW_LOCATIONS.json]");
const data=verifyRegion(source(readFileSync(process.argv[2],"utf8")),checkCurrent());
const encoded=JSON.stringify(compact(data));
assert.deepEqual(expand(JSON.parse(encoded)),data);
console.log("Packed data match input,",Buffer.byteLength(encoded),"bytes");
const read=path=>readFileSync(new URL(path,import.meta.url),"utf8");
const classic=source(read("../data/reference/explorer/district.js"));
for(const k of ["roads","lanes","buildings","additionalBuildings"]){
  const original=new Map(data[k].map(item=>[item.id,item]));
  for(const item of classic[k])assert.deepEqual(original.get(item.id),item,item.id);
}
for(const [,name] of read("index.html").matchAll(/<script defer src="([^"]+)"><\/script>/g)){
  if(["app.js","plan.js"].includes(name)||name.endsWith("/district.js"))continue;
  runInThisContext(adapt(name.split("/").at(-1),read(name)),{filename:name});
}
const plan=worldPlan(data),T=THREE,kit=MarindiKit(T);
assert.equal(plan.doors.length,8449);
assert.equal(plan.data.buildings.length,9487);
assert.equal(plan.tiles.filter(t=>t.core).length,576);
assert.equal(plan.tiles.length,701);
assert.equal(plan.data.roads.length,1498);
const surface=explorerSurface(T,plan.data);
const heights=surface.group.getObjectByName("Marindi River").geometry.attributes.position;
for(let i=1;i<heights.count;i++)assert.ok(heights.getY(i)>=heights.getY(i-1),"Water reversed at "+i);
const {local}=worldOrchard(T,kit,plan.orchard),nav=worldMobility(plan.data,surface,local);
const hospital=worldHospital(T,kit,plan,surface);
nav.obstacles.push(...hospital.obstacles);
const {trunks}=worldLandscape(T,kit,plan.data,surface,plan.tiles,plan.mounts);
nav.obstacles.push(...trunks);
nav.obstacles.push(...worldVerges(T,kit,plan,surface,nav).obstacles);
nav.obstacles.push(...plan.mounts.map(m=>({...m,radius:1.55})));
const travel=worldTravel(plan,nav,surface);
let checked=0;
for(const d of plan.doors){
  const p=d.siteId==="HF-002"?hospital.stop:travel.door(d);
  assert.ok(nav.free(p.x,p.z,"walk"),"Blocked camera "+d.doorId);
  if(["MK-001","AT-002","HF-002"].includes(d.siteId)||["D-0516-10584","D-0516-10571"].includes(d.doorId))continue;
  assert.ok(nav.sight(p.x,p.z,d.x,d.z),"Blocked line of sight "+d.doorId);
  checked++;
}
console.log(plan.doors.length,"legal camera placements,",checked,"generic sightlines,",nav.obstacles.length,"obstacles");
const cuts={outside:0,water:0,other:0,clear:0},approaches=new Map();
for(const d of plan.doors){
  if(d.path.some(([x,z])=>Math.max(Math.abs(x),Math.abs(z))>plan.half)){
    cuts.outside++;
    approaches.set(d.doorId,"outside");
    continue;
  }
  const walk=explorerPath(d.path.slice(1));
  let tag="clear";
  for(let m=0;m<walk.length+.1;m+=.1){
    const p=walk.at(m);
    if(!nav.free(p.x,p.z,"walk")){tag=surface.water(p.x,p.z)?"water":"other";break}
  }
  cuts[tag]++;
  approaches.set(d.doorId,tag);
}
console.log("Gate to network inside this crop",cuts);
const jade=explorerPath(plan.search("33 Jade Way")[0].path.slice(1));
for(let s=0;s<jade.length;s+=.02){
  const q=jade.at(s);
  assert.ok(nav.free(q.x,q.z,"walk"),"School Lane post at 33 Jade Way");
}
assert.equal(cuts.outside,36);
assert.equal(cuts.water,18);
assert.equal(cuts.other,0);
for(const name of ["drive","walk","ride","crossing","valley","hospital"]){
  const tour=travel.tour(name);
  for(let i=0;i<tour.duration*60;i++){
    const p=tour.at(i/60);
    assert.ok(nav.free(p.x,p.z,p.mode),name+" at "+i/60+"s");
    if(i>0){
      const q=tour.at((i-1)/60);
      assert.ok(Math.hypot(p.x-q.x,p.z-q.z)<.65,name+" camera jump at "+i/60+"s");
    }
  }
  console.log(name,Math.round(tour.path.length*100)/100,"m");
}
const four=plan.search("4 Orchard Lane")[0],clinic=plan.search("HF-002")[0];
for(const mode of ["walk","bike","drive"]){
  const route=worldDirections(nav,four,clinic,mode);
  assert.ok(route?.path?.length>1200,mode);
  if(mode==="walk")assert.equal(route.departure+route.arrival,"gategate");
  console.log(mode,"from Orchard to hospital",route.departure,route.arrival,Math.round(route.path.length),"m");
}
const model=worldArchitecture(T,kit,plan.data,surface,plan.tiles);
const detail=worldThresholds(T,kit,plan,surface,nav,model.group.userData.entrances);
let peak=0,peakLoad=0;
for(const name of ["valley","hospital","flight"]){
  const tour=travel.tour(name);
  for(let t=0;t<=tour.duration;t+=.2){
    const {x,z,height}=tour.at(t);
    model.update(x,z,height);
    peak=Math.max(peak,model.stats.resident);
    peakLoad=Math.max(peakLoad,model.stats.nearTiles);
  }
}
assert.ok(peak<=48&&peakLoad<=10);
assert.ok(model.stats.evicted>=80);
assert.equal(model.stats.loaded-model.stats.evicted,model.stats.resident);
console.log({tiles:plan.tiles.length,occupied:model.stats.tiles,peak,peakLoad,evicted:model.stats.evicted,stairs:detail.stats});
model.dispose();
if(process.argv[3]){
  const index=locations(plan,trunks,approaches);
  writeFileSync(process.argv[3],JSON.stringify(index),{flag:"wx"});
  console.log("Indexed",Object.keys(index.doors).length,"doors and",trunks.length,"illustrative trees");
}
