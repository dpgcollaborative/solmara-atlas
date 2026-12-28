import {test} from "node:test";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";

function load(path){
  runInThisContext(readFileSync(new URL("../"+path+".js",import.meta.url),"utf8"),{filename:path});
}
for(const path of ["miniature/vendor/three/three.min","marindi/kit","explorer/navigation",
  "explorer/surface","world/plan","world/landscape","world/mobility","world/verges"])load(path);
const T=globalThis.THREE;
const editions=["field"];
if(existsSync(new URL("../data/reference/explorer/district.js",import.meta.url)))editions.push("reference");
for(const edition of editions){
  load("data/"+edition+"/explorer/district");
  const plan=worldPlan(marindiDistrict),{data}=plan;
  const surface=explorerSurface(T,data),nav=worldMobility(data,surface),kit=MarindiKit(T);
  const {trunks}=worldLandscape(T,kit,data,surface,plan.tiles,plan.mounts);
  nav.obstacles.push(...trunks);
  const lettering=[];
  const ctx={fillText:name=>lettering.push(name),strokeRect(){},fillRect(){}};
  globalThis.document={createElement:()=>({getContext:()=>ctx})};
  const start=performance.now();
  const {group,obstacles,stats,update}=worldVerges(T,kit,plan,surface,nav);
  const ms=performance.now()-start;
  delete globalThis.document;
  const title=data.version+" ";
  test(title+"lamps line named streets and leave sidewalks, walks, doors and sightlines clear",t=>{
    t.diagnostic(JSON.stringify({ms:Math.round(ms),...stats}));
    assert.equal(nav.obstacles.length,trunks.length);
    assert.ok(obstacles.length>=90 && obstacles.length<310);
    assert.ok(stats.signs>5 && stats.spans>10);
    assert.ok(lettering.length>=4 && lettering.every(name=>nav.roads.some(r=>r.name===name)));
    assert.equal(group.getObjectByName("Street names").geometry.index.count,stats.signs*12);
    const roads=nav.roads.filter(r=>r.width>=4 && ["street","alignment"].includes(r.kind));
    const walks=plan.doors.filter(d=>d.path?.length>1).map(d=>explorerPath(d.path));
    for(const {x,z,radius} of obstacles){
      assert.ok(radius>.25 && radius<.7 && nav.free(x,z,"walk"));
      assert.ok(!surface.onPath(x,z,.58) && surface.sampleBank(x,z)>31);
      assert.ok(Math.hypot(x+450,z+164)>120);
      assert.ok(Math.abs(x)>55 || z< -60 || z>82);
      assert.ok(trunks.every(p=>Math.hypot(p.x-x,p.z-z)>2));
      assert.ok(plan.mounts.every(p=>Math.hypot(p.x-x,p.z-z)>2.6));
      assert.ok(walks.every(p=>p.nearest(x,z).distance>1.1));
      assert.ok(roads.some(r=>r.path.nearest(x,z).distance<r.width/2+3.1));
      for(const r of nav.roads)assert.ok(r.path.nearest(x,z).distance>r.width/2+(r.width>=4?1.86:.45));
    }
    const walk=nav.paths.walk;
    assert.ok(obstacles.filter(p=>walk.nearest(p.x,p.z).distance<10).length>=6);
    nav.obstacles.push(...obstacles);
    for(const path of Object.values(nav.paths))for(let t=0;t<path.length;t+=.4){
      const p=path.at(t);
      assert.ok(obstacles.every(o=>Math.hypot(o.x-p.x,o.z-p.z)>o.radius));
    }
  });

  test(title+"overhead lines stay on dry land clear of roofs and crowns",()=>{
    const wire=group.getObjectByName("Overhead lines");
    const pos=wire.geometry.attributes.position;
    assert.ok(pos.count>300);
    for(let i=0;i<pos.count;i+=4){
      const x=pos.getX(i),z=pos.getZ(i),h=pos.getY(i)-surface.ground(x,z);
      assert.ok(h>6.15 && h<9.5 && surface.sampleBank(x,z)>31);
      assert.ok(nav.free(x,z,"walk") || obstacles.some(p=>Math.hypot(p.x-x,p.z-z)<1));
      assert.ok(trunks.every(p=>(p.x-x)**2+(p.z-z)**2>3**2));
    }
  });

  test(title+"a few batched draws, warm sunset lights and aerial culling",()=>{
    const lenses=group.getObjectByName("Lamp lenses");
    update(-190,-150,2,47,0);
    const day=lenses.material.emissiveIntensity;
    let draws=0,triangles=0;
    update(-190,-150,2,48,1);
    assert.ok(lenses.material.emissiveIntensity>day+1);
    group.traverseVisible(o=>{
      if(!o.isMesh && !o.isPoints)return;
      draws++;
      if(o.isPoints)return;
      assert.ok(o.geometry.attributes.position.array.every(Number.isFinite));
      if(o.isInstancedMesh)assert.ok(o.instanceMatrix.array.every(Number.isFinite));
      triangles+=(o.geometry.index?.count??o.geometry.attributes.position.count)/3*(o.isInstancedMesh?o.count:1);
    });
    assert.ok(draws>2 && draws<=10 && triangles<65000);
    assert.equal(stats.triangles,triangles);
    update(0,0,410,19,0);
    assert.equal(group.visible,false);
    update(0,0,2,50,0);
    assert.equal(group.visible,true);
    assert.equal(lenses.material.emissiveIntensity,day);
  });
}

