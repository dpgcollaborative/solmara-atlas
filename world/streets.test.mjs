import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source} from "./export.mjs";
import {adapt} from "./region-pack.mjs";
import "../marindi/kit.js";
import "../data/reference/explorer/navigation.js";
import "./mobility.js";
import "./landscape.js";
import "./verges.js";
import "./streets.js";

const read=path=>readFileSync(new URL(path,import.meta.url),"utf8");
const T=runInThisContext(read("../miniature/vendor/three/three.min.js")+"\nTHREE");
const kit=MarindiKit(T);
const shade={"land-street-shade":{variants:[
  {min:[-2.17,0,-2.81],max:[2.29,4.97,.33]},
  {min:[-2.87,0,-3.66],max:[2.99,6.45,.39]}
]}};
const lighting={"land-lamp":{variants:[{},{}]},"land-power-pole":{variants:[{}]}};
function fixture(models={}){
  const plan={half:500,doors:[],mounts:[],data:{buildings:[]}};
  const surface={ground:x=>.02*x,water:()=>false,onPath:()=>false,sampleBank:()=>200};
  const planting={clear:()=>true,shadeGround(){},ground:surface.ground};
  const path=explorerPath([[-350,210],[350,210]]);
  const roads=[{name:"Avenue",width:6,kind:"street",path}];
  const nav={roads,obstacles:[],free:()=>true};
  const verge=worldVerges(T,kit,plan,surface,nav,worldStreetLighting(models,planting.ground));
  nav.obstacles.push(...verge.obstacles);
  const list=[],travel={stops:{}};
  const place=(id,x,y,z,yaw,sx,sy,sz,opts)=>list.push({id,x,y,z,yaw,sx,sy,sz,opts});
  return {T,kit,plan,surface,nav,travel,green:{planting},verge,place,list,models};
}

test("no kit keeps the original poles, lights and navigation",()=>{
  const ctx=fixture(),original=ctx.verge.group.children.slice(),roots=ctx.nav.obstacles.slice();
  worldStreets({...ctx,models:{}});
  assert.deepEqual(ctx.list,[]);
  assert.deepEqual(ctx.travel.stops,{});
  assert.deepEqual(ctx.nav.obstacles,roots);
  assert.deepEqual(ctx.verge.group.children,original);
});

test("the fitted lights and overhead wires meet their sockets with no second pole",()=>{
  const ctx=fixture(lighting),{group,posts,spans}=ctx.verge;
  const {stats}=worldStreets(ctx);
  assert.ok(posts.length && spans.length);
  assert.equal(stats.lamps,posts.length);
  assert.equal(stats.poles,posts.filter(p=>p.live).length);
  assert.equal(group.getObjectByName("Utility poles"),undefined);
  const wire=group.getObjectByName("Overhead lines").geometry.attributes.position;
  const halos=group.getObjectByName("Evening lights");
  const lamps=ctx.list.filter(p=>p.id==="land-lamp");
  const poles=ctx.list.filter(p=>p.id==="land-power-pole");
  ctx.verge.update(0,200,2,3,1);
  assert.ok(halos.visible && group.getObjectByName("Lamp lenses").visible);
  function local(o,x,y,z){
    return new T.Vector3(x*o.sx,y*o.sy,z*o.sz).applyAxisAngle(new T.Vector3(0,1,0),o.yaw)
      .add(new T.Vector3(o.x,o.y,o.z));
  }
  for(const [i,p] of posts.entries()){
    assert.equal(lamps[i].opts.variant,1);
    const lamp=local(lamps[i],0,.655,2.2);
    const halo=new T.Vector3().fromBufferAttribute(halos.geometry.attributes.position,i);
    assert.ok(lamp.distanceTo(halo)<.002);
    if(!p.live)continue;
    const pole=poles.find(o=>o.x===p.x && o.z===p.z);
    assert.ok(Math.abs(local(pole,0,1.35,0).y-p.y)<.001);
    for(const side of [-1,1]){
      const eye=local(pole,.8*side,8.95,.165);
      let nearest=Infinity;
      for(let j=0;j<wire.count;j++)nearest=Math.min(nearest,new T.Vector3().fromBufferAttribute(wire,j).distanceTo(eye));
      assert.ok(nearest<.009,"conductor at eye "+nearest);
    }
  }
});

test("the lamp-only kit retains full supports at flight altitude and keeps dusk details local",()=>{
  const ctx=fixture({"land-lamp":lighting["land-lamp"]});
  const {group}=ctx.verge,{stats}=worldStreets(ctx);
  assert.equal(stats.poles,0);
  assert.ok(stats.lamps>0);
  ctx.verge.update(0,200,230,0,1);
  assert.ok(group.visible && group.getObjectByName("Utility poles in the distance").count>0);
  assert.ok(!group.getObjectByName("Evening lights").visible);
  ctx.verge.update(0,200,530,0,1);
  assert.equal(group.visible,false);
});

