import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import "../marindi/kit.js";
import "./flying.js";

const T=runInThisContext(readFileSync(new URL("../miniature/vendor/three/three.min.js",import.meta.url),"utf8")+"\nTHREE");
const pose=()=>({mode:"fly",x:0,z:0,height:85,speed:0,yaw:0,pitch:-.335,fov:52});
const {step}=marindiFlightControls({half:500});
function hold(p,input,seconds=1,hz=60){
  for(let i=0;i<Math.round(seconds*hz);i++)step(p,input,1/hz);
  return p;
}

test("ease into flight, boost, coast briefly and brake to an exact stop",()=>{
  const p=hold(pose(),{forward:1},.1);
  const initial=p.speed;
  hold(p,{forward:1});
  assert.ok(p.z< -30&&initial>0&&initial<p.speed);
  const cruise=p.speed;
  hold(p,{forward:1,fast:true});
  assert.ok(p.speed>1.5*cruise);
  const brake=structuredClone(p),start=p.z;
  hold(p,{},.25);
  hold(brake,{forward:1,brake:true},.25);
  assert.ok(start>brake.z&&brake.z>p.z&&brake.speed<p.speed);
  assert.ok(p.speed>0&&p.speed<cruise);
  for(const q of [p,brake]){
    hold(q,{},1);
    assert.equal(q.speed,0);
    assert.equal(q.flight,undefined);
    assert.equal(q.pitch,pose().pitch);
  }
});

test("turns lean into the bend, opening out at speed and levelling hands off",()=>{
  const slow=hold(pose(),{forward:1,turn:1});
  const quick=hold(pose(),{forward:1,turn:1,fast:true});
  assert.ok(slow.x>0&&slow.z<0&&slow.yaw>quick.yaw&&quick.yaw>0);
  assert.ok(slow.flight.bank<-.2&&slow.flight.bank>-.65);
  hold(slow,{forward:1});
  assert.ok(Math.abs(slow.flight.bank)<.01);
  const left=hold(pose(),{forward:1,turn:-1});
  assert.ok(left.x<0&&left.flight.bank>0);
  const low=hold(pose(),{forward:1,turn:1,rise:1},2,15);
  const high=hold(pose(),{forward:1,turn:1,rise:1},2,120);
  assert.ok(Math.hypot(high.x-low.x,high.z-low.z,high.height-low.height)<1);
});

test("bound both maps, pitch with climbs and dives, preserve low tour handovers",()=>{
  const up=hold(pose(),{forward:1,rise:1}),down=hold(pose(),{forward:1,rise:-1});
  assert.ok(up.height>120&&up.flight.pitch>.2);
  assert.ok(down.height<60&&down.flight.pitch<-.2);
  hold(up,{forward:1,fast:true,rise:1},15);
  assert.equal(up.height,760);
  assert.equal(up.z,-500);
  hold(down,{rise:-1},5);
  assert.equal(down.height,20);
  const low=hold({...pose(),height:6},{turn:1,rise:-1});
  assert.equal(low.height,6);
  assert.equal(low.flight.chase,0);
  const edge={...pose(),x:1200,yaw:Math.PI/2};
  marindiFlightControls({half:1500}).step(edge,{forward:1,fast:true},5);
  assert.equal(edge.x,1500);
});

test("keep map strafing, reverse, turn, and reduced motion free of chase movement",()=>{
  for(const input of [{side:1},{forward:-1},{turn:-1},{rise:1},{forward:1,turn:-1,reduced:true}]){
    const p=hold(pose(),input);
    assert.equal(p.flight.chase,0);
    if(input.side)assert.ok(p.x>0);
    if(input.forward===-1)assert.ok(p.z>0);
    if(input.reduced)assert.equal(p.flight.bank,0);
    hold(p,{},1.5);
    assert.equal(p.flight,undefined);
  }
});

test("a short forward tap cannot keep pulling the camera back after release",()=>{
  const p=hold({...pose(),height:177},{forward:1},.1);
  const initial=p.flight.chase;
  assert.ok(initial<.4);
  hold(p,{},.16);
  assert.ok(p.flight.chase<=initial);
  assert.ok(p.speed>0);
});