test("regional lights, signs and overhead lines stay local on long streets",t=>{
  const region={half:1500,halo:125},roads=[];
  for(let i=0;i<20;i++){
    const z=-1425+i*150,points=[[-1490,z],[1490,z]];
    roads.push({name:"Avenue "+i,width:6,kind:"street",points,path:explorerPath(points)});
  }
  const data={region,buildings:[]};
  const surface={water:()=>false,onPath:()=>false,sampleBank:()=>500,ground:(x,z)=>x*.01};
  const {stats,group,obstacles,update}=worldVerges(T,MarindiKit(T),{data,doors:[],mounts:[]},surface,{roads,obstacles:[]});
  assert.ok(obstacles.some(p=>p.x>1400 && p.z>1400));
  assert.ok(obstacles.some(p=>p.x< -1400 && p.z< -1400));
  const matrix=new T.Matrix4(),pos=new T.Vector3();
  for(const [x,z] of [[1420,1420],[0,0],[-1400,-1400],[1420,1420]]){
    update(x,z,2,6,1);
    const lenses=group.getObjectByName("Lamp lenses");
    assert.ok(lenses.count>15 && lenses.count<260);
    const glow=group.getObjectByName("Pavement light");
    assert.ok(glow.visible && glow.count>0 && glow.count<=lenses.count);
    for(let i=0;i<glow.count;i++){
      glow.getMatrixAt(i,matrix);pos.setFromMatrixPosition(matrix);
      assert.ok(Math.abs(pos.y-surface.ground(pos.x,pos.z))<.09);
      assert.ok(Math.hypot(pos.x-x,pos.z-z)<215);
    }
    for(let i=0;i<lenses.count;i++){
      lenses.getMatrixAt(i,matrix);pos.setFromMatrixPosition(matrix);
      assert.ok(Math.hypot(pos.x-x,pos.z-z)<560);
    }
    assert.ok(stats.triangles<72000 && stats.draws<14,JSON.stringify(stats));
    const cable=group.getObjectByName("Overhead lines");
    const g=cable.geometry;
    const end=Math.min(g.index.count,g.drawRange.count);
    assert.ok(end>0 && end<150000);
    for(let i=0;i<end;i+=21){
      pos.fromBufferAttribute(g.attributes.position,g.index.getX(i));
      assert.ok(Math.hypot(pos.x-x,pos.z-z)<560);
    }
  }
  update(1420,1420,2,7,0);
  assert.equal(group.getObjectByName("Pavement light").visible,false);
  t.diagnostic(JSON.stringify(stats));
});

test("the hospital visitor court has no utility supports",()=>{
  const hospital={siteId:"HF-002",ring:[[507.63,-829.35],[545.74,-830.5],[545.01,-846.04],[506.93,-844.26]]};
  const data={region:{half:1500,halo:125},buildings:[hospital]};
  const roads=[{name:"Hospital Road",width:6,kind:"street",path:explorerPath([[502,-837],[602,-837]])}];
  const surface={water:()=>false,onPath:()=>false,sampleBank:()=>500,ground:()=>0};
  const {obstacles}=worldVerges(T,MarindiKit(T),{data,doors:[],mounts:[]},surface,{roads,obstacles:[]});
  assert.ok(obstacles.length);
  for(const {x,z} of obstacles)assert.ok(!(x>542 && x<562 && z> -851 && z< -822));
});

