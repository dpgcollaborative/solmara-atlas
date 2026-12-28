import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source} from "./export.mjs";
import {adapt} from "./region-pack.mjs";
import "./market-fit.js";

const region=process.env.MARINDI_REGION;
const view="../data/reference/explorer/";
const read=path=>readFileSync(new URL(path,import.meta.url),"utf8");
for(const path of ["../miniature/vendor/three/three.min",...["kit","people","vehicles","flight","palm","truck","houses",
  "square","hall","stall","flock"].map(s=>view+"marindi/"+s),view+"navigation",view+"surface",view+"life",
  "../orchard/route","../orchard/walk","mobility","driving","flying","travel","discovery"]){
  const text=read(path+".js");
  runInThisContext(region&&path===view+"surface"?adapt("surface.js",text):text,{filename:path});
}
const T=THREE;
const plan=worldPlan(source(region?readFileSync(region,"utf8"):read(view+"district.js")));
const surface=explorerSurface(T,plan.data);
function fixture(models){
  const nav=worldMobility(plan.data,surface),travel=worldTravel(plan,nav,surface);
  const life=explorerLife(T,MarindiKit(T),plan.data,surface,{doors:plan.doors,bridge:plan.data.bridges[0],can:nav.free});
  const old=life.group.getObjectByName("AT-002");
  const scene=new T.Scene();
  scene.add(life.group);
  const update=worldMarketFit(T,scene,life,plan,surface,nav,models);
  return {scene,nav,life,old,travel,update,here:travel.stops.square};
}
const V=(...xyz)=>new T.Vector3(...xyz);
const at=(model,x,y,z)=>model.localToWorld(V(x,y,z));

// Conservative, ground-centred envelopes. No external assets are needed.
function model(width,height,length){
  const group=new T.Group();
  const mesh=new T.Mesh(new T.BoxGeometry(width,height,length));
  mesh.position.y=height/2;
  group.add(mesh);
  return group;
}
const terminal=()=>model(1.36,2.37,1.16);
test("without optional models the original ATM and square remain unchanged",()=>{
  const {scene,nav,life,old,update,here}=fixture();
  life.update(0,here);update(here,0);
  assert.ok(old.visible);
  assert.deepEqual(scene.children,[life.group]);
  assert.equal(nav.obstacles.length,0);
});
test("the replacement faces the east gate, leaves space at the post and survives activity updates",()=>{
  const atm=terminal();
  const {scene,nav,life,old,travel,update,here}=fixture({atm});
  for(const [t,p] of [here,travel.stops.air,here].entries()){
    life.update(t,p);update(p,t);
    assert.ok(!old.visible);
    assert.equal(atm.visible,p===here);
  }
  assert.ok(scene.getObjectById(atm.id));
  const wall=at(atm,0,0,0),screen=at(atm,-.097,1.351,-.207);
  const door=plan.doors.find(d=>d.siteId==="AT-002");
  assert.ok(wall.x<door.x&&wall.x>door.x-.3);
  assert.ok(Math.abs(wall.z-door.z)<.25);
  assert.ok(at(atm,0,0,1).x>wall.x+.999&&screen.x<wall.x);
  const eye=travel.door(door);
  assert.ok(nav.free(eye.x,eye.z,"walk"));
  assert.equal(nav.obstacles.length,0);
});
test("parked wheels sit on the paving, with no intersections or blocked entrances",()=>{
  const atm=terminal(),cycle=model(.694,1.073,1.86),cart=model(.48,1.009,.8);
  const {scene,nav,life,old,travel,update,here}=fixture({atm,cycle,cart});
  life.update(0,here);update(here,0);
  assert.ok(!old.visible);
  scene.updateMatrixWorld(true);
  for(const item of [cycle,cart,atm]){
    assert.ok(scene.getObjectById(item.id));
    const box=new T.Box3().setFromObject(item);
    const triangle=new T.Triangle();
    // Check actual triangles in the batched hall and square. Ignore the
    // floor itself, which touches the bottom of the fitted envelopes.
    box.min.y+=.001;
    for(const part of life.group.children.slice(0,2))part.traverse(mesh=>{
      if(!mesh.isMesh)return;
      const {index,attributes:{position}}=mesh.geometry;
      const vertex=(v,i)=>v.fromBufferAttribute(position,index?index.getX(i):i).applyMatrix4(mesh.matrixWorld);
      for(let i=0;i<(index||position).count;i+=3){
        vertex(triangle.a,i);vertex(triangle.b,i+1);vertex(triangle.c,i+2);
        if(box.intersectsTriangle(triangle))assert.fail("market overlap at "+triangle.a.toArray());
      }
    });
    const contacts=item===cycle?[[0,-.55],[0,.55]]:item===cart?[[.155,-.19],[-.155,.29]]:[[0,-.28]];
    for(const [x,z] of contacts){
      const p=at(item,x,0,z);
      const ray=new T.Raycaster(V(p.x,1,p.z),V(0,-1,0),0,1.1);
      const hit=ray.intersectObjects(life.group.children.slice(0,2))[0];
      assert.ok(Math.abs(hit.point.y-p.y)<.001);
      assert.ok(!nav.free(p.x,p.z,"walk"));
    }
  }
  for(const id of ["MK-001","AT-002"]){
    const path=explorerPath(plan.doors.find(d=>d.siteId===id).path);
    for(let d=0;d<path.length;d+=.05){
      const p=path.at(d);
      assert.ok(nav.free(p.x,p.z,"walk"),id+" at "+d);
    }
  }
  for(const x of [-2.65,0,2.65])for(let z=18.4;z<26;z+=.1)assert.ok(nav.free(x,z,"walk"));
  for(const [x,z] of [[-6.28,22.3],[4.57,21.3]])assert.ok(nav.free(x,z,"walk"));
  const trail=worldDiscovery(plan,nav,travel);
  for(let i=0;i<6;i++){
    const p=trail.nearby();
    for(let j=0;j<800;j++){
      travel.step(p,{forward:1},.05);
      if(trail.update(p,.05,true).event)break;
    }
    assert.equal(trail.status(p).earned,i+1);
  }
  update(travel.stops.air,20);
  assert.ok(!cycle.visible&&!cart.visible);
});
