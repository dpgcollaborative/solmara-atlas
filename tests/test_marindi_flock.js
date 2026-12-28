const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const vm = require("node:vm");
globalThis.THREE = vm.runInNewContext(fs.readFileSync(require.resolve("../miniature/vendor/three/three.min.js"),"utf8")+";THREE");
require("../marindi/kit.js");
require("../marindi/flight.js");
test("the birds flap and glide above the rooftops, staying clear of the flight",()=>{
  require("../marindi/flock.js");
  const flock=MarindiFlock(MarindiKit(THREE));
  const flight=MarindiFlight(),camera=new THREE.Vector3();
  assert.ok(flock.group.children.length>=5);
  for(let n=0;n<43*30;n++){
    const t=n/30;
    camera.fromArray(flight.at(t).eye);
    flock.update(t);
    for(const bird of flock.group.children){
      assert.ok(bird.position.y>=15);
      assert.ok(bird.position.distanceTo(camera)>5);
    }
  }
  flock.update(21);
  const a=new THREE.Box3().setFromObject(flock.group.children[0],true);
  flock.update(21.14);
  const b=new THREE.Box3().setFromObject(flock.group.children[0],true);
  assert.notEqual(a.max.y-a.min.y,b.max.y-b.min.y);
  flock.update(21);
  assert.ok(a.equals(new THREE.Box3().setFromObject(flock.group.children[0],true)));
});
