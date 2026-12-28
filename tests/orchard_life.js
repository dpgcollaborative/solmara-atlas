const {test} = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const T = vm.runInNewContext(fs.readFileSync(require.resolve("../miniature/vendor/three/three.min.js"),"utf8")+";THREE");
require("../marindi/kit.js");
require("../explorer/navigation.js");
require("../orchard/district.js");
require("../orchard/life.js");

const data = orchardDistrict;
const ground = (x,z) => (x+440)*.01 + (z+166)*.003;
const {group,update,blocks,sources} = orchardLife(T, MarindiKit(T), data, ground);
const mother = group.getObjectByName("Mother"), pupil = group.getObjectByName("Pupil");
const courier = group.getObjectByName("Courier");
const close = (a,b,tolerance) => assert.ok(Math.abs(a-b)<tolerance, a+" vs "+b);

test("only the courier and the two conversations have sound sources", () => {
  const neighbour=group.getObjectByName("Neighbour"), shopkeeper=group.getObjectByName("Shopkeeper");
  function midpoint(a,b) {
    const {x,z}=a.position.clone().lerp(b.position,.5);
    return {x,z};
  }
  update(0,false);
  const start=sources(), saved=structuredClone(start);
  for(const t of [0,8,30,45]) {
    update(t,false);
    const frame=sources();
    assert.deepEqual(Object.keys(frame).sort(),["family","motor","neighbours"]);
    assert.equal(frame.motor.x,courier.position.x);
    assert.equal(frame.motor.z,courier.position.z);
    assert.deepEqual(frame.family,midpoint(mother,pupil));
    assert.deepEqual(frame.neighbours,midpoint(neighbour,shopkeeper));
    assert.deepEqual(frame.neighbours,start.neighbours);
  }
  assert.notDeepEqual(sources().family,start.family);
  assert.deepEqual(start,saved);
});

test("courier velocity follows the speed ramp and heading even when seeking through the U-turn", () => {
  function sample(t) {
    update(t,false);
    const {motor}=sources(), yaw=courier.rotation.y;
    close(motor.vx,motor.speed*Math.sin(yaw),1e-9);
    close(motor.vz,motor.speed*Math.cos(yaw),1e-9);
    return motor;
  }
  const turn=sample(34.4);
  close(turn.speed,1.85,1e-9);
  assert.ok(turn.vz < -1.8);
  const inbound=sample(40), outbound=sample(20);
  assert.ok(inbound.vx<0 && outbound.vx>0);
  close(inbound.speed,5.1,1e-9);
  close(outbound.speed,5.1,1e-9);
  close(sample(31).speed-sample(32).speed,1.3,1e-9);
  close(sample(38).speed-sample(37).speed,1.3,1e-9);
  update(34.4,true);
  assert.deepEqual(sources().motor,turn);
});

test("the parked scooter's obstacle follows its painted shell and both tyres touch pavement", () => {
  update(0,false);
  const scooter = group.getObjectByName("Parked scooter");
  const [{x,z,yaw,w,d}] = blocks;
  close(x,-439.7,.1);
  close(z,-159.9,.1);
  close(yaw,1.50,.04);
  const bounds = new T.Box3().setFromObject(scooter,true);
  const wheels = scooter.children.filter(o=>o.name==="Wheel");
  assert.equal(wheels.length,2);
  for(const wheel of wheels) {
    const axle=wheel.getWorldPosition(new T.Vector3());
    close(new T.Box3().setFromObject(wheel,true).min.y,ground(axle.x,axle.z)+.11,.002);
  }
  close(bounds.min.y,ground(x,z)+.11,.02);
  close(bounds.getCenter(new T.Vector3()).x,x,.1);
  close(bounds.getCenter(new T.Vector3()).z,z,.1);
  close(bounds.max.x-bounds.min.x,d,.13);
  close(bounds.max.z-bounds.min.z,w,.14);
  close(bounds.max.y-bounds.min.y,1.25,.12);
});