test("both wings have outward upper and lower surfaces from root to tip and span the chase view",()=>{
  const scene=new T.Scene(),update=marindiPlane(T,MarindiKit(T),scene);
  const camera=new T.PerspectiveCamera(54,16/9,.06,20500);
  const p=hold(pose(),{forward:1});
  camera.position.set(p.x,p.height,p.z);
  camera.rotation.set(p.pitch,-p.yaw,0,"YXZ");
  update(p,camera,1);
  camera.updateMatrixWorld();scene.updateMatrixWorld();
  const plane=scene.children[0];
  for(const s of [-1,1])for(const x of [1.25,2.5,3.56,4.08,4.54,4.8])for(const face of [-1,1]){
    // Sample all four paint bands, clear of the struts and navigation lights.
    const origin=plane.localToWorld(new T.Vector3(s*x,1.2+face*.5,-.2));
    const ray=new T.Raycaster(origin,new T.Vector3(0,-face,0),0,.8);
    const hit=ray.intersectObject(plane,true)[0];
    assert.ok(hit,"Missing wing surface at x="+s*x+" from "+(face>0?"above":"below"));
    assert.ok(hit.face.normal.y*face>.8,"Inverted wing at x="+s*x);
    const pixel=hit.point.clone().project(camera);
    assert.ok(s*pixel.x>x*.035&&s*pixel.x<.3&&pixel.y<0&&pixel.y>-.6);
  }
});

test("chase frames the aircraft below centre in both orientations and restores the map and tour",()=>{
  const scene=new T.Scene(),update=marindiPlane(T,MarindiKit(T),scene);
  const plane=scene.children[0],prop=plane.getObjectByName("Propeller");
  const camera=new T.PerspectiveCamera();
  function draw(p,t=1){
    camera.position.set(p.x,p.height,p.z);
    camera.rotation.set(p.pitch,-p.yaw,0,"YXZ");
    update(p,camera,t);
    camera.updateProjectionMatrix();camera.updateMatrixWorld();scene.updateMatrixWorld();
  }
  assert.ok(prop);
  draw(pose());
  assert.equal(plane.visible,false);
  for(const [aspect,fov] of [[16/9,52],[.46,74]]){
    camera.aspect=aspect;camera.fov=fov;
    const p=hold(pose(),{forward:1,turn:1,rise:-1});
    draw(p);
    assert.ok(plane.visible&&plane.rotation.z<0);
    assert.ok(camera.position.y>p.height);
    const centre=plane.position.clone().project(camera);
    assert.ok(Math.abs(centre.x)<.05&&centre.y<-.2&&centre.y>-.6);
    const angle=prop.rotation.z;
    draw(p,1.05);
    assert.notEqual(prop.rotation.z,angle);
    const bounds=new T.Box3(),v=new T.Vector3();
    plane.traverse(o=>{
      if(!o.isMesh)return;
      assert.equal(o.castShadow,false);
      const points=o.geometry.attributes.position;
      for(let i=0;i<points.count;i++){
        v.fromBufferAttribute(points,i).applyMatrix4(o.matrixWorld).project(camera);
        bounds.expandByPoint(v);
      }
    });
    assert.ok(bounds.min.x>-.95&&bounds.max.x<.95&&bounds.max.x-bounds.min.x>.34);
    assert.ok(bounds.min.y>-.95&&bounds.max.y<0);
    draw(hold(p,{},1.5));
    assert.equal(plane.visible,false);
    assert.deepEqual(camera.position.toArray(),[p.x,p.height,p.z]);
    assert.equal(camera.rotation.x,p.pitch);
  }
  draw({...pose(),speed:80});
  assert.equal(plane.visible,false);
});

test("the chase starts above the pilot and a banking wing enters from outside the frame",()=>{
  const scene=new T.Scene(),update=marindiPlane(T,MarindiKit(T),scene);
  const plane=scene.children[0],camera=new T.PerspectiveCamera(52,16/9,.06,20500);
  const p={...pose(),pitch:1.32,height:20};
  for(let i=0;i<60;i++){
    step(p,{forward:1,turn:1,rise:1},1/60);
    camera.position.set(p.x,p.height,p.z);
    camera.rotation.set(p.pitch,-p.yaw,0,"YXZ");
    update(p,camera,i/60);
    assert.ok(camera.position.y>=p.height);
    if(!plane.visible)continue;
    camera.updateMatrixWorld();scene.updateMatrixWorld();
    const tip=new T.Vector3(-4.95,1.28,-.36).applyMatrix4(plane.matrixWorld).project(camera);
    assert.ok(tip.y< -1);
    return;
  }
  assert.fail("Aircraft never entered the scene");
});
