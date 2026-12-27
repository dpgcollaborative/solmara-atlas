import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import "../data/reference/explorer/district.js";
import "../explorer/navigation.js";
import "../explorer/surface.js";
import "../marindi/kit.js";
import "./plan.js";
import "./mobility.js";
import "./driving.js";
import "./travel.js";
import "../orchard/route.js";
import "../orchard/walk.js";
import "../marindi/flight.js";
import "./landscape.js";
import "./verges.js";

const T=runInThisContext(readFileSync(new URL("../miniature/vendor/three/three.min.js",import.meta.url),"utf8")+"\nTHREE");
globalThis.THREE=T;
runInThisContext(readFileSync(new URL("./scene.js",import.meta.url),"utf8"));
await import("../data/reference/explorer/marindi/vehicles.js");
const kit=MarindiKit(T),plan=worldPlan(marindiDistrict);
const surface=explorerSurface(T,plan.data),nav=worldMobility(plan.data,surface);
const driving=marindiDrive(nav,plan);
const car=(x,z,yaw=0)=>({x,z,yaw,mode:"drive",pitch:-.19,speed:0,fov:62});
function run(p,input,seconds,dt=.05){
  for(let i=0;i<Math.round(seconds/dt);i++){
    const {x,z,yaw}=p;
    driving.step(p,input,dt);
    assert.ok(nav.free(p.x,p.z,"drive"),JSON.stringify(p));
    assert.ok(Math.hypot(p.x-x,p.z-z)<=20*dt+.001,"no teleport");
    assert.ok(Math.abs(p.yaw-yaw)<3*dt,"no sudden spins");
  }
}

test("hold the accelerator to cross either G2 bridge at speed with a little initial drift",()=>{
  assert.equal(plan.data.version,"2026.8-G2");
  assert.equal(plan.data.bridges.length,2);
  for(const bridge of plan.data.bridges){
    const path=nav.paths.drive,at=path.nearest(bridge.x,bridge.z).along;
    const {x,z,yaw}=path.at(at-75);
    for(const dt of [.02,.08]){
      const p=car(x,z,yaw+.25);
      run(p,{forward:1,fast:true},8,dt);
      const q=path.nearest(p.x,p.z);
      assert.ok(q.along>at+38 && q.distance<1.6 && p.speed>=18,JSON.stringify(p));
    }
  }
});

test("one right turn links the two bridges without clipping the hall, trees or street furniture",()=>{
  const {data,tiles,mounts}=plan;
  const network=worldMobility(data,surface);
  const trees=worldLandscape(T,kit,data,surface,tiles,mounts);
  network.obstacles.push(...trees.trunks,...mounts.map(m=>({...m,radius:1.55})));
  network.obstacles.push(...worldVerges(T,kit,plan,surface,network).obstacles);
  const driver=marindiDrive(network,plan);
  const {x,z,yaw}=network.paths.drive.at(0),p=car(x,z,yaw);
  const crossed=new Set();
  for(let i=0;i<1200;i++){
    const turn=p.x>39 && p.z<53 && p.z>40?1:0;
    driver.step(p,{forward:1,fast:true,turn},.05);
    assert.ok(network.free(p.x,p.z,"drive"),JSON.stringify(p));
    assert.ok(Math.abs(p.x)>=36 || p.z<=-40 || p.z>=64);
    for(const b of data.bridges)if(Math.hypot(p.x-b.x,p.z-b.z)<2)crossed.add(b.id);
  }
  assert.equal(crossed.size,2);
  assert.ok(p.x>400);
});

test("steering eases in, releasing steadies the car, braking and reverse are distinct",()=>{
  const {x,z,yaw}=nav.paths.drive.at(40),p=car(x,z,yaw);
  run(p,{forward:1},2);
  assert.ok(p.speed>7 && p.speed<14);
  run(p,{turn:1,forward:1},.05);
  assert.ok(p.driving.steer>0 && p.driving.steer<1);
  run(p,{forward:1},1.6);
  assert.ok(Math.abs(p.yaw-yaw)<.06);
  run(p,{forward:-1},.25);
  assert.ok(p.speed>0 && p.driving.braking && !p.driving.reverse);
  run(p,{brake:true,forward:-1},1);
  assert.equal(p.speed,0);
  assert.ok(p.driving.braking);
  const roll=p.driving.roll;
  run(p,{forward:-1,fast:true},2);
  assert.ok(p.speed< -2 && p.speed>=-6 && p.driving.reverse && !p.driving.braking);
  assert.ok(p.driving.roll<roll);
  run(p,{},2);
  assert.equal(p.speed,0);
  assert.ok(!p.driving.reverse && !p.driving.braking);
});

test("right steering in reverse backs the tail to the driver's right",()=>{
  const {x,z,yaw}=nav.paths.drive.at(40),p=car(x,z,yaw);
  run(p,{forward:-1,turn:1},.85);
  assert.ok(p.yaw<yaw-.06,JSON.stringify(p));
  assert.ok((p.x-x)*Math.cos(yaw)+(p.z-z)*Math.sin(yaw)>.2);
});

