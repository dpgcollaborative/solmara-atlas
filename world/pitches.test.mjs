import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source} from "./export.mjs";
import {adapt} from "./region-pack.mjs";
import "./market-fit.js";
import "./pitches.js";

const region=process.env.MARINDI_REGION;
const view="../data/reference/explorer/";
const read=path=>readFileSync(new URL(path,import.meta.url),"utf8");
for(const path of ["../miniature/vendor/three/three.min",...["kit","people","vehicles","flight","palm","truck","houses",
  "square","hall","stall","flock"].map(s=>view+"marindi/"+s),view+"navigation",view+"surface",view+"life",
  "../orchard/route","../orchard/walk","mobility","driving","flying","travel","discovery"]){
  const text=read(path+".js");
  runInThisContext(region&&path===view+"surface"?adapt("surface.js",text):text,{filename:path});
}
const T=THREE,kit=MarindiKit(T);
const plan=worldPlan(source(region?readFileSync(region,"utf8"):read(view+"district.js")));
const surface=explorerSurface(T,plan.data);
const models={"life-market-canopy":{variants:[{},{}]},"life-produce-load":{variants:[{},{}]}};
function fixture(){
  const nav=worldMobility(plan.data,surface),travel=worldTravel(plan,nav,surface);
  const life=explorerLife(T,kit,plan.data,surface,{doors:plan.doors,bridge:plan.data.bridges[0],can:nav.free});
  const scene=new T.Scene(),list=[];
  scene.add(life.group);
  worldMarketFit(T,scene,life,plan,surface,nav,{cart:new T.Group(),cycle:new T.Group()});
  const place=(id,x,y,z,yaw,sx,sy,sz,opts)=>list.push({id,x,y,z,yaw,sx,sy,sz,opts});
  return {T,kit,nav,travel,life,scene,plan,surface,list,place};
}

test("the base square remains unchanged without a complete pitch kit",()=>{
  const ctx=fixture(),original=ctx.nav.obstacles.slice();
  const {update}=worldPitches({...ctx,models:{}});
  update(ctx.travel.stops.square,0,false);
  assert.deepEqual(ctx.list,[]);
  assert.equal(ctx.travel.stops.pitches,undefined);
  assert.deepEqual(ctx.nav.obstacles,original);
});

test("the market stays open from every gate and the six trail stamps remain reachable",()=>{
  const ctx=fixture(),{nav,travel}=ctx;
  const {stats}=worldPitches({...ctx,models});
  assert.equal(stats.stands,2);
  assert.ok(nav.free(travel.stops.pitches.x,travel.stops.pitches.z,"walk"));
  for(const id of ["MK-001","AT-002"]){
    const path=explorerPath(plan.doors.find(d=>d.siteId===id).path);
    for(let d=0;d<path.length;d+=.05){
      const p=path.at(d);
      assert.ok(nav.free(p.x,p.z,"walk"),id+" at "+d);
    }
  }
  for(const x of [-2.91,-2.39,0,2.39,2.91])for(let z=18.4;z<46;z+=.1){
    assert.ok(nav.free(x,z,"walk"));
  }
  for(const [name,path] of Object.entries(nav.paths)){
    for(let i=0;i<path.length;i+=.3){
      const p=path.at(i);
      assert.ok(nav.free(p.x,p.z,"walk"),name+" at "+i);
    }
  }
  const trail=worldDiscovery(plan,nav,travel);
  for(let i=0;i<6;i++){
    const p=trail.nearby();
    for(let j=0;j<800;j++){
      travel.step(p,{forward:1},.05);
      if(trail.update(p,.05,true).event)break;
    }
    assert.equal(trail.status(p).earned,i+1);
  }
});

test("canopy feet sit on the cobbles and goods land on the two folding boards",()=>{
  const ctx=fixture(),{life,nav,list,scene}=ctx;
  worldPitches({...ctx,models});
  scene.updateMatrixWorld(true);
  const tents=list.filter(o=>o.id==="life-market-canopy");
  assert.deepEqual(tents.map(o=>o.opts.variant).sort(),[0,1]);
  const square=life.group.children[0],hull=new T.Box3();
  const displays=life.group.getObjectByName("Produce pitches").children.filter(o=>o.name==="Fruit tray");
  assert.equal(displays.length,2);
  const ray=new T.Raycaster(new T.Vector3(),new T.Vector3(0,-1,0));
  for(const {x,y,z} of tents){
    const tray=displays.find(o=>Math.abs(o.position.x-x)<1);
    const fruit=new T.Box3().setFromObject(tray,true);
    assert.ok(Math.abs(fruit.min.y-y-.9)<.001);
    assert.ok(fruit.min.z>z+.3 && fruit.max.z<z+1.02);
    for(const a of [-1.62,1.62])for(const b of [-1.22,1.22]){
      ray.ray.origin.set(x+a,1,z+b);
      assert.ok(Math.abs(ray.intersectObject(square)[0].point.y-y)<.001);
      assert.equal(nav.free(x+a,z+b,"walk"),false);
    }
    const box=new T.Box3().setFromCenterAndSize(new T.Vector3(x,y+1.56,z),new T.Vector3(3.6,3.10,2.8));
    assert.ok(!hull.intersectsBox(box));
    hull.union(box);
    // The existing umbrellas, shop steps, garlands, planters and truck
    // are part of the static square, some in a single baked mesh.
    const tri=new T.Triangle();
    square.traverse(o=>{
      if(!o.isMesh)return;
      const {index,attributes:{position}}=o.geometry;
      const point=(v,i)=>v.fromBufferAttribute(position,index?index.getX(i):i).applyMatrix4(o.matrixWorld);
      for(let i=0;i<(index||position).count;i+=3){
        point(tri.a,i);point(tri.b,i+1);point(tri.c,i+2);
        if(box.intersectsTriangle(tri))assert.fail("pitch intersects square at "+tri.a.toArray());
      }
    });
    const full=list.filter(o=>o.id==="life-produce-load" && !o.opts.variant && Math.abs(o.x-x)<1.8);
    assert.ok(full.length>=2);
    for(const crate of full){
      assert.ok(Math.abs(crate.y-y-.9)<.001 && Math.abs(crate.z-z-.66)<.16);
      assert.ok(Math.abs(Math.abs(crate.x-x)-.7)<.38);
      assert.ok(crate.x+.3<fruit.min.x || crate.x-.3>fruit.max.x);
      assert.equal(nav.free(crate.x,crate.z,"walk"),false);
    }
  }
});

test("sellers and shoppers move, return to the same pose on replay and cull at a distance",()=>{
  const ctx=fixture();
  const {update,stats}=worldPitches({...ctx,models});
  assert.equal(stats.people,4);
  const view=ctx.travel.stops.pitches;
  const crowd=ctx.scene.getObjectByName("Produce pitches");
  function pose(t){
    update(view,t,false);
    crowd.updateMatrixWorld(true);
    const angles=[];
    crowd.traverseVisible(o=>{if(o.isMesh)angles.push(...o.matrixWorld.elements)});
    return angles;
  }
  const start=pose(0);
  assert.ok(start.length>0);
  assert.notDeepEqual(pose(2),start);
  update(ctx.travel.stops.air,20,true);
  assert.ok(!crowd.visible);
  assert.deepEqual(pose(0),start);
});