if(process.env.MARINDI_REGION)test("regional trees and lamps leave the complete register and guided routes open",async t=>{
  const {source}=await import("./export.mjs");
  const {adapt}=await import("./region-pack.mjs");
  const plan=worldPlan(source(readFileSync(process.env.MARINDI_REGION,"utf8")));
  const {data,tiles,mounts}=plan;
  const text=readFileSync(new URL("../data/reference/explorer/surface.js",import.meta.url),"utf8");
  runInThisContext(adapt("surface.js",text));
  const surface=explorerSurface(T,data),nav=worldMobility(data,surface),kit=MarindiKit(T);
  const scene=worldLandscape(T,kit,data,surface,tiles,mounts);
  nav.obstacles.push(...scene.trunks);
  const lamps=worldVerges(T,kit,plan,surface,nav);
  nav.obstacles.push(...lamps.obstacles);
  const roots=new Map();
  for(const p of nav.obstacles){
    assert.ok(!surface.water(p.x,p.z) && !surface.onPath(p.x,p.z,p.radius+.35));
    const key=Math.floor(p.x/10)*10000+Math.floor(p.z/10);
    if(!roots.has(key))roots.set(key,[]);
    roots.get(key).push(p);
  }
  for(const r of data.roads)for(let i=1;i<r.points.length;i++){
    const [x,z]=r.points[i-1],[u,v]=r.points[i],dx=u-x,dz=v-z,l=dx*dx+dz*dz||1;
    const edge=r.width/2+(r.width>3?1.66:0);
    for(let a=Math.floor((Math.min(x,u)-edge-1)/10);a<=Math.floor((Math.max(x,u)+edge+1)/10);a++){
      for(let b=Math.floor((Math.min(z,v)-edge-1)/10);b<=Math.floor((Math.max(z,v)+edge+1)/10);b++){
        for(const p of roots.get(a*10000+b)||[]){
          const q=Math.max(0,Math.min(1,((p.x-x)*dx+(p.z-z)*dz)/l));
          assert.ok(Math.hypot(p.x-x-q*dx,p.z-z-q*dz)>=edge+p.radius,r.id);
        }
      }
    }
  }
  for(const [id,path] of Object.entries(nav.paths)){
    assert.ok(path,id);
    for(let i=0;i<path.length;i+=.3){
      const p=path.at(i);
      assert.ok(nav.free(p.x,p.z,"walk"),id+" at "+i);
    }
  }
  const ray=new T.Raycaster(new T.Vector3(),new T.Vector3(0,-1,0));
  const land=surface.group.getObjectByName("Marindi valley"),matrix=new T.Matrix4(),point=new T.Vector3();
  let probes=0,peakDraws=0,peakTriangles=0;
  for(const [x,z,height] of [[1440,-1250,2],[0,220,1.8],[-1420,1420,8],[0,0,410],[1200,1100,145],[-1100,-950,2]]){
    scene.update(x,z,height,5,false);lamps.update(x,z,height,5,1);
    let draws=0,triangles=0,trees=0;
    scene.group.traverseVisible(m=>{
      if(!m.isMesh)return;
      draws++;
      triangles+=(m.geometry.index?.count??m.geometry.attributes.position.count)/3*(m.isInstancedMesh?m.count:1);
      if(m.name!=="tree" || trees++%17!==0)return;
      m.getMatrixAt(0,matrix);point.setFromMatrixPosition(matrix);
      ray.ray.origin.set(point.x,300,point.z);
      const y=ray.intersectObject(land)[0].point.y;
      probes++;
      assert.ok(Math.abs(y-point.y)<.01);
    });
    peakDraws=Math.max(peakDraws,draws);peakTriangles=Math.max(peakTriangles,triangles);
    assert.ok(draws<250 && triangles<880000 && lamps.stats.triangles<72000);
  }
  assert.ok(probes>12);
  t.diagnostic(JSON.stringify({trees:scene.trunks.length,poles:lamps.stats.poles,spans:lamps.stats.spans,
    roads:data.roads.length,paths:Object.keys(nav.paths),probes,peakDraws,peakTriangles}));
});
