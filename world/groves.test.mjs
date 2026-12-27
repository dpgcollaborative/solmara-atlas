import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source,checkCurrent} from "./export.mjs";
import {adapt,verifyRegion} from "./region-pack.mjs";
import "./landscape.js";
import "./mobility.js";
import "./travel.js";
import "./groves.js";

const region=process.env.MARINDI_REGION;
const read=name=>readFileSync(new URL("../"+name,import.meta.url),"utf8");
for(const name of ["miniature/vendor/three/three.min.js","marindi/kit.js","explorer/navigation.js",
    "data/reference/explorer/surface.js","orchard/route.js","orchard/walk.js","marindi/flight.js"]){
  const code=read(name);
  runInThisContext(region?adapt(name.split("/").at(-1),code):code,{filename:name});
}
const raw=region?verifyRegion(source(readFileSync(region,"utf8")),checkCurrent()):source(read("data/reference/explorer/district.js"));
const plan=worldPlan(raw),{data,half}=plan,T=THREE,kit=MarindiKit(T);
const surface=explorerSurface(T,data),green=worldLandscape(T,kit,data,surface,plan.tiles,plan.mounts);
// Model bounds are the only asset input to the planner. Exercise off-centre
// crowns, a partly buried skirt and varied patch sizes without requiring GLBs.
const box=(x,y,z=x)=>({min:[-x,-.05,-z],max:[x,y,z]});
const models={
  "land-fan-palm":{min:[-1.6,0,-1.7],max:[2.5,9,1.9]},
  "land-banana-mat":box(1.7,3.8),"land-woodland-crown":box(3.1,10),
  "land-river-grove":box(2.9,8),"land-wet-sedge":box(.75,.85,.39),
  "land-dry-grass":box(.39,.69),"land-bean-rows":box(.36,.6,1.02),
  "land-rock-outcrop":box(2.9,3.8,1.7)
};
for(const m of Object.values(models)){
  m.variants=[{...m},{min:m.min,max:m.max.map(n=>n*1.25)},{min:m.min,max:m.max.map(n=>n*.72)}];
}
function layout(assets=models,spans=[]){
  const nav=worldMobility(data,surface),travel=worldTravel(plan,nav,surface),plants=[];
  nav.obstacles.push(...green.trunks,...plan.mounts.map(m=>({...m,radius:1.55})));
  const initial=nav.obstacles.length;
  const place=(id,x,y,z,yaw,sx,sy,sz,opts)=>plants.push({id,x,y,z,yaw,sx,sy,sz,opts});
  const {stats}=worldGroves({kit,plan,surface,green,nav,travel,place,models:assets,verge:{spans}});
  return {plants,stats,nav,travel,roots:nav.obstacles.slice(initial)};
}
const {plants,stats,nav,travel,roots}=layout();

test("the bed index includes gardens and flowering verges across the streaming boundary",()=>{
  const {beds}=green.planting;
  assert.ok(beds.length>=green.stats.gardens);
  if(region)assert.ok(beds.length>green.stats.gardens);
  for(const spot of [travel.stops.harvest,travel.stops.grove]){
    green.update(spot.x,spot.z,1.6,0,false);
    for(const mesh of green.group.children)if(["garden","heliconia"].includes(mesh.name)){
      const m=new T.Matrix4(),point=new T.Vector3(),scale=new T.Vector3();
      mesh.getMatrixAt(0,m);
      point.setFromMatrixPosition(m);scale.setFromMatrixScale(m);
      assert.ok(beds.some(({x,z,radius})=>Math.hypot(x-point.x,z-point.z,radius-1.55*scale.y)<.001));
    }
  }
});