test("a conversation by number 4 leads into a walk toward school", () => {
  update(0,false);
  for(const [person,z,height] of [[mother,-167.1,1.67],[pupil,-166.35,1.33]]) {
    close(person.position.x,-440.5,.1);
    close(person.position.z,z,.04);
    // Box3.setFromObject includes folded-away rain gear.
    person.updateWorldMatrix(true,true);
    const bounds = new T.Box3();
    person.traverseVisible(o=>{ if(o.isMesh) bounds.expandByObject(o,true); });
    close(bounds.max.y-bounds.min.y,height,.08);
    close(bounds.min.y,ground(person.position.x,z)+.11,.01);
  }
  const start = pupil.position.clone(), glance = pupil.getObjectByName("Head").quaternion.clone();
  update(3,false);
  close(start.distanceTo(pupil.position),0,.01);
  assert.ok(glance.angleTo(pupil.getObjectByName("Head").quaternion)>.03);
  update(8,false);
  assert.ok(pupil.position.x > start.x+2.7 && pupil.position.z< -165.5);
  update(30,false);
  const lane = explorerPath([[-424.03,-159.05],[-422.63,-179.91],[-413.5,-316.68]]);
  for(const {position:{x,y,z}} of [mother,pupil]) {
    assert.ok(z< -172);
    close(lane.nearest(x,z).distance,3.8,.47);
    close(y,ground(x,z)+.11,.005);
  }
});

test("the school walk and Market Street delivery stay continuous through turns", () => {
  const market = explorerPath([[-548.13,-116.47],[-479.78,-127.57],[-425.54,-136.38],[-248.23,-147.44]]);
  const last = new Map();
  let passed = false, returned = false;
  for(let t=0;t<270;t+=.25) {
    update(t,false);
    const {x,y,z} = courier.position;
    if(x < -544 || x > -336)
      assert.ok(courier.position.distanceTo(last.get(courier))<.8,"the rider slows for the U-turn");
    for(const actor of [courier,mother,pupil]) {
      const p = actor.position;
      if(last.has(actor)) assert.ok(p.distanceTo(last.get(actor)) < (actor===courier?1.9:.5),actor.name+" at "+t);
      last.set(actor,p.clone());
    }
    if(x> -489 && x< -425) passed = true;
    if(t>120 && mother.position.x< -439) returned = true;
    assert.ok(market.nearest(x,z).distance<2.4);
    close(y,ground(x,z),.01);
    close(mother.position.distanceTo(pupil.position),.75,.07);
  }
  assert.ok(passed && returned);
});

test("the school pair keep a foot planted without skating on the straight", () => {
  for(const person of [mother,pupil]) {
    const feet=[];
    person.traverse(o=>{if(o.name==="Foot") feet.push(o);});
    let last;
    for(let i=0;i<72;i++) {
      update(6+i/40,false);
      person.updateWorldMatrix(true,true);
      const positions=feet.map(o=>o.getWorldPosition(new T.Vector3()));
      const floor=person.position.y;
      const heights=feet.map(o=>new T.Box3().setFromObject(o,true).min.y-floor);
      close(Math.min(...heights),0,.005);
      if(i) assert.ok(positions.some((p,j)=>p.distanceTo(last[j])<.006), person.name+" at "+i);
      last=positions;
    }
  }
});

test("rain opens umbrellas and the full street stays within the rendering budget", () => {
  update(7,true);
  let umbrellas=0, draws=0, faces=0;
  group.traverseVisible(o=>{
    if(o.name==="Umbrella") umbrellas++;
    if(!o.isMesh) return;
    draws++;
    const g=o.geometry;
    faces+=(g.index?.count ?? g.attributes.position.count)/3;
    g.computeBoundingSphere();
    assert.ok(Number.isFinite(g.boundingSphere.radius));
  });
  assert.ok(umbrellas>0);
  assert.ok(draws<170,draws+" draws");
  assert.ok(faces<=130000,faces+" triangles");
  update(7,false);
  group.traverseVisible(o=>assert.notEqual(o.name,"Umbrella"));
});

test("the skirt covers the legs from either direction throughout a stride", () => {
  for(const person of [mother,pupil]) {
    const skirt = person.children.find(o=>o.isMesh);
    const legs = person.children.filter(o=>o.name==="Thigh");
    for(let i=0;i<24;i++) {
      update(5+i/20,false);
      person.updateWorldMatrix(true,true);
      for(const x of [-.09,.09]) for(const dir of [-1,1]) {
        for(let y=person===mother?.22:.525;y<.89;y+=.06) {
          const eye = person.localToWorld(new T.Vector3(x,y,dir));
          const aim = person.localToWorld(new T.Vector3(x,y,0)).sub(eye).normalize();
          const hits = new T.Raycaster(eye,aim).intersectObjects([skirt,...legs]);
          assert.ok(hits[0]?.object===skirt,person.name+" frame "+i+" at "+[x,y,dir]);
        }
      }
    }
  }
});
