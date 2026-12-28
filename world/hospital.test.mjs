import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source} from "./export.mjs";
import "../explorer/navigation.js";
import "../marindi/kit.js";
import "../marindi/people.js";
import "./hospital.js";

const T=runInThisContext(readFileSync(new URL("../miniature/vendor/three/three.min.js",import.meta.url),"utf8")+"\nTHREE");
const path=[[545.65,-832.37],[547.68,-831.82],[548.5,-830.32],[548.85,-818.59]];
const ring=[[507.63,-829.35],[545.74,-830.5],[545.01,-846.04],[506.93,-844.26]];
const fixture={structureId:"B-0516-11455",siteId:"HF-002",doorId:"D-0516-11455",name:"Marindi District Hospital",
  ring,path,entrance:path[0],gate:path[1],wall:"masonry",roof:"metal",base:"slab",form:"gable",
  height_m:4.8,finish:"#769a9a",floors:1};
const scenario=process.env.MARINDI_REGION;
const plan=scenario?worldPlan(source(readFileSync(scenario,"utf8"))):{
  data:{region:{half:1500},buildings:[fixture],roads:[{width:6,points:[[483.99,-816.63],[557.32,-818.85]]}]}
};
const hospital=plan.data.buildings.find(b=>b.siteId==="HF-002");
function ground(x,z){
  const g=plan.data.terrain;
  if(!g)return 24+(x-545.65)*.081-(z+832.37)*.038;
  const u=(x-g.x)/g.step,v=(z-g.z)/g.step,i=Math.floor(u),j=Math.floor(v),k=j*g.cols+i;
  const row=n=>g.heights[n]*(1-u+i)+g.heights[n+1]*(u-i);
  return row(k)*(1-v+j)+row(k+g.cols)*(v-j);
}
const kit=MarindiKit(T);
const {group,obstacles,stop,update}=worldHospital(T,kit,plan,{ground});
update(stop.x,stop.z,stop.height,0,false);
group.updateMatrixWorld(true);
const V=(...q)=>new T.Vector3(...q);
function cast(from,to){
  const ray=V(...to).sub(V(...from));
  return new T.Raycaster(V(...from),ray.clone().normalize(),0,ray.length()).intersectObject(group);
}

test("the public name is legible from the walk stop, beneath a full-length H3 gable",()=>{
  assert.deepEqual(hospital.ring,ring);
  assert.deepEqual(hospital.path,path);
  assert.equal(stop.mode,"walk");
  assert.equal(stop.speed,0);
  assert.ok(stop.height>1.45&&stop.height<1.85);
  const title=group.getObjectByName("Hospital name");
  assert.equal(title.userData.text,hospital.name);
  const eye=[stop.x,ground(stop.x,stop.z)+stop.height,stop.z];
  const target=title.getWorldPosition(V(0,0,0));
  const camera=new T.PerspectiveCamera(stop.fov,16/9,.05,1100);
  camera.position.set(...eye);
  camera.rotation.set(stop.pitch,-stop.yaw,0,"YXZ");
  camera.updateMatrixWorld();
  const screen=target.clone().project(camera);
  assert.ok(Math.abs(screen.x)<.55&&Math.abs(screen.y)<.64&&screen.z<1);
  assert.ok(cast(eye,target.clone().lerp(V(...eye),-.01).toArray())[0]?.object===title);
  const base=ground(...path[0]);
  const top=(x,z)=>cast([x,base+8,z],[x,base-5,z])[0].point.y;
  for(const x of [510,526,543]){
    const f=(x-507.63)/38.11;
    const south=-829.35-1.15*f,north=-844.26-1.78*f;
    assert.ok(Math.abs(top(x,(south+north)/2)-base-4.8)<.17);
    assert.ok(top(x,south-.7)<base+3.9);
  }
  assert.equal(group.getObjectByName("Hospital roof").material.color.getHexString(),hospital.finish.slice(1));
});