test("the harvest field has shallow earth rows and close leaves that retire in flight",()=>{
  const {x,z}=travel.stops.harvest;
  const plot=[...green.planting.plots()].find(p=>Math.hypot(x-p.x,z-p.z)<12);
  assert.ok(plot);
  function inspect(height){
    green.update(x,z,height,1,false);
    let soil=0,shoots=0,triangles=0,top=-Infinity;
    for(const mesh of green.group.children)if(mesh.name==="Vegetable plots"){
      const {position:p,color:c}=mesh.geometry.attributes;
      triangles+=mesh.geometry.index.count/3;
      for(let i=0;i<p.count;i++){
        const a=p.getX(i)-plot.x,b=p.getZ(i)-plot.z;
        if(Math.abs(a*plot.c-b*plot.s)>plot.w/2+.01||Math.abs(a*plot.s+b*plot.c)>plot.d/2+.01)continue;
        if(c.getY(i)>c.getX(i)){shoots++;continue}
        const h=p.getY(i)-green.planting.ground(p.getX(i),p.getZ(i));
        assert.ok(h>-.07&&h<.14,"Tall or detached ridge");
        top=Math.max(h,top);
        soil++;
      }
    }
    return {soil,shoots,triangles,top};
  }
  const close=inspect(1.46),far=inspect(255);
  assert.ok(close.soil>1300&&close.shoots>300&&close.top>.085,JSON.stringify(close));
  assert.equal(far.shoots,0);
  assert.ok(far.soil>60&&far.soil<close.soil/3&&far.triangles<close.triangles);
  assert.deepEqual(inspect(1.46),close);
});

test("the G2 planting plan covers gardens, working plots, woodland and both banks",t=>{
  assert.equal(plan.doors.length,region?8449:1050);
  t.diagnostic(JSON.stringify({stats,roots:roots.length}));
  const byKind=Object.groupBy(plants,p=>p.id);
  for(const id of Object.keys(models)){
    assert.ok(byKind[id]?.length>0,id);
    assert.equal(stats[id],byKind[id].length);
    assert.ok(new Set(byKind[id].map(p=>p.opts.variant)).size>1,id);
  }
  assert.ok(plants.length>(region?6000:500));
  assert.ok(roots.length>(region?1000:85));
  const wards=new Set(plants.map(({x,z})=>Math.floor((x+half)/1000)+"/"+Math.floor((z+half)/1000)));
  assert.equal(wards.size,region?9:1);
  for(const b of data.bridges){
    for(const side of [-1,1])assert.ok(byKind["land-wet-sedge"].some(({x,z})=>
      (z-b.z)*side>0&&Math.hypot(x-b.x,z-b.z)<63),b.name);
  }
  const plots=[...green.planting.plots()];
  assert.equal(plots.length,green.stats.fields);
  for(const p of byKind["land-bean-rows"]){
    const near=plots.filter(q=>Math.hypot(q.x-p.x,q.z-p.z)<14);
    assert.ok(near.length);
    for(const q of near){
      const u=(p.x-q.x)*q.c-(p.z-q.z)*q.s,v=(p.x-q.x)*q.s+(p.z-q.z)*q.c;
      assert.ok(Math.abs(u)>q.w/2+.36||Math.abs(v)>q.d/2+1.02,"Double furrow surface");
    }
    const base=p.y+models[p.id].variants[p.opts.variant].min[1]*p.sy;
    for(const u of [-.36,.36])for(const v of [-1.02,1.02]){
      const x=p.x+u*Math.cos(p.yaw)+v*Math.sin(p.yaw),z=p.z+v*Math.cos(p.yaw)-u*Math.sin(p.yaw);
      assert.ok(base<=green.planting.ground(x,z),"Floating furrow edge");
    }
  }
  for(const p of byKind["land-river-grove"])assert.ok(surface.sampleBank(p.x,p.z)<45);
  for(const [name,id] of [["grove","land-wet-sedge"],["harvest","land-bean-rows"]]){
    assert.equal(plan.bookmark("#"+name,travel.stops).id,name);
    const stop=travel.stops[name];
    assert.ok(stop.title&&stop.mode==="walk"&&nav.free(stop.x,stop.z,stop.mode));
    assert.ok(byKind[id].some(p=>Math.hypot(p.x-stop.x,p.z-stop.z,stop.height)<p.opts.near&&
      Math.cos(Math.atan2(p.x-stop.x,stop.z-p.z)-stop.yaw)>.8));
  }
});

