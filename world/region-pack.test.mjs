import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source,checkCurrent} from "./export.mjs";
import {compact,expand,adapt,verifyRegion} from "./region-pack.mjs";
import "../data/reference/explorer/marindi/kit.js";
const T=runInThisContext(readFileSync(new URL("../miniature/vendor/three/three.min.js",import.meta.url),"utf8")+"\nTHREE");
const read=name=>readFileSync(new URL("../data/reference/explorer/"+name,import.meta.url),"utf8");
const ref=checkCurrent(),raw=source(read("district.js"));
const region={half:1500,halo:125,manifest_sha256:ref.sha,district_sha256:ref.district,
  addresses:ref.addresses,housing:ref.housing,edition:ref.edition};
test("shared walks and primary address columns return to the exact input after offline packing",()=>{
  const text=JSON.stringify(compact(raw));
  assert.ok(text.length<JSON.stringify(raw).length*.8);
  assert.deepEqual(expand(JSON.parse(text)),raw);
  assert.notEqual(raw.buildings[0].addresses[0]?.path?.length,0);
});
test("reject a mixed crop or a stale seal before packaging",()=>{
  const good={...raw,region};
  for(const key of ["addresses","manifest_sha256","district_sha256","edition","housing","half","halo"]){
    assert.throws(()=>verifyRegion({...good,region:{...region,[key]:"stale"}},ref),/region/i);
  }
  assert.throws(()=>verifyRegion(good,ref),/coverage/);
});
test("the sealed renderer is reused with wider terrain, without inventing ridges in the playable area",()=>{
  const text=read("surface.js");
  assert.throws(()=>adapt("surface.js",text.replace("x=-640","x=-480")),/surface/);
  const surface=runInThisContext(adapt("surface.js",text)+"\nexplorerSurface");
  const terrain={x:-1650,z:-1650,step:25,rows:133,cols:133,
    heights:Array.from({length:133*133},(_,i)=>(i%133-66)*.125+7)};
  // An isolated lower sample on the eastern reach must not reverse flow.
  terrain.heights[76*133+70]-=.45;
  const data={region,terrain,bridges:raw.bridges,river:[[1625,539],[400,242.62],[-1625,242.62]],roads:[]};
  const s=surface(T,data);
  for(const x of [-1500,-1200,750,1234,1490]){
    assert.ok(Math.abs(s.ground(x,-1435)-(7+x*.005))<1e-6);
  }
  const bank=s.group.getObjectByName("Marindi River").geometry.attributes.position;
  let previous=-Infinity;
  for(let i=0;i<bank.count;i++){
    const x=bank.getX(i),y=bank.getY(i);
    if(Math.abs(x)>1500)continue;
    assert.ok(y>=previous-.0001);
    previous=y;
    if(x<65||x>138)assert.ok(Math.abs(y-(7+x*.005-3.2))<1e-4);
  }
  assert.ok(adapt("atmosphere.js",read("atmosphere.js")).includes("smoothstep(r,1750,3100)"));
  assert.equal(adapt("dummy.js","unrelated"),"unrelated");
});
