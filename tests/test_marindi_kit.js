const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const vm = require("node:vm");
const T = vm.runInNewContext(fs.readFileSync(require.resolve("../miniature/vendor/three/three.min.js"),"utf8")+";THREE");
require("../marindi/kit.js");
const kit = MarindiKit(T);

test("batching keeps transformed pieces, colours, labels and moving joints intact",()=>{
  const root = new T.Group(), part = new T.Group();
  root.position.set(13,0,9);
  root.rotation.y=.72;
  part.position.set(2,1,-1);
  part.rotation.z=.4;
  root.add(part);
  kit.box(part,"#994422",1,2,3,1,2,1);
  kit.beam(part,"#114455",[1,0,0],[2,1,3],.1);
  const label=kit.sign(part,"Marindi",0,3,.6,1,.5);
  const before = new T.Box3().setFromObject(root,true);
  kit.finish(root);
  const after = new T.Box3().setFromObject(root,true);
  assert.ok(after.min.distanceTo(before.min)<.00001);
  assert.ok(after.max.distanceTo(before.max)<.00001);
  const meshes=[];
  root.traverse(m=>{if(m.isMesh)meshes.push(m)});
  assert.equal(meshes.length,2);
  assert.ok(meshes.includes(label));
  const batch=meshes.find(m=>m!==label);
  assert.equal(batch.geometry.attributes.position.count,72);
  assert.equal(batch.geometry.attributes.color.count,72);
  assert.ok(batch.castShadow && batch.receiveShadow);
});

test("construction and animation can share the same random seed",()=>{
  const a=kit.random(123), b=kit.random(123);
  for(let i=0;i<100;i++) assert.equal(a(),b());
});