test("full wind envelopes clear the river, streets, bridges, doors, private walks and buildings",()=>{
  for(const {id,x,y,z,yaw,sx,sy,sz,opts} of plants){
    const {min,max}=models[id].variants[opts.variant];
    assert.ok([x,y,z,yaw,sx,sy,sz].every(Number.isFinite)&&Math.min(sx,sy,sz)>0,id);
    const pad=Math.hypot(Math.max(-min[0],max[0])*sx,Math.max(-min[2],max[2])*sz)+1.55*opts.sway*sx;
    assert.ok(opts.near>0&&opts.aerial>opts.near&&opts.far>opts.aerial);
    assert.ok(Math.max(Math.abs(x),Math.abs(z))+pad<=half);
    assert.ok(surface.sampleBank(x,z)>=14+pad&&!surface.onPath(x,z,pad));
    assert.ok(green.planting.clear(x,z,pad),id);
    const base=y+min[1]*sy-green.planting.ground(x,z);
    assert.ok(base<=.2&&base>-(max[1]-min[1])*sy*.55,id+" "+base);
    for(const b of data.bridges){
      const dx=Math.sin(b.yaw),dz=Math.cos(b.yaw);
      assert.ok(Math.abs((x-b.x)*dx+(z-b.z)*dz)>26/Math.abs(dz)+pad||
        Math.abs((x-b.x)*dz-(z-b.z)*dx)>b.width/2+1.66+pad);
    }
  }
});

test("solid roots stop a walker without obstructing the registered G2 approaches or any tour",()=>{
  for(const {x,z} of roots)assert.ok(!nav.free(x,z,"walk"));
  for(const [name,path] of Object.entries(nav.paths)){
    const mode=name==="walk"?"walk":["ride","hospital"].includes(name)?"bike":"drive";
    for(let i=0;i<path.length+.25;i+=.25){
      const p=path.at(i);
      assert.ok(nav.free(p.x,p.z,mode),name+" at "+i+" m");
    }
  }
  for(const d of plan.doors){
    if(d.path.some(([x,z])=>Math.max(Math.abs(x),Math.abs(z))>half))continue;
    const path=explorerPath(d.path.slice(1));
    for(let i=0;i<path.length+.2;i+=.2){
      const p=path.at(i);
      assert.ok(surface.water(p.x,p.z)||nav.free(p.x,p.z,"walk"),d.doorId);
    }
  }
});

test("the playable trips pass close to banana gardens along the streets",()=>{
  const clumps=plants.filter(p=>p.id==="land-banana-mat");
  for(const [name,path] of Object.entries(nav.paths)){
    const seen=new Set();
    for(let i=0;i<path.length;i+=9){
      const {x,z}=path.at(i);
      for(const p of clumps)if((p.x-x)**2+(p.z-z)**2<14**2)seen.add(p);
    }
    assert.ok(seen.size>path.length/120,name+" passes "+seen.size+" clumps");
  }
});

test("the headland view looks out past the crop into a mixed garden",()=>{
  const {x,z,yaw}=travel.stops.harvest;
  assert.ok(plants.some(p=>p.id==="land-banana-mat"&&Math.hypot(p.x-x,p.z-z)<13&&
    Math.cos(Math.atan2(p.x-x,z-p.z)-yaw)>.81));
});

test("the flattened edge of dry grass faces a lane or street",()=>{
  const clumps=plants.filter(p=>p.id==="land-dry-grass");
  for(let i=0;i<clumps.length;i+=79){
    const {x,z,yaw}=clumps[i];
    assert.ok(nav.roads.some(r=>{
      const p=r.path.nearest(x,z);
      return p.distance<=r.width/2+4&&
        (p.x-x)*Math.sin(yaw)+(p.z-z)*Math.cos(yaw)>.86*p.distance;
    }));
  }
});

