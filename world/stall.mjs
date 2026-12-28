// Extract the existing market in seller-local metres for character fitting.
// Read the scene before static batching so moving parts keep their own pivots.
import {readFileSync,writeFileSync} from "node:fs";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {runInNewContext} from "node:vm";

export function fitting(T){
  const scope={THREE:T,Float32Array};
  for(const name of ["kit","stall"]){
    const src=new URL("../data/reference/explorer/marindi/"+name+".js",import.meta.url);
    runInNewContext(readFileSync(src,"utf8"),scope,{filename:name});
  }
  const kit=scope.MarindiKit(T);
  const stall=scope.MarindiStall({...kit,finish:g=>g,sign:()=>new T.Group()});
  const result=new T.Group();
  result.name="Stall 12";
  result.userData={units:"metres",forward:"+Z",up:"+Y",purpose:"Character fitting",credit:"Solmara Atlas, Apache-2.0"};
  function at(group,x,y,z){
    const point=new T.Vector3(x,y,z);
    const matches=group.children.filter(o=>o.position.distanceTo(point)<.00001);
    if(matches.length!==1)throw Error("Review the stall geometry at "+point.toArray());
    return matches[0];
  }
  function frame(parent,name,x=0,y=0,z=0){
    const g=new T.Group();
    g.name=name;g.position.set(x,y,z);parent.add(g);return g;
  }
  function batch(g){
    const count=g.children.length;
    kit.finish(g);
    const mesh=g.children.at(-1);
    if(!count||!mesh.isMesh||!mesh.geometry.attributes.color)throw Error("Missing geometry for "+g.name);
    g.clear();g.add(mesh);
    mesh.name=g.name+" geometry";
    return g;
  }
  const scale=at(stall,1.412,.877,.72);
  scale.name="Scale";
  const dial=at(scale,0,.244,.144);
  const pivot=frame(dial,"Needle",0,0,.064);
  pivot.attach(at(dial,-.023,.03,.064));
  result.attach(pivot);
  const pan=frame(scale,"Pan",0,.519,0);
  for(const y of [.467,.513,.52])pan.attach(at(scale,0,y,0));
  result.attach(pan);
  for(const [x,tilt,name] of [[-.795,.39,"Beans"],[.762,.318,"Tomatoes"]]){
    const bowl=at(stall,x,.875+.239*Math.sin(tilt),.762);
    bowl.name=name;
    result.attach(batch(bowl));
  }
  result.attach(batch(scale));
  scale.attach(batch(pivot));scale.attach(batch(pan));
  const top=at(stall,0,.829,.455);
  frame(result,"Countertop",0,top.position.y+top.scale.y*.5,.7);
  frame(result,"Seller");
  stall.name="Booth";
  result.add(batch(stall));result.updateMatrixWorld(true);
  return result;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const [library,file]=process.argv.slice(2);
  if(!file?.endsWith(".glb"))throw Error("Supply a local Three.js directory and new .glb filename");
  const load=path=>import(pathToFileURL(resolve(library,path)).href);
  const T=await load("build/three.module.js");
  const {GLTFExporter}=await load("examples/jsm/exporters/GLTFExporter.js");
  const {mergeVertices}=await load("examples/jsm/utils/BufferGeometryUtils.js");
  globalThis.FileReader??=class{
    async readAsArrayBuffer(blob){this.result=await blob.arrayBuffer();this.onloadend()}
  };
  const model=fitting(T);
  model.traverse(o=>{if(o.isMesh)o.geometry=mergeVertices(o.geometry,.00001)});
  const glb=await new GLTFExporter().parseAsync(model,{binary:true,trs:true});
  writeFileSync(file,Buffer.from(glb),{flag:"wx"});
  console.log("Stall 12 fitting geometry",glb.byteLength,"bytes");
}