test("a short turn input chooses River Road while going straight stays on Market Square",()=>{
  for(const right of [false,true]){
    const p=car(40.9,8);
    run(p,{forward:1,turn:+right},.65);
    run(p,{forward:1},4);
    if(right)assert.ok(p.x>58 && Math.abs(p.z+5)<3,JSON.stringify(p));
    else assert.ok(p.z< -22 && Math.abs(p.x-41)<2,JSON.stringify(p));
  }
});

test("a tight unmarked turn follows the perimeter and a kerb-facing start can recover",()=>{
  const east=car(11,69,Math.PI/2);
  run(east,{forward:1,fast:true},6);
  assert.ok(east.z<54 && Math.abs(east.x-41)<2,JSON.stringify(east));
  const kerb=car(0,67.1,0);
  run(kerb,{forward:1},4);
  assert.ok(Math.abs(kerb.x)>10,JSON.stringify(kerb));
});

test("short survey legs before the west bend do not hide the corner at speed",()=>{
  const p=car(20,69,-Math.PI/2);
  let speed=Infinity;
  for(let i=0;i<160;i++){
    run(p,{forward:1,fast:true},.05);
    if(p.x< -37 && p.z>60)speed=Math.min(speed,p.speed);
  }
  assert.ok(speed>1 && speed<8 && p.z<55,JSON.stringify(p));
});

test("at a real dead end the car slows to a stop before its kerb and can back out",()=>{
  const p={...nav.snap(-161.5,23,"drive"),mode:"drive",speed:12};
  if(Math.cos(p.yaw)>0)p.yaw+=Math.PI;
  run(p,{forward:1},4);
  assert.ok(p.z>47 && p.z<50 && p.speed===0,JSON.stringify(p));
  run(p,{forward:-1},3);
  assert.ok(p.z<40 && p.speed<0);
});

test("a drag towards a side street chooses a turn without further keys",()=>{
  const p=car(40.9,8);
  run(p,{forward:1},.2);
  p.yaw+=.34;
  run(p,{forward:1},4.5);
  assert.ok(p.x>58 && Math.abs(p.z+5)<3,JSON.stringify(p));
});

test("the crop stops a player, who can then reverse back onto the road",()=>{
  const p={...nav.snap(489,413,"drive"),speed:12,mode:"drive"};
  if(Math.sin(p.yaw)<0)p.yaw+=Math.PI;
  run(p,{forward:1},3);
  assert.ok(p.x>499 && p.speed===0,JSON.stringify(p));
  run(p,{forward:-1},3);
  assert.ok(p.x<494 && p.speed<0);
});

test("taking over a tour uses the manual controller, while guided and walking poses stay separate",()=>{
  const travel=worldTravel(plan,nav,surface),tour=travel.tour("drive");
  const p=tour.at(8);
  assert.equal(p.driving,undefined);
  travel.step(p,{forward:1,reduced:true},.05);
  assert.ok(p.driving.reduced);
  assert.equal(tour.at(8).driving,undefined);
  const walk={...travel.stops.square};
  travel.step(walk,{turn:1},.05);
  assert.equal(walk.driving,undefined);
  const model=worldCar(T,kit),camera=new T.PerspectiveCamera(62,1,.065,100);
  const view=marindiCarView(T,kit,model,nav,surface);
  view(p,camera,1);
  p.yaw+=.15;
  view(p,camera,1.05);
  assert.equal(camera.fov,62);
  assert.ok(Math.abs(camera.rotation.y+p.yaw)<1e-6);
});

test("manual driving articulates wheels, shows brake and reverse lights and protects the chase view",()=>{
  const model=worldCar(T,kit),camera=new T.PerspectiveCamera(62,1,.065,100);
  const view=marindiCarView(T,kit,model,{free:(x,z)=>z<4},{ground:()=>0,water:()=>false});
  const p=car(0,0);
  const tail=model.getObjectByName("Tail lights").children[0].material;
  const original=tail.color.getHex();
  p.driving={braking:true,steer:.6,roll:2,reverse:false};
  camera.position.set(0,3.21,7.65);
  view(p,camera,1);
  const front=model.getObjectByName("Front wheel");
  assert.ok(front.rotation.y<0 && front.rotation.x!==0);
  assert.ok(model.getObjectByName("Brake strip").visible);
  assert.ok(camera.position.z<4 && camera.position.y>=3 && camera.rotation.x<-.3);
  Object.assign(p.driving,{reverse:true,braking:false});
  view(p,camera,1.1);
  assert.ok(model.getObjectByName("Reverse lights").visible);
  assert.ok(!model.getObjectByName("Brake strip").visible);
  camera.position.set(10,20,30);
  view(car(0,0),camera,1.2);
  assert.deepEqual(camera.position.toArray(),[10,20,30]);
  assert.equal(tail.color.getHex(),original);
  assert.ok(!model.getObjectByName("Reverse lights").visible);
  assert.equal(front.rotation.x,0);
});
