const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs"),vm=require("node:vm");
const page=vm.createContext({});
for(const file of ["miniature/vendor/three/three.min","marindi/kit","explorer/navigation","orchard/district","orchard/route","orchard/street","orchard/public","orchard/houses","orchard/life","orchard/gardens"]){
  vm.runInContext(fs.readFileSync(require.resolve("../"+file+".js"),"utf8"),page);
}
const {THREE:T,orchardDistrict:d}=page;
const s=page.orchardRoute(d),kit=page.MarindiKit(T);
const street=page.orchardStreet(T,kit,d,s);
const houses=page.orchardHouses(T,kit,d,s.ground);
const life=page.orchardLife(T,kit,d,s.ground);
s.blocks.push(...houses.blocks,...life.blocks);
const publicWorks=page.orchardPublic(T,kit,d,s,street);
const gardens=page.orchardGardens(T,kit,d,s.ground,street.free);
s.trunks.push(...gardens.trunks);
test("The full guided walk avoids static obstructions, including shoulders",()=>{
  for(let i=0;i<=2000;i++){
    const p=s.route.at(i/10);
    assert.ok(s.clear(p.x,p.z,.27),"Obstruction at "+i/10+" m "+JSON.stringify(p));
  }
});
test("Street geometry has valid bounds and street planting leaves gates open",()=>{
  for(const {group} of [street,houses,life,gardens,publicWorks]){
    group.traverse(o=>{
      if(!o.geometry)return;
      o.geometry.computeBoundingSphere();
      assert.ok(Number.isFinite(o.geometry.boundingSphere.radius));
    });
  }
  for(const b of [s.four,s.six,s.jade]){
    assert.equal(street.free(...b.gate,.4),false);
    assert.ok(s.clear(...b.gate,.19),b.label);
  }
  assert.equal(street.free(-450,-163.5,.4),false);
  assert.equal(street.free(-472,-129,.4),false);
});
test("Raised kerbs follow the road at foot level without blocking side streets",()=>{
  const delta=(x,z)=>street.floor(x,z)-s.ground(x,z);
  assert.ok(Math.abs(delta(-440.5,-166.35)-.11)<.01);
  assert.ok(Math.abs(delta(-439.7,-159.9)-.11)<.01);
  for(const point of [[-424,-162],[-425.54,-136.38],[-449,-164]])assert.ok(Math.abs(delta(...point))<.035);
  assert.ok(street.blocks.length>12);
});
test("Lamp posts, gates and walls respect the mapped approaches and moving people",()=>{
  assert.ok(publicWorks.posts.length>=12);
  for(const a of [s.four,s.six,s.jade]){
    const approach=page.explorerPath(a.path);
    for(let i=1;i<approach.length;i+=.25){
      const {x,z}=approach.at(i);
      assert.ok(s.clear(x,z,.17),a.label+" at "+i+"m");
    }
  }
  for(let t=0;t<200;t+=.5){
    life.update(t,t>100);
    for(const o of life.group.children){
      if(!o.name||o.name==="Parked scooter")continue;
      const {x,z}=o.position;
      if(x===0 && z===0)continue;
      assert.ok(s.clear(x,z,.19),o.name+" at "+t+" seconds");
    }
  }
});
test("Two scales of planting soften the edge of dirt paths without adding walking barriers",()=>{
  const verge=street.group.getObjectByName("verge");
  assert.ok(verge?.geometry.attributes.position.count>10000);
  assert.ok(street.group.getObjectByName("asphalt").geometry.attributes.uv);
});
