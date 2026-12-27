import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInThisContext} from 'node:vm';
import './scenery.js';
runInThisContext(readFileSync(new URL('../miniature/vendor/three/three.min.js',import.meta.url),'utf8'));
const T=THREE;
function entries(){
  return ['street','district','aerial'].map(lod=>{
    const scene=new T.Group();
    // Offset child with a scaled parent catches lost sockets and pivots.
    const child=new T.Mesh(new T.BoxGeometry(1,2,1),new T.MeshStandardMaterial());
    child.position.set(.5,1,1);
    scene.scale.x=2;
    scene.add(child);
    return {scene,id:'sample',variant:0,lod};
  });
}
function make(){
  const scene=new T.Scene();
  const layer=worldScenery(T,scene,entries());
  return {scene,...layer};
}
test('batch repeated models, preserve authored transform and tint, select one level per instance',()=>{
  const {models,place,update,stats,scene}=make();
  assert.deepEqual(models.sample.max,[2,2,1.5]);
  for(let i=0;i<42;i++)place('sample',i*.05,1,-4,Math.PI/2,2,3,4,{tint:0xffeedd});
  update({x:0,z:0,height:1},0);
  assert.equal(stats.visible,42);assert.equal(stats.triangles,42*12);assert.equal(stats.draws,1);
  const batch=scene.getObjectByProperty('isInstancedMesh',true);
  const matrix=new T.Matrix4(),tint=new T.Color();
  batch.getMatrixAt(0,matrix);batch.getColorAt(0,tint);
  assert.equal(tint.getHex(),0xffeedd);
  assert.ok(new T.Vector3().setFromMatrixPosition(matrix).distanceTo(new T.Vector3(4,4,-6))<1e-4);
  update({x:0,z:0,height:60},2);
  assert.equal(stats.levels.district,42);assert.equal(stats.levels.street,0);
  update({x:0,z:0,height:120},3);
  assert.equal(stats.levels.aerial,42);
  update({x:-1400,z:0,height:10},4);
  assert.equal(stats.visible,0);
  scene.traverseVisible(o=>assert.ok(!o.isInstancedMesh||o.count===0));
  update({x:0,z:0,height:1},5);assert.equal(stats.visible,42);
});
test('limit draw coverage by view and distance and keep placement independent of the frame clock',()=>{
  const {place,update,stats}=make();
  place("sample",0,0,-12,0,1,1,1,{near:5,aerial:10,far:25,sway:.1});
  place("sample",0,0,80,0);
  place("sample",1000,0,0,0);
  const camera=new T.PerspectiveCamera(54,1,.065,2000);
  for(const time of [0,1,45]){
    update({x:0,z:0,height:1},time,camera);
    assert.deepEqual(stats.levels,{street:0,district:0,aerial:1});
  }
  camera.rotation.y=Math.PI;
  update({x:0,z:0,height:1},46,camera);
  assert.equal(stats.levels.district,1);
  assert.equal(stats.placements,3);
  assert.throws(()=>place("sample",0,0,0,0,1,1,1,{variant:2}),/variant/);
  assert.throws(()=>place("sample",0,NaN,0,0),/transform/);
});
test("reject moving parts and missing levels without mutating a reference scene",()=>{
  const e=entries();
  assert.throws(()=>worldScenery(T,new T.Scene(),e.slice(1)),/levels/);
  e[0].scene.children[0].isSkinnedMesh=true;
  assert.throws(()=>worldScenery(T,new T.Scene(),e),/static/);
});

test('scenery loads by opt-in before the first frame and uses the real camera',()=>{
  const read=f=>readFileSync(new URL(f,import.meta.url),'utf8');
  const app=read('app.js'),scene=read('scene.js');
  assert.match(scene,/globalThis\.worldSceneryPack/);
  assert.match(scene,/scenery\?\.update\(p,t,camera,wet/);
  assert.ok(scene.indexOf('worldStreets(ctx)')<scene.indexOf('worldGroves(ctx)'));
  assert.ok(scene.indexOf('worldHomes(ctx)')>scene.indexOf('worldGroves(ctx)'));
  assert.match(app,/scenery:world.scenery/);
  assert.doesNotMatch(read("index.html"),/id="sceneryFile"/);
});
