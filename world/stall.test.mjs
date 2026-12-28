import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {fitting} from "./stall.mjs";
const T=runInThisContext(readFileSync(new URL("../miniature/vendor/three/three.min.js",import.meta.url),"utf8")+"\nTHREE");

test("the fitting model keeps the real counter, the bowls and the moving scale in seller coordinates",()=>{
  const rig=fitting(T);
  const position=name=>rig.getObjectByName(name).getWorldPosition(new T.Vector3());
  const close=(a,b)=>assert.ok(a.distanceTo(new T.Vector3(...b))<.0001,JSON.stringify(a));
  close(position("Seller"),[0,0,0]);
  close(position("Pan"),[1.412,1.396,.72]);
  close(position("Beans"),[-.795,.875+.239*Math.sin(.39),.762]);
  close(position("Countertop"),[0,.87,.7]);
  const pan=rig.getObjectByName("Pan"),needle=rig.getObjectByName("Needle");
  assert.ok(pan.parent===needle.parent && needle.parent.name==="Scale");
  assert.ok(needle.children[0].isMesh);
  const box=new T.Box3().setFromObject(pan);
  assert.ok(box.max.y>1.405&&box.max.y<1.413);
  const y=position("Needle").y;
  needle.rotation.z+=.2;
  assert.equal(position("Needle").y,y);
  const verts=[];
  rig.traverse(o=>{if(o.isMesh)verts.push(o.geometry.attributes.position.count)});
  assert.equal(verts.length,6);
  assert.ok(verts.every(n=>n>0));
});
