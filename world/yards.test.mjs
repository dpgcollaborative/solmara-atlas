import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";
import {source} from "./export.mjs";
import {adapt} from "./region-pack.mjs";
import "./mobility.js";
import "./landscape.js";
import "./verges.js";
import "./architecture.js";
import "./stream.js";
import "./thresholds.js";
import "./yards.js";

const region=process.env.MARINDI_REGION;
const read=path=>readFileSync(new URL(path,import.meta.url),"utf8");
const ref="../data/reference/explorer/";
for(const path of ["../miniature/vendor/three/three.min.js",ref+"marindi/kit.js",ref+"navigation.js",ref+"frontage.js",ref+"surface.js"]){
  const code=read(path);
  runInThisContext(region&&path.endsWith("surface.js")?adapt("surface.js",code):code,{filename:path});
}
const T=THREE,kit=MarindiKit(T);
const plan=worldPlan(source(region?readFileSync(region,"utf8"):read(ref+"district.js")));
const surface=explorerSurface(T,plan.data),nav=worldMobility(plan.data,surface);
const green=worldLandscape(T,kit,plan.data,surface,plan.tiles,plan.mounts);
nav.obstacles.push(...green.trunks);
const verge=worldVerges(T,kit,plan,surface,nav);
nav.obstacles.push(...verge.obstacles);
const buildings=worldArchitecture(T,kit,plan.data,surface,plan.tiles);
const entries=buildings.group.userData.entrances;
const travel={stops:{saved:{x:72,z:42,mode:"walk"}}},items=[];
const ctx={T,kit,plan,surface,nav,travel,green,buildings,verge,
  place:(id,x,y,z,yaw,sx,sy,sz,opts)=>items.push({id,x,y,z,yaw,sx,sy,sz,opts})};
const wall="homes-render-wall-end";
const timber="homes-yard-wicket-open",steel="homes-fold-gate";
const models={[wall]:{variants:Array(3).fill({min:[-1.2,0,-.19],max:[1.2,1.30,.19]})}};
const open={
  [steel]:{variants:Array(3).fill({min:[-1.85,0,-1.7425],max:[1.85,1.5,.19]})},
  [timber]:{variants:[{min:[-.735,0,-1.364],max:[.7,1.41,.075]}]}
};

test("no wall kit leaves gates, camera stops and collisions unchanged",()=>{
  const size=nav.obstacles.length;
  assert.equal(worldYards(ctx).stats.yards,0);
  assert.equal(nav.obstacles.length,size);
  assert.equal(travel.stops.yard,undefined);
  assert.equal(items.length,0);
});

test("paired wings keep the register, routes, planting and illustrated stairs clear",t=>{
  const before=worldThresholds(T,kit,plan,surface,nav,entries).stats;
  const start=nav.obstacles.length;
  const {stats}=worldYards({...ctx,models:{...models,...open}});
  t.diagnostic(JSON.stringify(stats));
  assert.ok(stats.yards>=(region?12:1));
  assert.equal(stats.walls,stats.yards*2);
  assert.equal(items.length,stats.walls+stats.wickets+stats.gates);
  if(region)assert.ok(stats.wickets>0&&stats.gates>0);
  assert.ok(stats.yards<plan.doors.length*.15);
  const added=nav.obstacles.slice(start);
  assert.ok(added.length);
  const cells=new Map(),cell=(x,z)=>Math.floor(x/16)*10000+Math.floor(z/16);
  for(const p of added){
    assert.ok(!nav.free(p.x,p.z,"walk"));
    const key=cell(p.x,p.z);
    if(!cells.has(key))cells.set(key,[]);
    cells.get(key).push(p);
    assert.ok(Math.hypot(p.x+450,p.z+164)>125);
    assert.ok(surface.sampleBank(p.x,p.z)>25);
  }
  // Check continuous segments of every approach, including unrendered ones.
  function clearance(points,margin){
    for(let i=1;i<points.length;i++){
      const [x,z]=points[i-1],[u,v]=points[i],pad=margin+.5;
      const segment=(x===u&&z===v)?null:explorerPath([points[i-1],points[i]]);
      for(let a=Math.min(x,u)-pad;a<=Math.max(x,u)+pad+16;a+=16){
        for(let b=Math.min(z,v)-pad;b<=Math.max(z,v)+pad+16;b+=16){
          for(const p of cells.get(cell(a,b))||[]){
            const d=segment?.nearest(p.x,p.z).distance??Math.hypot(p.x-x,p.z-z);
            assert.ok(d>=margin+p.radius,"clearance "+(d-p.radius)+" at "+p.x+" "+p.z);
          }
        }
      }
    }
  }
  for(const b of plan.data.buildings)for(const d of b.addresses)if(d.path)clearance(d.path,.32);
  for(const r of plan.data.roads)clearance(r.points,r.width/2+(r.width>3?1.66:.2));
  for(const p of green.planting.beds)for(const q of cells.get(cell(p.x,p.z))||[]){
    assert.ok(Math.hypot(p.x-q.x,p.z-q.z)>p.radius+q.radius);
  }
  for(const item of items){
    const {id,x,z,y,yaw,opts}=item;
    if(id!==wall){
      assert.ok(nav.free(x,z,"walk"));
      assert.ok(opts.far<=70);
      continue;
    }
    for(const a of [-1.2,0,1.2])for(const b of [-.19,.19]){
      const ground=green.planting.ground(x+a*Math.cos(yaw)+b*Math.sin(yaw),z-a*Math.sin(yaw)+b*Math.cos(yaw));
      assert.ok(ground>=y&&ground<y+.11);
    }
  }
  for(const [name,path] of Object.entries(nav.paths)){
    for(let i=0;i<path.length;i+=.3){
      const p=path.at(i);
      assert.ok(nav.free(p.x,p.z,"walk"),name+" at "+i);
    }
  }
  assert.deepEqual(worldThresholds(T,kit,plan,surface,nav,entries).stats,before);
  assert.ok(travel.stops.yard?.title);
  for(const p of Object.values(travel.stops)){
    assert.ok(nav.free(p.x,p.z,p.mode));
    assert.ok(!added.some(q=>Math.hypot(q.x-p.x,q.z-p.z)<1.2));
  }
});

test("the steel gate releases the hardware and parks both leaves before batching",()=>{
  const gate=new T.Group();
  for(const name of ["narrowLeaf","wideLeaf","slideLatch","footBolt"]){
    const part=new T.Group();
    part.name=name;
    gate.add(part);
  }
  for(const level of ["street","district","aerial"]){
    worldGatePose("homes-fold-gate",0,level,gate);
    assert.equal(gate.getObjectByName("narrowLeaf").rotation.y,Math.PI/2);
    assert.equal(gate.getObjectByName("wideLeaf").rotation.y,-Math.PI/2);
    assert.equal(gate.getObjectByName("slideLatch").position.x,-.08);
    assert.equal(gate.getObjectByName("footBolt").position.y,.086);
  }
  assert.throws(()=>worldGatePose("homes-fold-gate",0,"street",new T.Group()),/hinge/);
});
