const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const vm = require("node:vm");
globalThis.THREE = vm.runInNewContext(fs.readFileSync(require.resolve("../miniature/vendor/three/three.min.js"),"utf8")+";THREE");
for (const name of ["kit","square","flight","palm","houses","truck"]) require("../marindi/"+name+".js");
test("the approach meets a perimeter street and the camera looks through to the entrance",()=>{
  const {group}=MarindiSquare(MarindiKit(THREE));
  const road=group.getObjectByName("Market perimeter");
  assert.ok(road);
  group.updateMatrixWorld(true);
  const ray=new THREE.Raycaster();
  ray.set(new THREE.Vector3(-39.7,1,69),new THREE.Vector3(0,-1,0));
  assert.ok(ray.intersectObject(road).length);
  const flight=MarindiFlight();
  for(let i=190;i<=280;i++){
    const {eye,look}=flight.at(i/10);
    const origin=new THREE.Vector3(...eye);
    const direction=new THREE.Vector3(...look).sub(origin);
    ray.far=direction.length();
    ray.set(origin,direction.normalize());
    assert.equal(ray.intersectObject(group).length,0,"camera occlusion at "+i/10);
  }
});
