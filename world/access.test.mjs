import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source} from "./export.mjs";
for(const path of ["miniature/vendor/three/three.min","marindi/kit","explorer/navigation","explorer/surface",
  "orchard/route","orchard/houses","orchard/life","orchard/gardens","orchard/street","orchard/public",
  "world/mobility","world/scene"]){
  runInThisContext(readFileSync(new URL("../"+path+".js",import.meta.url),"utf8"),{filename:path});
}
const plan=worldPlan(source()),{data,orchard}=plan;
const T=THREE,kit=MarindiKit(T),surface=explorerSurface(T,data);
test("The detailed gate, street furniture and scooter leave both mapped departures clear",()=>{
  const {local}=worldOrchard(T,kit,orchard),nav=worldMobility(data,surface,local);
  for(const [name,path] of [["walk",nav.paths.walk],["bike",nav.paths.ride],["walk",local.route]]){
    assert.ok(path,"Missing path "+name);
    for(let i=0;i<2000;i++){
      const p=path.at(i*.1);
      assert.ok(nav.free(p.x,p.z,name)&&local.clear(p.x,p.z,.27),name+" blocked at "+i/10+" m");
    }
  }
  for(const block of [...local.blocks,...local.trunks]){
    const {x,z}=block;
    if(Math.hypot(x+450,z+164)>=119)continue;
    for(const mode of ["walk","bike"])assert.equal(nav.free(x,z,mode),false,mode+" "+JSON.stringify(block));
  }
});
test("An access point cannot jump the river, and water cannot start a walk",()=>{
  const nav=worldMobility(data,surface);
  const a={x:-350,z:215},b={x:-350,z:200};
  assert.ok(nav.free(a.x,a.z,"walk")&&nav.free(b.x,b.z,"walk"));
  const path=nav.route(a,b,"walk");
  assert.ok(!path||path.at(0).z<243);
  assert.equal(nav.route({x:-350,z:242},b,"walk"),null);
});
test("the active scene serves G2 and can replay its routes with all fitted and street obstacles",async()=>{
  const shell=readFileSync(new URL("index.html",import.meta.url),"utf8");
  assert.doesNotMatch(shell,/data\/field\//);
  assert.match(shell,/data\/reference\/explorer\/district\.js/);
  const district=source(readFileSync(new URL("../data/reference/explorer/district.js",import.meta.url),"utf8"));
  const plan=worldPlan(district),{data,orchard}=plan;
  assert.equal(data.version,"2026.8-G2");
  assert.equal(plan.doors.length,1050);
  assert.equal(plan.search("4 orchard lane")[0].doorId,"D-0516-10584");
  assert.equal(plan.tiles.length,100);
  assert.equal(data.buildings.length,1578);
  assert.equal(data.roads.length,291);
  assert.ok(!data.roads.some(r=>["HH-0000004","HH-0000008"].includes(r.name)));
  await import("./landscape.js");
  const surface=explorerSurface(T,data),{local}=worldOrchard(T,kit,orchard);
  const nav=worldMobility(data,surface,local);
  const trees=worldLandscape(T,kit,data,surface,plan.tiles,plan.mounts);
  nav.obstacles.push(...trees.trunks,...plan.mounts.map(m=>({...m,radius:1.55})));
  await import("./verges.js");
  assert.ok(shell.includes('src="verges.js"'));
  const verge=worldVerges(T,kit,plan,surface,nav);
  nav.obstacles.push(...verge.obstacles);
  for(const [name,path] of Object.entries({...nav.paths,orchard:local.route})){
    assert.ok(path,"Missing path "+name);
    const mode=["walk","orchard"].includes(name)?"walk":name==="ride"?"bike":"drive";
    for(let i=0;i<path.length+.25;i+=.25){
      const p=path.at(i);
      assert.ok(nav.free(p.x,p.z,mode),name+" blocked at "+i+" m "+JSON.stringify(p));
    }
  }
  for(const [x,z] of [[-350,215],[-350,242]]){
    const path=nav.route({x,z},{x:-350,z:200},"walk");
    assert.ok(!path||path.at(0).z<243);
  }
  const door=plan.search("4 orchard lane")[0];
  const route=nav.route(door,{x:0,z:30},"walk");
  assert.ok(route&&route.length<1100);
  await import("../orchard/walk.js");
  await import("../marindi/flight.js");
  await import("./travel.js");
  const travel=worldTravel(plan,nav,surface);
  for(const d of plan.doors){
    const view=travel.door(d);
    assert.ok(nav.free(view.x,view.z,"walk"),"Blocked viewpoint for "+d.doorId);
    assert.ok(Number.isFinite(view.yaw)&&Math.hypot(view.x-d.x,view.z-d.z)<=12,d.doorId);
  }
});
test("opening view lands on the connected Island Road side for the first map request",async()=>{
  await import("../orchard/walk.js");
  await import("../marindi/flight.js");
  await import("./travel.js");
  const plan=worldPlan(source(readFileSync(new URL("../data/reference/explorer/district.js",import.meta.url),"utf8")));
  const surface=explorerSurface(T,plan.data),nav=worldMobility(plan.data,surface);
  const t=worldTravel(plan,nav,surface),start=t.stops.air;
  const path=nav.route(start,{x:0,z:53},"walk");
  assert.ok(path&&path.length<750,"Opening point should have a local route to the market perimeter");
  assert.equal(t.tour("flight").at(0).z,start.z);
});
test("the player car has a detailed tail but stays narrower than the clearance envelope",async()=>{
  await import("../data/reference/explorer/marindi/vehicles.js");
  const car=worldCar(T,kit);
  const size=new T.Box3().setFromObject(car).getSize(new T.Vector3());
  assert.ok(size.x<=2.2&&size.y<2&&size.z<5);
  assert.ok(car.getObjectByName("Tail lights"));
  assert.ok(car.children.length<9);
  const moving=worldCar(T,kit,true);
  assert.ok(moving.children.filter(o=>o.isMesh&&!o.material.transparent).every(o=>o.castShadow));
  assert.ok(moving.children.some(o=>o.isMesh&&o.material.transparent&&!o.castShadow));
});