test("the sedge fringe points at the river and stays rooted across a sloping patch",()=>{
  for(const {x,y,z,yaw,sx,id,opts} of plants)if(id==="land-wet-sedge"){
    const {min,max}=models[id].variants[opts.variant];
    assert.ok(surface.sampleBank(x+Math.sin(yaw),z+Math.cos(yaw))<surface.sampleBank(x,z)-.9);
    for(const u of [min[0],0,max[0]]){
      const px=x+sx*(u*Math.cos(yaw)+max[2]*Math.sin(yaw)),pz=z+sx*(max[2]*Math.cos(yaw)-u*Math.sin(yaw));
      assert.ok(y+min[1]*sx<=green.planting.ground(px,pz),"Floating sedge");
    }
  }
});

test("the fig's grade socket meets the bank with the root shelf pointing downslope",()=>{
  const figs=plants.filter(p=>p.id==="land-river-grove");
  assert.ok(figs.length>(region?55:10));
  for(const {x,y,z,sy,yaw,id,opts} of figs){
    const grade=green.planting.ground(x,z),lo=models[id].variants[opts.variant].min[1];
    assert.ok(Math.abs(y+(lo+.65)*sy-grade)<.0001);
    const u=x+Math.sin(yaw),v=z+Math.cos(yaw);
    assert.ok(surface.sampleBank(u,v)<surface.sampleBank(x,z)-.9);
    assert.ok(green.planting.ground(u,v)<grade);
    // The shallowest root tip below each of the model's three sockets.
    for(const [a,b,c] of [[-.12,.1908,1.64],[-.98,.3924,.92],[1.07,.4932,.56]]){
      const px=x+sy*(a*Math.cos(yaw)+c*Math.sin(yaw)),pz=z+sy*(c*Math.cos(yaw)-a*Math.sin(yaw));
      assert.ok(y+sy*(lo+b-.149)<=green.planting.ground(px,pz),"Root detached from the bank");
    }
  }
});

test("the three outcrop profiles face downhill with their skirts covered",()=>{
  for(const {x,y,z,yaw,sx,id,opts} of plants)if(id==="land-rock-outcrop"){
    const {min,max}=models[id].variants[opts.variant];
    const c=Math.cos(yaw),s=Math.sin(yaw),ground=green.planting.ground;
    assert.ok(ground(x+s,z+c)<ground(x-s,z-c));
    const base=y+min[1]*sx;
    assert.ok(Math.abs(ground(x,z)-base-sx*[.84,.9,1][opts.variant])<.0001);
    for(const u of [min[0],max[0]])for(const v of [min[2],max[2]]){
      const a=x+sx*(u*c+v*s),b=z+sx*(v*c-u*s);
      assert.ok(ground(a,b)>base+.033*sx);
      assert.ok(!nav.free(x+.95*(a-x),z+.95*(b-z),"walk"));
    }
  }
});

test("rebuilding the same scene keeps roots, scales and rotations fixed",()=>{
  assert.deepEqual(layout().plants,plants);
});

test("a partial kit keeps tall foliage away from the wires between posts",()=>{
  const id="land-fan-palm",{x,z}=plants.find(p=>p.id===id&&p.sy>1);
  const span={a:{x:x-10,z},b:{x:x+10,z},d:20};
  const fit=layout({[id]:models[id]},[span]);
  assert.ok(fit.plants.length>10);
  assert.ok(fit.plants.every(p=>p.id===id&&(Math.abs(x-p.x)>10||Math.abs(z-p.z)>2)));
  assert.equal(fit.travel.stops.grove,undefined);
  assert.equal(fit.travel.stops.harvest,undefined);
});

test("the river view still works without the sedge model",()=>{
  const id="land-river-grove",fit=layout({[id]:models[id]});
  const p=fit.travel.stops.grove;
  assert.ok(p&&fit.nav.free(p.x,p.z,p.mode));
  assert.ok(fit.plants.some(q=>Math.hypot(q.x-p.x,q.z-p.z)<38));
});