test("registered approach is roofed at the gate and clear at walking height",()=>{
  const walk=explorerPath(path);
  const canopy=cast([path[1][0],ground(...path[1])+.8,path[1][1]],[path[1][0],ground(...path[1])+6,path[1][1]]);
  assert.ok(canopy.length&&canopy[0].distance>1.35);
  for(const offset of [-.48,0,.48])for(const h of [.11,.75,1.52,2]){
    let prior;
    for(let i=0;i<=28;i++){
      const p=walk.at(walk.length*i/28);
      const x=p.x+Math.cos(p.yaw)*offset,z=p.z+Math.sin(p.yaw)*offset;
      const next=[x,ground(x,z)+h,z];
      if(prior)assert.ok(!cast(prior,next).length,"route blocked at "+i+" / "+offset+" / "+h);
      prior=next;
    }
  }
  assert.ok(obstacles.length>=4);
  for(const p of obstacles){
    assert.ok(walk.nearest(p.x,p.z).distance>p.radius+.89);
    assert.ok(Math.hypot(p.x-stop.x,p.z-stop.z)>p.radius+1);
    for(const road of plan.data.roads){
      const d=explorerPath(road.points).nearest(p.x,p.z).distance;
      assert.ok(d>road.width/2+p.radius+1);
    }
  }
});

test("near details stream out in flight while the footprint and teal roof stay visible",t=>{
  function stats(){
    let calls=0,triangles=0;
    group.traverseVisible(o=>{
      if(!o.isMesh)return;
      calls++;
      triangles+=(o.geometry.index?.count??o.geometry.attributes.position.count)/3;
      assert.ok(o.geometry.attributes.position.array.every(Number.isFinite));
    });
    return {calls,triangles};
  }
  update(stop.x,stop.z,1.6,14,true);
  const near=stats();
  update(0,0,300,15,false);
  const far=stats();
  assert.ok(near.triangles<65000&&near.calls<65);
  assert.ok(far.calls<12&&far.triangles<near.triangles/2&&far.triangles>10);
  t.diagnostic(JSON.stringify({near,far}));
});

test("the paved approach has a consistent surface across both changes of direction",()=>{
  const geometry=group.getObjectByName("Hospital walk").geometry;
  const {position}=geometry.attributes;
  const corners=geometry.index.array;
  let winding;
  for(let i=0;i<corners.length;i+=3){
    const [a,b,c]=Array.from(corners.slice(i,i+3),j=>V(0,0,0).fromBufferAttribute(position,j));
    const signed=b.sub(a).cross(c.sub(a)).y;
    assert.ok(Math.abs(signed)>.0001);
    winding??=Math.sign(signed);
    assert.equal(Math.sign(signed),winding,"folded paving");
  }
  for(const [x,z] of path.slice(0,3)){
    const groundY=ground(x,z);
    const hits=cast([x,groundY+.04,z],[x,groundY-.04,z]);
    assert.ok(hits.some(h=>Math.abs(h.point.y-groundY)<.025));
  }
});

test("the arriving visitor sees an attentive receptionist and the sign above the desk",()=>{
  const head=group.getObjectByName("Receptionist");
  assert.ok(head);
  const sign=group.getObjectsByProperty("isMesh",true).find(m=>m.userData.text==="Reception");
  const [x,z]=hospital.gate,eye=[x,ground(x,z)+1.62,z];
  const poses=[];
  for(const t of [0,.45,1.3,4,8]){
    update(x,z,1.62,t,false);
    group.updateMatrixWorld(true);
    const target=head.getWorldPosition(V(0,0,0));
    const hit=cast(eye,target.toArray())[0]?.object;
    assert.ok(hit&&head.getObjectById(hit.id),"face visible from gate");
    assert.ok(target.y>ground(...hospital.entrance)+1.38);
    const label=sign.getWorldPosition(V(0,0,0));
    assert.equal(cast(eye,label.lerp(V(...eye),-.01).toArray())[0]?.object,sign);
    const gaze=V(0,0,1).transformDirection(head.matrixWorld);
    assert.ok(gaze.dot(V(...eye).sub(target).normalize())>.96);
    poses.push(gaze.y);
  }
  assert.ok(Math.max(...poses)-Math.min(...poses)>.04);
});

test("lobby furnishings leave a clear passage up to the reception counter",()=>{
  const [x,z]=hospital.entrance,base=ground(x,z);
  const [a,c]=ring[1],[u,v]=ring[2],length=Math.hypot(u-a,v-c);
  const dx=(u-a)/length,dz=(v-c)/length;
  for(const s of [-.61,0,.61])for(const h of [.09,.82,1.04,1.6,2.1]){
    const pos=d=>[x+s*dx+d*dz,base+h,z+s*dz-d*dx];
    assert.equal(cast(pos(-.25),pos(2.22)).length,0);
    if(h===.82)assert.ok(cast(pos(2.22),pos(2.7)).length);
  }
});
