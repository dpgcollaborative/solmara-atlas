const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const vm = require("node:vm");
globalThis.THREE = vm.runInNewContext(fs.readFileSync(require.resolve("../miniature/vendor/three/three.min.js"),"utf8")+";THREE");
require("../marindi/kit.js");
require("../marindi/flight.js");
test("cloud volumes fill both sides of the opening without enveloping the camera",()=>{
  require("../marindi/clouds.js");
  const clouds=MarindiClouds(MarindiKit(THREE));
  const eye=new THREE.Vector3(...MarindiFlight().at(0).eye);
  const boxes=clouds.children.map(o=>new THREE.Box3().setFromObject(o));
  assert.ok(boxes.length>=5);
  assert.ok(boxes.every(b=>!b.containsPoint(eye)&&b.min.y>130));
  assert.ok(boxes.some(b=>b.min.x<eye.x)&&boxes.some(b=>b.max.x>eye.x));
  assert.equal(new Set(clouds.children.map(o=>o.material)).size,1);
});
