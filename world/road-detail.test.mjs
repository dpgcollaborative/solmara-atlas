import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source} from "./export.mjs";
import {adapt} from "./region-pack.mjs";
import "../marindi/kit.js";
import "./stream.js";
import "./road-detail.js";

const read=path=>readFileSync(new URL(path,import.meta.url),"utf8");
const T=runInThisContext(read("../miniature/vendor/three/three.min.js")+"\nTHREE");
const kit=MarindiKit(T);
const view="../data/reference/explorer/";
const region=process.env.MARINDI_REGION;
const plan=worldPlan(source(region?readFileSync(region,"utf8"):read(view+"district.js")));
const text=read(view+"surface.js");
runInThisContext(region?adapt("surface.js",text):text);
const surface=explorerSurface(T,plan.data);
if(region)worldSurfaceBatches(T,surface.group);

// Two coloured half bays and a darker piece at each joint. The edge model
// also has a vertical face. The same geometry is reused across the G2 tiles.
function asset(depth,height,colours){
  const pos=[],rgb=[],index=[];
  function quad(points,color){
    const base=pos.length/3;
    for(const point of points){pos.push(...point);rgb.push(...color)}
    index.push(base,base+1,base+2,base+2,base+1,base+3);
  }
  for(const [x,u,c] of [[-1.8,-.012,colours[0]],[-.012,.012,[.02,.02,.02]],[.012,1.8,colours[1]]]){
    quad([[x,height,-depth],[u,height,-depth],[x,height,depth],[u,height,depth]],c);
    quad([[x,height,depth],[u,height,depth],[x,0,depth],[u,0,depth]],c);
  }
  const geometry=new T.BufferGeometry();
  geometry.setAttribute("position",new T.Float32BufferAttribute(pos,3));
  geometry.setAttribute("color",new T.Float32BufferAttribute(rgb,3));
  geometry.setIndex(index);
  return {variants:[{street:{parts:[{geometry,matrix:new T.Matrix4()}]}}]};
}
const footway=asset(1.5,.09,[[.8,.1,.1],[.1,.8,.1]]);
const kerb=asset(.09,.18,[[.1,.1,.8],[.8,.8,.1]]);
const models={"land-footway":footway,"land-kerb":kerb};
const find=name=>surface.group.children.filter(m=>m.name===name||m.name.startsWith(name+" "));
test("missing stone keeps both original finishes",()=>{
  const meshes=[...find("Paving"),...find("Kerbs")];
  const before=meshes.map(m=>m.material.map);
  worldRoadDetail({T,kit,surface,models:{"land-footway":footway}});
  meshes.forEach((m,i)=>assert.equal(m.material.map,before[i]));
});

test("sample the actual bay and kerb colours without adding draws, altering the road or closing gaps",()=>{
  const before=surface.group.children.map(o=>({o,g:o.geometry,mat:o.material,map:o.material?.map,
    positions:o.geometry?.attributes.position,index:o.geometry?.index}));
  const {stats}=worldRoadDetail({T,kit,surface,models});
  const paving=find("Paving"),walls=find("Kerbs");
  assert.ok(stats.slabs>100 && stats.kerbs===2*stats.slabs);
  assert.equal(surface.group.children.length,before.length);
  for(const [i,{o,g,mat,map,positions,index}] of before.entries()){
    assert.equal(surface.group.children[i],o);
    assert.equal(o.geometry,g);
    assert.equal(g?.attributes.position,positions);
    assert.equal(g?.index,index);
    if(paving.includes(o)||walls.includes(o))continue;
    assert.equal(o.material,mat);assert.equal(o.material?.map,map);
  }
  const deck=paving[0].material,face=walls[0].material;
  assert.ok(paving.every(m=>m.material===deck)&&walls.every(m=>m.material===face));
  function pixel(m,u,v){
    const {width,height,data}=m.map.image;
    const i=4*(Math.floor(u*width)+width*Math.floor(v*height));
    return data.slice(i,i+3);
  }
  for(const mat of [deck,face]){
    assert.equal(mat.map,mat.bumpMap);
    assert.equal(mat.map.colorSpace,T.SRGBColorSpace);
    assert.ok(mat.map.image.data.every((v,i)=>i%4!==3 || v===255));
    assert.ok(Math.max(...pixel(mat,.5,.5))<100);
  }
  assert.ok(pixel(deck,.5,.25)[0]>160 && pixel(deck,.5,.75)[1]>160);
  assert.ok(pixel(deck,.05,.25)[2]>160 && pixel(face,.5,.25)[2]>160);
  // Face courses turn down both sides. Longitudinal joints stay in phase
  // with the cap, including across splits in the renderer's spatial index.
  const top=paving[0].geometry.attributes.uv,side=walls[0].geometry.attributes.uv;
  for(let i=0;i<top.count;i+=4){
    for(const j of [0,2])for(const offset of [0,4]){
      assert.equal(top.getY(i+j),side.getY(i*2+j+offset));
    }
  }
});
