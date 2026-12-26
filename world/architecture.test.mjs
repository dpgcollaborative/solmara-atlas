import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import "../data/field/explorer/district.js";
import "../explorer/navigation.js";
import "../explorer/frontage.js";
import "../explorer/surface.js";
import "../marindi/kit.js";
import "./plan.js";
import "./architecture.js";
import {source} from "./export.mjs";

const T=runInThisContext(readFileSync(new URL("../miniature/vendor/three/three.min.js",import.meta.url),"utf8")+"\nTHREE");
const data=explorerDistrict(marindiDistrict);
const kit=MarindiKit(T);
function build(buildings,ground=()=>0){
  return worldArchitecture(T,kit,data,{ground},worldTiles(buildings));
}

function measure(world){
  let triangles=0,draws=0;
  world.group.traverseVisible(o=>{
    if(!o.isMesh)return;
    const g=o.geometry;
    draws++;
    triangles+=(g.index?.count??g.attributes.position.count)/3;
    g.computeBoundingSphere();
    assert.ok(Number.isFinite(g.boundingSphere.radius));
  });
  assert.equal(world.stats.triangles,triangles);
  assert.equal(world.stats.draws,draws);
  return triangles;
}

function checkLayout(data,count){
  const surface=explorerSurface(T,data);
  const w=worldArchitecture(T,kit,data,surface,worldTiles(data.buildings));
  assert.equal(w.stats.buildings,count);
  const entries=w.group.userData.entrances;
  for(const b of data.buildings){
    const entry=entries.get(b.id);
    if(!b.addresses.length||b.siteId==="MK-001"||["4 Orchard Lane","6 Orchard Lane","38 Jade Way"].includes(b.label)){
      assert.equal(entry,undefined);
    }else{
      assert.deepEqual([entry.x,entry.z],b.entrance);
      assert.ok(Math.hypot(entry.doorX-entry.x,entry.doorZ-entry.z)<2.5,b.id);
      const {doorX:x,doorZ:z}=entry;
      const crossings=b.ring.filter(([u,v],i)=>{
        const [a,c]=b.ring[(i+1)%b.ring.length];
        return (v>z)!==(c>z) && x<(a-u)*(z-v)/(c-v)+u;
      });
      assert.equal(crossings.length%2,1,b.id);
      assert.ok(entry.y>surface.ground(entry.x,entry.z),b.id);
    }
  }
  assert.equal(w.stats.nearTiles,0);
  const aerial=measure(w);
  assert.ok(aerial<240000);
  assert.ok(aerial/w.stats.buildings<158);
  assert.equal(w.stats.draws,w.stats.tiles);
  const high=new Set(w.group.children);
  for(const [x,z] of [[0,0],[-444,-167],[439,451]]){
    w.update(x,z,1.65);
    const street=measure(w);
    assert.ok(street>aerial && street<aerial+185000);
    assert.ok(w.stats.nearBuildings>0&&w.stats.nearBuildings<270);
    assert.equal(w.stats.draws,w.stats.tiles+w.stats.nearTiles);
    const current=w.group.children.slice();
    w.update(x,z,1.65);
    assert.deepEqual(w.group.children,current);
  }
  w.update(0,0,320);
  assert.equal(measure(w),aerial);
  assert.deepEqual(new Set(w.group.children),high);
  let disposed=0,shared=0;
  kit.box(new T.Group(),"#ffffff",0,0,0,1,1,1).material.addEventListener("dispose",()=>shared++);
  for(const mesh of high)mesh.geometry.addEventListener("dispose",()=>disposed++);
  w.dispose();
  assert.equal(disposed,high.size);
  assert.equal(shared,0);
  assert.equal(w.group.children.length,0);
}
test("A3 buildings keep their registered access and H2 roofs across tile changes",()=>{
  assert.equal(data.housingVersion,"2026.8-H2");
  checkLayout(data,1328);
});
test("G2 buildings keep the relocated A4 doors inside their H3 footprints",()=>{
  const snapshot=source(readFileSync(new URL("../data/reference/explorer/district.js",import.meta.url),"utf8"));
  const plan=worldPlan(snapshot);
  assert.equal(plan.data.housingVersion,"2026.8-H3");
  assert.equal(plan.doors.length,1050);
  checkLayout(plan.data,1574);
});

