import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source} from "./export.mjs";
import "../data/reference/explorer/marindi/kit.js";
import "../data/reference/explorer/frontage.js";
import "./stream.js";
import "./architecture.js";
import "./scene.js";
const T=runInThisContext(readFileSync(new URL("../miniature/vendor/three/three.min.js",import.meta.url),"utf8")+"\nTHREE");
test("a map jump evicts old detail immediately, always builds nearest first and drops obsolete work",()=>{
  const levels=new Map(),history=[],tiles=worldTiles([],{half:1500});
  const update=worldStream(tiles,(item,level)=>{history.push(item.id);levels.set(item.id,level)});
  let status=update(62,62,2);
  assert.equal(history[0],"0_0");
  assert.ok(history.length<=3&&status.pending>0);
  assert.equal(levels.get("0_0"),2);
  history.length=0;
  status=update(1440,-1435,5);
  assert.equal(levels.get("0_0"),0);
  assert.equal(levels.get("11_-12"),2);
  assert.ok(history.length<=6);
  for(let i=0;i<100&&status.pending;i++)status=update(1440,-1435,5);
  assert.equal(status.pending,0);
  assert.ok(status.resident<=48);
  for(const [id,v] of levels)if(v>0)assert.ok(Number(id.split("_")[0])>7);
  history.length=0;
  update(1439,-1436,5);
  assert.equal(history.length,0);
  assert.equal(update(0,0,750).resident,0);
});
test("tile-edge hysteresis keeps live joinery stable during a turn",()=>{
  const levels=[];
  const update=worldStream([{x:62.5,z:62.5,size:125}],(_,l)=>levels.push(l));
  for(const x of [190,201,192,209,211,217,208,200,195,520])update(x,60,1.65);
  assert.deepEqual(levels,[2,1,2,0]);
});
test("travel leaves neither missing roofs nor retained street geometry",()=>{
  const raw=source(readFileSync(new URL("../data/reference/explorer/district.js",import.meta.url),"utf8"));
  const plan=worldPlan({...raw,region:{half:1500,halo:125}});
  const model=worldArchitecture(T,MarindiKit(T),plan.data,{ground:()=>0},plan.tiles);
  const {group,stats}=model;
  const proxy=group.children.find(n=>n.name==="Skyline -4_-2");
  assert.ok(proxy?.visible);
  assert.ok(proxy.geometry.attributes.finishId.array.some(f=>f===7),"Aerial walls retain a pattern of windows");
  assert.ok(proxy.castShadow,"Visible low roofs cast ground shadows");
  const initial=stats.triangles;
  for(let i=0;i<40;i++)model.update(-450,-168,1.63);
  assert.equal(stats.pending,0);
  assert.ok(stats.resident>0&&stats.resident<=48);
  assert.ok(stats.nearTiles>0);
  assert.ok(!proxy.visible);
  let disposed=0;
  const loaded=group.children.filter(m=>m.name.startsWith("Buildings ")||m.name.startsWith("Joinery "));
  for(const m of loaded)m.geometry.addEventListener("dispose",()=>disposed++);
  model.update(1430,-1430,1.6);
  assert.equal(disposed,loaded.length);
  assert.equal(stats.resident,0);
  assert.ok(proxy.visible);
  assert.equal(stats.nearTiles,0);
  assert.equal(stats.triangles,initial);
  model.dispose();
  assert.equal(stats.triangles,0);
  assert.equal(stats.draws,0);
  assert.equal(group.children.length,0);
});
test("terrain batches keep the source mesh exactly and let the camera cull distant cells",()=>{
  const g=new T.PlaneGeometry(2000,2000,80,80).rotateX(-Math.PI/2);
  const group=new T.Group(),material=new T.MeshStandardMaterial(),plane=new T.Mesh(g,material);
  plane.name="Marindi valley";
  plane.receiveShadow=true;
  group.add(plane);
  worldSurfaceBatches(T,group);
  const camera=new T.PerspectiveCamera(54,1.5,.1,5000);
  camera.position.set(0,20,0);
  camera.lookAt(0,12,-100);
  camera.updateMatrixWorld();
  const view=new T.Frustum().setFromProjectionMatrix(camera.projectionMatrix.clone().multiply(camera.matrixWorldInverse));
  const result=[];
  let visible=0;
  assert.ok(group.children.length>1);
  for(const m of group.children){
    assert.equal(m.material,material);
    assert.equal(m.geometry.attributes.position,g.attributes.position);
    assert.equal(m.receiveShadow,true);
    const index=m.geometry.index.array;
    if(view.intersectsObject(m))visible+=index.length;
    const v=new T.Vector3();
    for(let i=0;i<index.length;i+=3){
      for(let j=0;j<3;j++){
        v.fromBufferAttribute(g.attributes.position,index[i+j]);
        assert.ok(m.geometry.boundingBox.containsPoint(v));
      }
      result.push(index.slice(i,i+3).join(","));
    }
  }
  assert.ok(visible>0&&visible<.56*g.index.count);
  const expected=[];
  for(let i=0;i<g.index.count;i+=3)expected.push(g.index.array.slice(i,i+3).join(","));
  assert.deepEqual(result.sort(),expected.sort());
});
test("the same roof identifies the same registered address above, on foot and after eviction",()=>{
  const raw=source(readFileSync(new URL("../data/reference/explorer/district.js",import.meta.url),"utf8"));
  const plan=worldPlan({...raw,region:{half:1500,halo:125}});
  const model=worldArchitecture(T,MarindiKit(T),plan.data,{ground:()=>0},plan.tiles);
  const land=new T.Group();
  const select=worldRoofPicker(plan,model.group,new T.Group(),new T.Group(),new T.Group(),land);
  const d=plan.search("49 Lime Way")[0],ring=d.building.ring;
  const center=k=>ring.reduce((s,p)=>s+p[k]/ring.length,0);
  const x=center(0),z=center(1);
  model.group.updateMatrixWorld(true);
  const ray=new T.Raycaster(new T.Vector3(x,350,z),new T.Vector3(0,-1,0));
  assert.equal(select(ray)?.door,d);
  for(let i=0;i<32;i++)model.update(x,z,1.66);
  assert.equal(select(ray)?.door,d);
  model.update(-1300,1230,20);
  assert.equal(select(ray)?.door,d);
  // A hill closer to the camera must occlude the selected building.
  const hill=new T.Mesh(new T.BoxGeometry(15,9,15));
  hill.position.set(x,55,z);hill.updateMatrixWorld();
  land.add(hill);
  assert.equal(select(ray),null);
  model.dispose();
});
