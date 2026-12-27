import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source} from "./export.mjs";
import {adapt} from "./region-pack.mjs";
import "./mobility.js";
import "./landscape.js";
import "./verges.js";
import "./stream.js";
import "./neighbours.js";

const region=process.env.MARINDI_REGION;
const read=path=>readFileSync(new URL(path,import.meta.url),"utf8");
const ref="../data/reference/explorer/";
for(const path of ["../miniature/vendor/three/three.min.js",ref+"marindi/kit.js",ref+"marindi/people.js",
    ref+"navigation.js",ref+"surface.js"]){
  const code=read(path);
  runInThisContext(region&&path.endsWith("surface.js")?adapt("surface.js",code):code,{filename:path});
}
const T=THREE,kit=MarindiKit(T);
const plan=worldPlan(source(region?readFileSync(region,"utf8"):read(ref+"district.js")));
const surface=explorerSurface(T,plan.data),nav=worldMobility(plan.data,surface);
const green=worldLandscape(T,kit,plan.data,surface,plan.tiles,[]);
nav.obstacles.push(...green.trunks);
const verge=worldVerges(T,kit,plan,surface,nav);
nav.obstacles.push(...verge.obstacles);
const pavement=surface.group.getObjectByName("Paving");
if(region)worldSurfaceBatches(T,surface.group);
const size=nav.obstacles.length;
const scene=new T.Scene(),travel={stops:{}};
const {stats,group,routes,update}=worldNeighbours({T,kit,plan,surface,nav,travel,scene,verge});
const stop=travel.stops.neighbours;
const visible=()=>group.children.filter(c=>c.visible);

test("neighbours use public pavement away from existing walking loops and doorsteps",t=>{
  t.diagnostic(JSON.stringify(stats));
  assert.equal(nav.obstacles.length,size);
  assert.ok(scene.children.includes(group));
  assert.ok(stats.walks>(region?50:5)&&stats.pairs>(region?10:1));
  assert.ok(stats.walks>stats.pairs*2&&stats.walks+stats.pairs===routes.length);
  assert.ok(new Set(routes.map(r=>r.name)).size>=(region?9:4));
  const sectors=new Set(routes.map(r=>Math.floor((r.x+1500)/1000)+"/"+Math.floor((r.z+1500)/1000)));
  if(region)assert.ok(sectors.size>=7);
  for(const r of routes){
    assert.ok(r.name!=="Hospital Road"||r.x<270||r.x>710);
    assert.ok(r.name!=="Island Road"||r.x<570);
    assert.ok(Math.hypot(r.x+450,r.z+164)>120&&Math.hypot(r.x,r.z)>100);
    assert.ok(nav.free(r.x,r.z,"walk"));
  }
});

test("chatting pairs face one another and the street bookmark keeps gestures in view",()=>{
  assert.ok(stop.title&&stop.mode==="walk"&&nav.free(stop.x,stop.z,"walk"));
  const circuits=["Hospital Road","Island Road","River Road","Market Street","Marindi Primary approach"];
  for(const road of nav.roads)if(circuits.includes(road.name))
    assert.ok(road.path.nearest(stop.x,stop.z).distance>road.width/2+1,"active traffic near camera");
  update(stop,0,false);
  const pair=visible().filter(m=>m.name==="Conversation"&&m.position.distanceTo(new T.Vector3(
    stop.x,surface.ground(stop.x,stop.z),stop.z))<12);
  assert.equal(pair.length,2);
  const [a,b]=pair;
  assert.ok(a.position.distanceTo(b.position)>1.2);
  for(const m of pair){
    const to=m===a?b:a;
    assert.ok(Math.cos(m.rotation.y-Math.atan2(to.position.x-m.position.x,to.position.z-m.position.z))>.9);
    assert.ok(Math.cos(stop.yaw-Math.atan2(m.position.x-stop.x,stop.z-m.position.z))>.88);
  }
  const hand=a.getObjectByName("gesturing hand"),pos=hand.getWorldPosition(new T.Vector3());
  let span=0;
  for(let t=.25;t<=4;t+=.25){
    update(stop,t,true);
    span=Math.max(span,pos.distanceTo(hand.getWorldPosition(new T.Vector3())));
  }
  assert.ok(span>.05);
  update(stop,0,false);
  assert.ok(pos.distanceTo(hand.getWorldPosition(new T.Vector3()))<1e-6);
  update({...stop,height:150,mode:"fly"},0,false);
  assert.equal(visible().length,0);
});

test("every loop keeps its stride inside the kerb on both legs and both turns",()=>{
  const roads=nav.roads.filter(r=>r.kind==="street"||r.kind==="alignment");
  for(const r of routes){
    const view={x:r.x,z:r.z,height:6,mode:"fly"};
    const street=roads.filter(o=>o.name===r.name);
    const points=[];
    for(let t=0;t<(r.chat?1:90);t+=.25){
      update(view,t,false);
      for(const {model} of r.actors){
        assert.ok(model.visible,"interrupted by an obstacle on "+r.name);
        const {x,z}=model.position;
        const distance=Math.min(...street.map(o=>o.path.nearest(x,z).distance-o.width/2));
        assert.ok(distance>.46&&distance<1.17,"off pavement on "+r.name);
        points.push((x-r.px)*r.dx+(z-r.pz)*r.dz);
      }
    }
    if(!r.chat){
      assert.ok(Math.min(...points)>.70&&Math.min(...points)<.85);
      assert.ok(Math.max(...points)<r.length-.70&&Math.max(...points)>r.length-.85);
    }
  }
});

test("a full stroll turns smoothly on real paving, clears the player and reuses a bounded pool",t=>{
  const ray=new T.Raycaster(new T.Vector3(),new T.Vector3(0,-1,0),0,1.08);
  const pool=group.children.slice(),seen=new Set();
  assert.ok(pool.length<=20);
  let samples=0,draws=0;
  const stride=Math.ceil(routes.length/22);
  for(let i=0;i<routes.length;i+=stride){
    const r=routes[i],view={x:r.x,z:r.z,height:6,mode:"fly"},last=new Map();
    for(let j=0;j<=800;j++){
      update(view,j*.125,j>400);
      const here=visible();
      assert.ok(here.length<=6);
      if(j%100===0){
        let meshes=0;
        group.traverseVisible(o=>{if(o.isMesh)meshes++});
        draws=Math.max(draws,meshes);
      }
      for(const m of pool){
        if(!m.visible){last.delete(m);continue}
        const p=m.position;
        if(last.has(m))assert.ok(last.get(m).distanceTo(p)<.19,"jump at "+p.toArray());
        last.set(m,p.clone());
        seen.add(m.name);
        assert.ok(nav.free(p.x,p.z,"walk"));
        if(j%100===0){
          ray.ray.origin.set(p.x,p.y+1,p.z);
          const hit=ray.intersectObject(pavement);
          assert.ok(hit.length&&Math.abs(hit[0].distance-1)<.01,"unsupported "+p.toArray());
          assert.ok(m.getObjectByName("Contact shadow"));
          samples++;
        }
      }
    }
    const model=visible()[0];
    if(model){
      const {x,z}=model.position;
      update({x,z,height:1.62,mode:"walk"},100,true);
      assert.ok(!model.visible);
    }
  }
  assert.deepEqual(group.children,pool);
  assert.deepEqual(seen,new Set(["Conversation","Strolling"]));
  assert.ok(samples>30&&draws<=65);
  t.diagnostic(JSON.stringify({samples,draws}));
});
