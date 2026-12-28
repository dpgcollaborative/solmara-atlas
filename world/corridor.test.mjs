import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source} from "./export.mjs";
import {adapt} from "./region-pack.mjs";
import "./corridor.js";

const view="data/reference/explorer/";
for(const path of ["miniature/vendor/three/three.min",...["kit","people","vehicles","flight"].map(s=>view+"marindi/"+s),
  view+"navigation",view+"surface","orchard/route","orchard/walk","orchard/houses","orchard/life","orchard/gardens",
  "orchard/street","orchard/public","world/mobility","world/travel","world/scene","world/landscape","world/verges","world/hospital"]){
  const text=readFileSync(new URL("../"+path+".js",import.meta.url),"utf8");
  runInThisContext(path===view+"surface"?adapt("surface.js",text):text,{filename:path});
}
const T=THREE,kit=MarindiKit(T),scenario=process.env.MARINDI_REGION;
const classic=worldPlan(source());
const fixture=[
  {name:"Island Road",width:9,kind:"alignment",points:[[600,506.12],[581.98,490.92],[290.99,245.46]]},
  {name:"Island Road",width:9,kind:"alignment",points:[[1625,1370.74],[1454.96,1227.31],[1163.96,981.85],[872.97,736.39],[600,506.12]]},
  {name:"Hospital Road",width:6,kind:"street",points:[[-99.38,-762.43],[19.19,-773.96],[185.19,-790.09],[356.85,-797.78],
    [407.37,-800.04],[483.99,-816.63],[557.32,-818.85],[573.04,-821.9],[616.02,-830.24],[619.06,-830.83],[722.59,-850.92]]}
];
const plan=scenario?worldPlan(source(readFileSync(scenario,"utf8"))):{
  data:{region:{half:1500},roads:fixture},orchard:classic.orchard
};
const {data}=plan;
const surface=scenario?explorerSurface(T,data):{ground:(x,z)=>x*.012-z*.009,water:()=>false};
const {local,residents}=worldOrchard(T,kit,plan.orchard);
const nav=scenario?worldMobility(data,surface,local):{
  roads:fixture.map(r=>({...r,path:explorerPath(r.points)})),free:()=>true
};
if(scenario){
  nav.obstacles.push(...worldHospital(T,kit,plan,surface).obstacles);
  nav.obstacles.push(...worldLandscape(T,kit,data,surface,plan.tiles,plan.mounts).trunks);
  nav.obstacles.push(...worldVerges(T,kit,plan,surface,nav).obstacles);
  nav.obstacles.push(...plan.mounts.map(p=>({...p,radius:1.55})));
}
const {group,update}=worldCorridor(T,kit,plan,surface,nav,residents.group);
const viewAt=(x,z)=>({x,z,mode:"fly",height:28});
const roads=fixture.map(r=>({...r,line:explorerPath(r.points)}));
const kinds=()=>new Set(group.children.filter(o=>o.visible).map(o=>o.name));
function stats(){
  let draws=0;
  group.traverseVisible(o=>{if(o.isMesh){draws++;assert.ok(!o.castShadow)}});
  return draws;
}

test("outer traffic leaves the classic district and market scene alone",()=>{
  assert.equal(worldCorridor(T,kit,classic,surface,nav).group.children.length,0);
  update(15,viewAt(0,0),false);
  assert.equal(stats(),0);
  assert.notEqual(group.getObjectByName("Courier"),residents.group.getObjectByName("Courier"));
  for(const name of ["bus","van","Courier","Walker"])assert.ok(group.getObjectByName(name),name);
  assert.ok(group.getObjectByName("bus").children.some(c=>c.material?.transparent && c.geometry.attributes.color?.itemSize===4));
});