test("street shade follows the grade and avoids wires, driveways, banks and other roots",()=>{
  const ctx=fixture();
  ctx.green.planting.clear=(x,z)=>x<110 && z<210;
  ctx.surface.sampleBank=x=>x< -220?15:100;
  ctx.nav.obstacles.push({x:0,z:203,radius:1.55});
  const count=ctx.nav.obstacles.length;
  const {stats}=worldStreets({...ctx,models:shade});
  assert.ok(stats.trees>=5);
  assert.equal(stats.trees,ctx.list.length);
  assert.equal(ctx.nav.obstacles.length,count+stats.trees);
  for(const {x,y,z,sy,opts} of ctx.list){
    assert.ok(x<110 && x>=-220 && z<205);
    assert.ok(Math.abs(y-ctx.surface.ground(x,z))<.15);
    assert.ok(sy>.65 && sy<1.3 && opts.sway>0);
    assert.ok(Math.hypot(x,z-203)>4);
    for(const {a,b} of ctx.verge.spans){
      const line=explorerPath([[a.x,a.z],[b.x,b.z]]);
      assert.ok(line.nearest(x,z).distance>3);
    }
  }
});

if(process.env.MARINDI_REGION)test("G2 streets keep routes, gates, kerbs and bridge approaches clear",t=>{
  const plan=worldPlan(source(readFileSync(process.env.MARINDI_REGION,"utf8"))),{data}=plan;
  assert.equal(data.version,"2026.8-G2");
  assert.equal(plan.doors.length,8449);
  runInThisContext(adapt("surface.js",read("../data/reference/explorer/surface.js")));
  const surface=explorerSurface(T,data),nav=worldMobility(data,surface);
  const green=worldLandscape(T,kit,data,surface,plan.tiles,plan.mounts);
  nav.obstacles.push(...green.trunks);
  const models={...shade,...lighting};
  const verge=worldVerges(T,kit,plan,surface,nav,worldStreetLighting(models,green.planting.ground));
  nav.obstacles.push(...verge.obstacles);
  const travel={stops:{}},start=nav.obstacles.length;
  const list=[];
  const {stats}=worldStreets({T,kit,plan,surface,nav,green,verge,travel,models,
    place:(id,x,y,z,yaw,sx,sy,sz,opts)=>list.push({id,x,y,z,yaw,sx,sy,sz,opts})});
  assert.ok(stats.lamps>400 && stats.poles>250);
  const leaves=list.filter(o=>o.id==="land-street-shade");
  assert.equal(new Set(leaves.map(o=>o.opts.variant)).size,2);
  // Check eaves independently of the placement routine. Reserve the broad
  // half of each crown inland, including sway, at its fitted scale.
  const roofs=data.buildings.map(b=>{
    const xs=b.ring.map(p=>p[0]),zs=b.ring.map(p=>p[1]);
    return [Math.min(...xs),Math.min(...zs),Math.max(...xs),Math.max(...zs)];
  });
  for(const {x,y,z,yaw,sx,opts} of leaves){
    assert.ok(Math.abs(green.planting.ground(x,z)-y)<.05);
    const a=x-1.6*sx*Math.sin(yaw),b=z-1.6*sx*Math.cos(yaw);
    const r=(opts.variant?3.15:2.55)*sx+.7;
    assert.ok(!roofs.some(([l,u,h,v])=>Math.max(l-a,a-h,u-b,b-v)<r),"crown near a roof at "+[x,z]);
  }
  const trees=nav.obstacles.slice(start),streets=new Set(),zones=new Set();
  assert.equal(trees.length,stats.trees);
  const walks=plan.doors.filter(d=>d.path?.length>1).map(d=>explorerPath(d.path));
  for(const {x,z,radius} of trees){
    assert.ok(!nav.free(x,z,"walk"));
    assert.ok(surface.sampleBank(x,z)>30 && !surface.onPath(x,z,radius));
    assert.ok(green.planting.clear(x,z,radius));
    zones.add(Math.sign(x)+":"+Math.sign(z));
    for(const road of nav.roads){
      const edge=road.path.nearest(x,z).distance-road.width/2;
      assert.ok(edge>=radius+(road.width>3?1.66:0),road.id);
      if(edge<5 && road.width>3)streets.add(road.name);
    }
    for(const walk of walks)assert.ok(walk.nearest(x,z).distance>1.3);
  }
  t.diagnostic(JSON.stringify({...stats,streets:[...streets],zones:zones.size,stop:travel.stops.boulevard}));
  assert.ok(trees.length>=100 && streets.size>=8 && zones.size===4);
  const stop=travel.stops.boulevard;
  assert.ok(stop.title && nav.free(stop.x,stop.z,stop.mode));
  const ray=new T.Raycaster(new T.Vector3(stop.x,300,stop.z),new T.Vector3(0,-1,0));
  const footing=ray.intersectObject(surface.group.getObjectByName("Paving"))[0];
  assert.ok(footing && Math.abs(footing.point.y-surface.ground(stop.x,stop.z)-.175)<.02);
  for(const [name,path] of Object.entries(nav.paths)){
    for(let i=0;i<path.length;i+=.3){
      const p=path.at(i);
      assert.ok(nav.free(p.x,p.z,"walk"),name+" at "+i);
    }
  }
});
