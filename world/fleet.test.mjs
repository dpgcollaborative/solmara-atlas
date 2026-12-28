import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import "../marindi/kit.js";
import "./driving.js";
import "./fleet.js";

const T=runInThisContext(readFileSync(new URL("../miniature/vendor/three/three.min.js",import.meta.url),"utf8")+"\nTHREE");
globalThis.THREE=T;
runInThisContext(readFileSync(new URL("./scene.js",import.meta.url),"utf8"));
await import("../data/reference/explorer/marindi/vehicles.js");
const kit=MarindiKit(T);
function fixture(){
  const car=worldCar(T,kit,true);
  const carView=marindiCarView(T,kit,car,{free:()=>true},{ground:()=>0});
  const group=new T.Group(),traffic=new T.Group();
  traffic.name="Road traffic";
  for(const kind of ["car","car","bus","van"])traffic.add(MarindiVehicle(kit,{kind}));
  group.add(traffic);
  return {car,carView,life:{group},traffic:traffic.children};
}

function driver(){
  const model=new T.Group();
  model.name="Test hatch";
  for(const x of [-.7,.7])for(const z of [-1,1]){
    const wheel=kit.cylinder(model,"#222",x,.3,z,.3,.3,.1);
    wheel.name=(z>0?"front":"rear")+(x>0?"Left":"Right");
    if(x<0)wheel.rotation.y=Math.PI;
  }
  const position=[],color=[];
  for(const [x,r,g,b] of [[-.7,.7,.01,.01],[.7,.9,.8,.7],[0,.7,.01,.01]]){
    position.push(x,.7,-1.9,x+.08,.7,-1.9,x,.83,-1.9);
    for(let i=0;i<3;i++)color.push(r,g,b);
  }
  position.push(0,0,2,1,1.5,2,-1,1,2);
  color.push(1,1,1,1,1,1,1,1,1);
  const geometry=new T.BufferGeometry();
  geometry.setAttribute("position",new T.Float32BufferAttribute(position,3));
  geometry.setAttribute("color",new T.Float32BufferAttribute(color,3));
  geometry.setIndex(Array.from({length:12},(_,i)=>i));
  kit.mesh(model,"#fff",geometry).name="Body";
  return model;
}

test("missing models leave the original car, lights and traffic untouched",()=>{
  const {car,life,traffic}=fixture(),parts=[...car.children],van=[...traffic[3].children];
  worldFleet(T,car,life)({mode:"drive"},0);
  assert.deepEqual(car.children,parts);
  assert.deepEqual(traffic[3].children,van);
  assert.ok(parts.every(o=>o.visible));
});

test("the player keeps its contact shadow, mirrored wheels, brakes and reverse lamps",()=>{
  const {car,life,carView}=fixture(),source=driver();
  const patch=car.children.find(o=>o.material?.transparent);
  const camera=new T.PerspectiveCamera();
  const update=worldFleet(T,car,life,{driver:source});
  const p={mode:"drive",x:0,z:0,pitch:-.19,yaw:0,speed:5,driving:{steer:1,wheel:.21,roll:2,braking:true,reverse:false}};
  carView(p,camera,1);
  update(p,1);
  const model=car.getObjectByName("Test hatch");
  assert.notEqual(model,source);
  assert.equal(source.parent,null);
  assert.equal(patch.parent,car);
  assert.ok(patch.visible && model.getObjectByName("Body").castShadow);
  const visible=[];
  car.traverseVisible(o=>visible.push(o));
  assert.ok(!visible.includes(car.getObjectByName("Brake strip")));
  for(const name of ["frontLeft","frontRight","rearLeft","rearRight"]){
    const original=source.getObjectByName(name),wheel=model.getObjectByName(name);
    assert.deepEqual(wheel.position,original.position);
    const expected=new T.Quaternion().setFromEuler(new T.Euler(2*.345/.3,name.startsWith("front")?-.21:0,0,"YXZ"));
    assert.ok(expected.multiply(original.quaternion).angleTo(wheel.quaternion)<1e-6);
  }
  const stop=model.getObjectByName("Brake lenses"),reverse=model.getObjectByName("Reverse lenses");
  assert.equal(stop.geometry.index.count,3);
  assert.ok(stop.visible && !reverse.visible);
  Object.assign(p.driving,{braking:false,reverse:true});
  carView(p,camera,1.1);
  update(p,1.1);
  assert.ok(!stop.visible && reverse.visible);
  update({mode:"drive"},1.2);
  assert.ok(!stop.visible && !reverse.visible);
});