test("road and pavement traffic stays continuous, clear and local across a full cycle",t=>{
  for(const [x,z,name,width] of [[935,789,"Island Road",9],[503,-817,"Hospital Road",6]]){
    const player=viewAt(x,z),seen=new Set(),prior=new Map();
    const pavement=surface.group?.getObjectByName("Paving");
    let draws=0,samples=0;
    for(let i=0;i<1650;i++){
      update(i/10,player,i>=700);
      draws=Math.max(draws,stats());
      for(const actor of group.children){
        if(!actor.visible){prior.delete(actor);continue}
        const p=actor.position,walk=actor.name==="Walker";
        if(prior.has(actor))assert.ok(prior.get(actor).distanceTo(p)<(walk?.18:1.5),actor.name+" jumped");
        prior.set(actor,p.clone());
        seen.add(actor.name);
        const near=Math.min(...roads.filter(r=>r.name===name).map(r=>r.line.nearest(p.x,p.z).distance));
        assert.ok(walk?near>width/2+.24&&near<width/2+1.4:near<width/2-.65);
        assert.ok(nav.free(p.x,p.z,walk?"walk":"drive"));
        if(name==="Island Road")assert.ok(p.x>550);
        if(walk && pavement && i%200===0){
          const hit=new T.Raycaster(p.clone().add(new T.Vector3(0,1,0)),new T.Vector3(0,-1,0),0,1.08).intersectObject(pavement);
          assert.ok(hit.length && Math.abs(hit[0].distance-1)<.06,"Missing paving at "+p.toArray());
          samples++;
        }
      }
    }
    t.diagnostic(JSON.stringify({name,draws,seen:[...seen],samples}));
    assert.ok(draws<=65 && seen.has("Walker") && seen.has("van"));
    if(width===9)assert.ok(seen.has("bus"));
    if(scenario)assert.ok(samples>8);
  }
});

test("a player sharing the lane cannot be driven through",()=>{
  update(4,viewAt(934,790),false);
  const model=group.children.find(c=>c.visible&&c.name!=="Walker");
  assert.ok(model);
  update(4,{...model.position,mode:"drive",height:1.62},false);
  assert.equal(model.visible,false);
});

if(scenario)test("every walk has support from a rendered slab throughout both legs",t=>{
  const pavement=surface.group.getObjectByName("Paving"),seen=new Set();
  const down=new T.Vector3(0,-1,0),ray=new T.Raycaster(new T.Vector3(),down,0,1.08);
  let samples=0;
  for(let i=0;i<180;i+=4){
    for(const [x,z] of [[621,523],[723,610],[818,690],[925,780],[1025,865],[1140,962],
      [1253,1057],[1395,1177],[335,-799],[452,-814],[564,-817],[669,-841]]){
      update(i,viewAt(x,z),false);
      for(const actor of group.children){
        if(!actor.visible||actor.name!=="Walker")continue;
        const p=actor.position;
        seen.add(actor);
        assert.ok(nav.free(p.x,p.z,"walk"));
        ray.ray.origin.set(p.x,p.y+1,p.z);
        const hit=ray.intersectObject(pavement);
        assert.ok(hit.length && Math.abs(hit[0].distance-1)<.06,"Missing paving at "+p.toArray());
        samples++;
      }
    }
  }
  assert.equal(seen.size,group.children.filter(c=>c.name==="Walker").length);
  t.diagnostic(samples+" pavement contacts");
});

if(scenario)test("the bus passes in the opposite lane and both guided journeys stay clear",()=>{
  const travel=worldTravel(plan,nav,surface);
  for(const name of ["valley","hospital"]){
    const trip=travel.tour(name),seen=new Set();
    for(let t=0;t<trip.duration;t+=.1){
      const p=trip.at(t);
      update(t,p,false);
      for(const type of kinds())seen.add(type);
      for(const actor of group.children){
        if(!actor.visible)continue;
        const dx=p.x-actor.position.x,dz=p.z-actor.position.z;
        const gap=Math.hypot(dx,dz);
        if(gap<8 && actor.name!=="Walker"){
          const a=actor.rotation.y;
          const side=Math.abs(dx*Math.cos(a)-dz*Math.sin(a));
          assert.ok(side>(name==="valley"?2.45:1.43),name+" "+actor.name+" at "+t);
          const body=actor.children.find(c=>c.isMesh && c.material.isMeshStandardMaterial);
          if(body)assert.equal(body.material.opacity,1,actor.name+" on "+name+" at "+t);
        }
      }
    }
    assert.ok(seen.has("Walker")&&seen.has("van"));
    if(name==="valley")assert.ok(seen.has("bus"));
  }
});

test("a replacement delivery body shares road fades without changing another vehicle's paint",()=>{
  const outer=worldCorridor(T,kit,plan,surface,nav,residents.group);
  const paint=new T.MeshBasicMaterial({color:"#f00"}),bodies=[];
  outer.installFreight(host=>{
    assert.equal(host.name,"van");
    const body=new T.Mesh(new T.BoxGeometry(1,1,1),paint);
    host.add(body);
    bodies.push(body);
    return body;
  });
  assert.equal(bodies.length,3);
  assert.notEqual(bodies[0].material,bodies[1].material);
  assert.notEqual(bodies[0].material,paint);
  assert.equal(paint.opacity,1);
});