function height(w,x,z){
  const ray=new T.Raycaster(new T.Vector3(x,25,z),new T.Vector3(0,-1,0));
  return ray.intersectObject(w.group)[0]?.point.y;
}
test("hip and gable have distinct ridge ends, while concave wings leave the yard open",()=>{
  for(const form of ["hip","gable","flat"]){
    const plan={...data.buildings[0],id:"house",form,floors:1,detail:"plain",height_m:form==="flat"?3.6:4.8,
      roof:form==="flat"?"concrete":"metal",entrance:[104,110],
      ring:[[100,100],[100,110],[120,110],[120,100]]};
    const w=build([plan]);
    const middle=height(w,110,105);
    assert.ok(Math.abs(middle-plan.height_m)<.55,form);
    const end=height(w,101,105);
    if(form==="hip")assert.ok(end<middle-.75);
    else assert.ok(Math.abs(end-middle)<.1);
    w.update(110,110,1.6);
    assert.ok(Math.abs(height(w,110,105)-middle)<.1);
    w.dispose();
    const wing=build([{...plan,ring:[[100,100],[100,110],[108,110],[108,106],[120,106],[120,100]]}]);
    assert.ok(height(wing,104,108)>3);
    assert.ok(height(wing,116,104)>3);
    assert.equal(height(wing,116,108),undefined);
    wing.dispose();
  }
});

test("ridge caps stop at the oblique gable ends on the A3 triangular lots",()=>{
  for(const b of data.buildings.filter(b=>b.ring.length===3&&b.form==="gable")){
    const w=build([b]);
    const [a,c,k]=b.ring.map((p,i)=>{
      const q=b.ring[(i+1)%3];
      return [p,q,b.ring[(i+2)%3],Math.hypot(p[0]-q[0],p[1]-q[1])];
    }).sort((u,v)=>v[3]-u[3])[0];
    const ux=c[0]-a[0],uz=c[1]-a[1];
    const t=((k[0]-a[0])*ux+(k[1]-a[1])*uz)/(ux*ux+uz*uz);
    const mid=[a[0]+(k[0]-a[0]-ux*t)/2,a[1]+(k[1]-a[1]-uz*t)/2];
    assert.equal(height(w,mid[0]+ux*t/4,mid[1]+uz*t/4),undefined,b.id);
    assert.ok(height(w,mid[0]+ux*(t+.5)/2,mid[1]+uz*(t+.5)/2)>b.height_m-.05);
    w.dispose();
  }
});

test("dusk changes lit panes through a shared shader uniform",()=>{
  const w=build(data.buildings.slice(0,20));
  const shader={...T.ShaderLib.standard,uniforms:{}};
  w.group.children[0].material.onBeforeCompile(shader);
  assert.match(shader.fragmentShader,/totalEmissiveRadiance\+=.*uDusk/);
  w.setDusk(.7);
  assert.equal(shader.uniforms.uDusk.value,.7);
  w.setDusk(0);
  assert.equal(shader.uniforms.uDusk.value,0);
  const ids=w.group.children.flatMap(m=>[...m.geometry.attributes.finishId.array]);
  for(const kind of [0,1,2,4,5,6])assert.ok(ids.includes(kind));
  w.dispose();
});

test("fittings on an L-shaped flat roof sit over the continuous slab",()=>{
  for(const detail of ["solar","tank"]){
    const wing={...data.buildings[0],id:"wing",detail,form:"flat",roof:"concrete",
      entrance:[104,110],ring:[[100,100],[100,110],[108,110],[108,105],[120,105],[120,100]]};
    const w=build([wing]);
    assert.equal(height(w,110,105.5),undefined,detail);
    assert.ok(height(w,110,102.5)>wing.height_m-.4,detail);
    w.dispose();
  }
});