test("a lower-detail one-piece wheel mesh rolls around four separate hubs",()=>{
  const {car,life,traffic:[a]}=fixture(),compact=new T.Group();
  const geometry=new T.BufferGeometry(),points=[];
  for(const x of [-.7,.7])for(const z of [-1,1]){
    points.push(x,0,z-.2,x,.6,z,x,.3,z+.2);
  }
  geometry.setAttribute("position",new T.Float32BufferAttribute(points,3));
  geometry.setIndex(Array.from({length:12},(_,i)=>i));
  kit.mesh(compact,"#222",geometry).name="runningGear";
  const update=worldFleet(T,car,life,{compact});
  update({mode:"walk"},0);
  a.position.z+=.45;
  update({mode:"walk"},.1);
  const front=a.getObjectByName("frontLeft");
  assert.ok(front && front.position.x>0 && front.position.z>0);
  assert.ok(Math.abs(front.rotation.x-1.5)<1e-5);
  assert.equal(geometry.index.count,12);
});

test("traffic retains the original routes, visibility and van, with isolated bus wheel transforms",()=>{
  const {car,life,traffic}=fixture(),[a,b,bus,van]=traffic;
  const compact=new T.Group(),coach=new T.Group();
  compact.name="Compact";
  kit.box(compact,"#f80",0,.5,0,1.8,1,3.8);
  const gear=new T.InstancedMesh(new T.BoxGeometry(),new T.MeshStandardMaterial(),2);
  gear.name="Wheels";
  gear.setMatrixAt(0,new T.Matrix4().makeTranslation(.9,.4,2));
  gear.setMatrixAt(1,new T.Matrix4().makeTranslation(-.9,.4,-2));
  coach.add(gear);
  const update=worldFleet(T,car,life,{compact,bus:coach});
  const wheels=bus.getObjectByName("Wheels");
  assert.ok(wheels.isInstancedMesh);
  assert.notEqual(a.getObjectByName("Compact"),b.getObjectByName("Compact"));
  assert.equal(van.getObjectByName("Compact"),undefined);
  a.visible=false;
  update({mode:"walk"},0);
  bus.position.z=1.3;
  update({mode:"walk"},.2);
  assert.equal(a.visible,false);
  assert.equal(bus.position.z,1.3);
  assert.notDeepEqual(wheels.instanceMatrix.array,gear.instanceMatrix.array);
  const stopped=wheels.instanceMatrix.array.slice();
  update({mode:"walk"},.2);
  assert.deepEqual(wheels.instanceMatrix.array,stopped);
});

test("delivery vans get independent rigs and roll at the radius of nested steering hubs",()=>{
  const {car,life,traffic}=fixture(),van=traffic.at(-1),outer=new T.Group();
  function rig(name,nested){
    const truck=new T.Group();
    truck.name=name;
    for(const side of ["Plus","Minus"])for(const axle of ["Front","Rear"]){
      const hub=new T.Bone(),mount=new T.Bone();
      hub.name=axle+side;
      const front=nested&&axle==="Front";
      const axleOffset=front?mount:hub;
      axleOffset.position.set(side==="Plus"?.7:-.7,.34,axle==="Front"?1.5:-1.19);
      if(front)mount.name="Steer"+side;
      truck.add(mount);mount.add(hub);
    }
    return truck;
  }
  const pickup=rig("Pickup",false),lorry=rig("Truck",true);
  let clones=0;
  const corridor={installFreight:fn=>assert.equal(fn(outer).name,"Truck")};
  const fleet=worldFleet(T,car,life,{pickup,lorry,cloneRig:o=>{clones++;return o.clone()}},corridor);
  assert.equal(clones,2);
  assert.ok(van.getObjectByName("Pickup"));
  fleet({mode:"walk"},0);
  van.position.z+=.34;
  outer.position.z+=.68;
  fleet({mode:"walk"},.1);
  for(const name of ["FrontPlus","FrontMinus","RearPlus","RearMinus"]){
    assert.ok(Math.abs(van.getObjectByName(name).rotation.x-1)<1e-5);
    assert.ok(Math.abs(outer.getObjectByName(name).rotation.x-2)<1e-5);
    assert.equal(lorry.getObjectByName(name).rotation.x,0);
  }
  assert.ok(Math.abs(outer.getObjectByName("SteerPlus").rotation.x)<1e-8);
});
