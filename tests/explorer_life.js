const {test} = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
globalThis.THREE = vm.runInNewContext(fs.readFileSync(require.resolve("../miniature/vendor/three/three.min.js"),"utf8")+";THREE");
for (const name of ["kit","palm","truck","houses","square","hall","people","stall","vehicles","flock"]) {
  require("../marindi/"+name+".js");
}
for (const name of ["district","navigation","surface","frontage","life"]) require("../explorer/"+name+".js");
const data = explorerDistrict(marindiDistrict);
const surface = explorerSurface(THREE,data);
const nav = explorerNavigation(data,surface,explorerFootprintVisible);
const {group,update} = explorerLife(THREE,MarindiKit(THREE),data,surface,nav);
const state = {mode:"walk",x:0,z:-5,closed:false,wet:false,yaw:0};

test("a visitor finds Stall 12, Elvessa and the separate east-facing ATM", () => {
  update(2,state);
  group.updateMatrixWorld(true);
  assert.ok(group.getObjectByName("Marindi Market Hall"));
  assert.ok(group.getObjectByName("Elvessa Corgan").visible);
  const atm = group.getObjectByName("AT-002");
  const door = nav.doors.find(d=>d.siteId==="AT-002");
  assert.ok(Math.hypot(atm.position.x-door.x,atm.position.z-door.z)<.1);
  const ray = new THREE.Raycaster(new THREE.Vector3(17,1.3,door.z),new THREE.Vector3(-1,0,0));
  const screen = ray.intersectObject(atm)[0];
  assert.ok(screen && screen.point.x>13);
  assert.equal(ray.intersectObject(group)[0].object,screen.object);
  const crowd = group.getObjectByName("Market crowd");
  assert.ok(crowd.visible && crowd.children.length>15);
  update(10,{...state,x:-440,z:-160});
  assert.equal(crowd.visible,false);
});

test("traffic passes the school and bridge, and respects the Island Road closure", () => {
  const vehicles = group.getObjectByName("Road traffic").children;
  for (const closed of [false,true]) {
    let school = false, crossing = false;
    for (let t=0;t<140;t+=1.25) {
      for (const p of [nav.bridge,{x:-390,z:-340}]) {
        update(t,{...state,x:p.x,z:p.z,closed,wet:closed});
        for (const car of vehicles.filter(c=>c.visible)) {
          const {x,y,z} = car.position;
          assert.ok(nav.can(x,z,"drive",closed));
          assert.ok(Math.abs(y-surface.ground(x,z))<.2);
          if (Math.hypot(x+390,z+340)<48) school=true;
          if (Math.hypot(x-nav.bridge.x,z-nav.bridge.z)<38) crossing=true;
        }
      }
    }
    assert.equal(school,true);
    assert.equal(crossing,!closed);
  }
});

test("roadside pedestrians move along a walkable path near Orchard Lane", () => {
  const pedestrians = group.getObjectByName("Foot traffic").children;
  const home = {...state,x:data.home.x,z:data.home.z};
  update(0,home);
  const walker = pedestrians.find(o=>o.visible);
  assert.ok(walker);
  const start = walker.position.clone();
  update(2,home);
  assert.ok(walker.position.distanceTo(start) > 1);
  assert.ok(nav.can(walker.position.x,walker.position.z,"walk"));
  walker.traverse(o=>{if(o.isMesh)assert.equal(o.castShadow,false);});
});

test("the full traffic circuit stays continuous on sloping roads in either bridge state", () => {
  const models = group.getObjectByName("Road traffic").children;
  for (const closed of [false,true]) {
    const last = [];
    let pitched = false;
    for (let t=0;t<=360;t+=.5) {
      update(t,{...state,mode:"fly",height:300,x:0,z:0,closed});
      models.forEach((car,i) => {
        assert.ok(car.visible,car.name);
        if (last[i]) assert.ok(car.position.distanceTo(last[i])<4.6,car.name);
        last[i] = car.position.clone();
        if (Math.abs(car.rotation.x)>.005) pitched=true;
      });
    }
    assert.ok(pitched,"vehicles follow the road grade");
  }
});
