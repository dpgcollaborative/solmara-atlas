import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {prepare} from "./export.mjs";

// Exercise reference packaging without touching the live export or the field bake.
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
function fakeDistrict(overrides={}){
  const data={
    version:"2026.8-G2",addressVersion:"2026.8-A4",housingVersion:"2026.8-H3",center:[0,0],
    buildings:[{structureId:"hall",ring:[[0,0],[1,1],[1,0]],
      addresses:["MK-001","AT-002"].map(siteId=>({doorId:siteId,siteId,entrance:[1,0]}))}],
    additionalBuildings:[],lanes:[],terrain:{},river:[],bridges:[],
    roads:Array.from({length:9},(_,i)=>({id:"s"+i,name:"Market Square",kind:"street",
      width:6,points:[[i,0],[i+1,0]]})),...overrides
  };
  return Buffer.from("globalThis.marindiDistrict = "+JSON.stringify(data)+";\n");
}
function fixture(district,sums){
  return path=>{
    if(path.endsWith("/data/reference/explorer/district.js"))return district;
    assert.ok(path.endsWith("/data/reference/SHA256SUMS"));
    if(sums===undefined)throw Object.assign(new Error("pending"),{code:"ENOENT"});
    if(sums instanceof Error)throw sums;
    return Buffer.from(sums);
  };
}
const bytes=fakeDistrict(),digest=sha(bytes),line=digest+"  explorer/district.js\n";
const check=["--reference","--check"];

test("an unsealed reference check reports its actual bytes explicitly",()=>{
  const {manifest,out,summary}=prepare(check,fixture(bytes));
  assert.equal(out,undefined);
  assert.equal(manifest.reference.district,digest);
  assert.equal(manifest.reference.sha,null);
  assert.match(summary,/pending/i);
  assert.ok(summary.includes(digest));
  assert.ok(!manifest.field);
});
test("a sealed reference export carries the matching edition and checksum manifest",()=>{
  const sums="a".repeat(64)+"  explorer/other.js\n"+line;
  const {manifest,out,files,summary}=prepare(["--reference","new-model"],fixture(bytes,sums));
  assert.equal(out,"new-model");
  assert.deepEqual([manifest.version,manifest.addresses,manifest.housing],["2026.8-G2","2026.8-A4","2026.8-H3"]);
  assert.deepEqual(manifest.reference,{edition:manifest.version,addresses:manifest.addresses,
    housing:manifest.housing,sha:sha(sums),district:digest});
  assert.ok(!manifest.field && !summary.includes("pending"));
  assert.equal(JSON.parse(files.get("network.json")).roads.length,9);
});
test("reject a missing, duplicated or mismatched digest and unreadable seals",()=>{
  for(const sums of ["",line+line,line.replace("district","other"),"0".repeat(64)+"  explorer/district.js"]){
    assert.throws(()=>prepare(check,fixture(bytes,sums)),/SHA256SUMS/);
  }
  assert.throws(()=>prepare(check,fixture(Buffer.concat([bytes,Buffer.from(" ")]),line)),/SHA256SUMS/);
  assert.throws(()=>prepare(check,fixture(bytes,new Error("read denied"))),/read denied/);
});
test("the reference flag requires its own edition and an explicit destination or check",()=>{
  for(const bad of [{version:"2026.8"},{addressVersion:"2026.8-A3"},{housingVersion:"2026.8-H2"}]){
    assert.throws(()=>prepare(check,fixture(fakeDistrict(bad))),/edition/i);
  }
  for(const args of [["--reference"],["--reference","--bogus"],["--check","out"]]){
    assert.throws(()=>prepare(args,fixture(bytes)),/usage/i);
  }
});
test("the neutral network includes the reference journey geometry without household identifiers",()=>{
  const {files}=prepare(["--reference","--check"]);
  const network=JSON.parse(files.get("network.json"));
  assert.deepEqual(Object.keys(network.journeys).sort(),["closed","open","walk","wetClosed","wetOpen","wetWalk"]);
  assert.ok(network.journeys.wetWalk.minutes>network.journeys.walk.minutes);
  for(const trip of Object.values(network.journeys))assert.deepEqual(trip.points.at(-1),[-.1,18]);
  assert.ok(!JSON.stringify(network.journeys).includes("HH-"));
});
test("the pointer, reference manifest and data used for the playable district must agree",async()=>{
  const {checkCurrent}=await import("./export.mjs");
  const {manifest}=prepare(check);
  const pointer={current:manifest.version,root:"reference",manifest_sha256:manifest.reference.sha};
  assert.equal(checkCurrent().district,manifest.reference.district);
  for(const change of [{root:"field"},{current:"later"},{manifest_sha256:"stale"}]){
    assert.throws(()=>checkCurrent({...pointer,...change}),/pointer/);
  }
});
