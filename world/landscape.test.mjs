import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";

for(const path of ["miniature/vendor/three/three.min","marindi/kit","explorer/navigation",
  "explorer/surface","data/field/explorer/district","world/plan","world/landscape"]){
  runInThisContext(readFileSync(new URL("../"+path+".js",import.meta.url),"utf8"),{filename:path});
}
const T=globalThis.THREE, {data,tiles,mounts}=worldPlan(marindiDistrict);
const surface=explorerSurface(T,data), nav=explorerNavigation(data,surface,()=>true);
const start=performance.now();
const garden=worldLandscape(T,MarindiKit(T),data,surface,tiles,mounts);
const build=performance.now()-start;

test("field trees leave the roads, both bridges, paths, doors and hand-built scenes clear",()=>{
  assert.equal(data.addressVersion,"2026.8-A3");
  assert.equal(data.housingVersion,"2026.8-H2");
  const roads=data.roads.map(r=>({line:explorerPath(r.points),edge:r.width/2+(r.width>3?1.66:0)}));
  const doors=data.buildings.flatMap(b=>b.addresses.flatMap(a=>[a.entrance,a.gate].filter(Boolean)));
  for(const {x,z,radius} of garden.trunks){
    assert.ok(radius>.1 && radius<1 && Number.isFinite(x+z));
    assert.ok(!(Math.abs(x)<49 && z> -53 && z<78));
    assert.ok(!(x> -502 && x< -414 && z> -206 && z< -128));
    assert.ok(!surface.water(x,z) && !surface.onPath(x,z,radius+.35) && !nav.pick(x,z,radius+.35));
    for(const {line,edge} of roads)assert.ok(line.nearest(x,z).distance>=edge+radius);
    for(const [a,b] of doors)assert.ok((x-a)**2+(z-b)**2>(radius+1)**2);
  }
});

test("planting fills the valley, with crops, flowering gardens and a dense river corridor",t=>{
  const {trunks,stats}=garden;
  t.diagnostic(JSON.stringify({buildMs:Math.round(build),...stats}));
  assert.ok(trunks.length>1600 && stats.palms>200 && stats.gardens>600);
  assert.ok(stats.fields>20 && stats.hinterland>4500);
  assert.ok(trunks.filter(p=>surface.sampleBank(p.x,p.z)<34).length>145);
  for(const tile of tiles.filter(t=>t.core))assert.ok(trunks.some(p=>Math.max(Math.abs(p.x-tile.x),Math.abs(p.z-tile.z))<tile.size/2));
});

test("walkers see moving cutouts with matching shadows, flying switches to inexpensive crowns",t=>{
  function budget(x,z,height,wet){
    garden.update(x,z,height,17,wet);
    let draws=0,triangles=0,shadows=0;
    garden.group.traverseVisible(m=>{
      if(!m.isMesh)return;
      const g=m.geometry;
      assert.ok(g.attributes.position.array.every(Number.isFinite));
      if(m.isInstancedMesh)assert.ok(m.instanceMatrix.array.every(Number.isFinite));
      if(m.castShadow && m.material.alphaTest>0){
        shadows++;
        assert.ok(m.customDepthMaterial?.map===m.material.map);
      }
      draws++;
      triangles+=(g.index?.count??g.attributes.position.count)/3*(m.isInstancedMesh?m.count:1);
    });
    return {draws,triangles,shadows};
  }
  const bank=budget(-135,221,2,true),sky=budget(-135,221,410,false);
  t.diagnostic(JSON.stringify({bank,sky}));
  assert.ok(bank.shadows && bank.draws<300 && bank.triangles<800000);
  assert.ok(sky.draws<300 && sky.triangles<500000);
  assert.deepEqual(budget(-135,221,2,false),bank);
});

test("shade is baked under planted trees and rain darkens the valley",()=>{
  const material=surface.group.getObjectByName("Marindi valley").material;
  const shader={uniforms:{},vertexShader:T.ShaderLib.standard.vertexShader,fragmentShader:T.ShaderLib.standard.fragmentShader};
  material.onBeforeCompile(shader);
  const {valleyShade,rain}=shader.uniforms;
  assert.ok(valleyShade?.value?.isDataTexture);
  const {width,data}=valleyShade.value.image;
  const texel=v=>Math.floor((v/1536+.5)*width);
  const sample=(x,z)=>data[texel(z)*width+texel(x)];
  const dark=garden.trunks.filter(({x,z})=>sample(x,z)<230);
  assert.ok(dark.length>garden.trunks.length*.9);
  assert.ok(sample(0,40)>235);
  garden.update(0,0,20,30,true);
  assert.equal(rain.value,1);
  garden.update(0,0,20,31,false);
  assert.equal(rain.value,0);
});

test("neighbouring planting cells leave room between trunks",()=>{
  const {trunks}=garden;
  for(let i=1;i<trunks.length;i++)for(let j=0;j<i;j++){
    const dx=trunks[i].x-trunks[j].x;
    if(Math.abs(dx)<3.5)assert.ok(dx**2+(trunks[i].z-trunks[j].z)**2>=3.5**2);
  }
});

test("crop ridges stay on the rendered land, including the coarse hills beyond the district",()=>{
  const land=surface.group.getObjectByName("Marindi valley");
  const plots=garden.group.getObjectByName("Vegetable plots").geometry.attributes.position;
  const ray=new T.Raycaster(new T.Vector3(),new T.Vector3(0,-1,0));
  for(let i=0;i<plots.count;i+=1511){
    ray.ray.origin.set(plots.getX(i),200,plots.getZ(i));
    const y=ray.intersectObject(land)[0].point.y;
    assert.ok(plots.getY(i)>=y && plots.getY(i)-y<.32);
  }
});

test("street-side grass stays off paths and kerbs and disappears at altitude",()=>{
  const strips=garden.group.children.filter(m=>m.name==="verge");
  const roads=data.roads.map(r=>({line:explorerPath(r.points),edge:r.width/2+(r.width>3?1.66:0)}));
  assert.ok(strips.reduce((s,m)=>s+m.count,0)>1500);
  const matrix=new T.Matrix4(),p=new T.Vector3();
  for(const m of strips)for(let i=0;i<m.count;i+=9){
    m.getMatrixAt(i,matrix);
    p.setFromMatrixPosition(matrix);
    assert.ok(!surface.onPath(p.x,p.z,.4) && !surface.water(p.x,p.z));
    for(const {line,edge} of roads)assert.ok(line.nearest(p.x,p.z).distance>=edge+.4);
  }
  garden.update(0,0,2,0,false);
  assert.ok(strips.some(m=>m.visible));
  garden.update(0,0,450,0,false);
  assert.ok(strips.every(m=>!m.visible));
});

test("the full bridge walks and reserved veranda bays remain clear",()=>{
  for(const {x,z,radius} of garden.trunks){
    for(const b of data.bridges){
      const dx=Math.sin(b.yaw),dz=Math.cos(b.yaw);
      const along=(x-b.x)*dx+(z-b.z)*dz;
      const across=(x-b.x)*dz-(z-b.z)*dx;
      assert.ok(Math.abs(along)>26/Math.abs(dz)+1 || Math.abs(across)>b.width/2+1.66+radius);
    }
    for(const m of mounts)assert.ok(Math.hypot(m.x-x,m.z-z)>2.5);
  }
});

test("regional planting follows the camera without loading all nine square kilometres",t=>{
  const region={half:1500,halo:125};
  const roads=[{kind:"street",width:6,points:[[-1520,-1150],[1510,-1150]]}];
  const river=[[1625,200],[-1625,200]];
  const terrain={ground:(x,z)=>.007*x+.012*z,sampleBank:(x,z)=>Math.abs(z-200),
    water:(x,z)=>Math.abs(z-200)<14,onPath:(x,z,pad)=>Math.abs(x-888)<1+pad};
  const scene=worldLandscape(T,MarindiKit(T),{roads,buildings:[],bridges:[],river,region},
    terrain,worldTiles([],{half:region.half}));
  assert.ok(scene.trunks.length>16000);
  scene.update(-1040,-1150,2,1,false);
  const flowers=scene.group.children.filter(m=>m.name==="heliconia");
  assert.ok(flowers.length>0);
  for(const m of flowers){
    const matrix=new T.Matrix4(),p=new T.Vector3();
    for(let i=0;i<m.count;i++){
      m.getMatrixAt(i,matrix);p.setFromMatrixPosition(matrix);
      assert.ok(Math.abs(p.z+1150)>6 && Math.abs(p.x-888)>2);
    }
  }
  scene.update(-1040,-1150,350,2,false);
  assert.ok(!scene.group.getObjectByName("heliconia"));
  assert.ok(scene.trunks.some(p=>p.x>1430 && p.z< -1430));
  for(const p of scene.trunks){
    assert.ok(Math.abs(p.x-888)>1+p.radius && Math.abs(p.z+1150)>4.66+p.radius);
    assert.ok(terrain.sampleBank(p.x,p.z)>17);
  }
  const pos=new T.Vector3(),matrix=new T.Matrix4(),frames=[];
  for(const [x,z,height] of [[1440,-1250,2],[0,220,1.8],[-1420,1420,8],[0,0,410],[1440,-1250,2]]){
    scene.update(x,z,height,5,false);
    let loaded=0,draws=0,tris=0,close=0,plots=0;
    scene.group.traverse(m=>{
      if(!m.isMesh)return;
      if(m.isInstancedMesh)loaded+=m.instanceMatrix.count;
      if(!m.visible)return;
      draws++;
      if(m.name==="Vegetable plots")plots++;
      tris+=(m.geometry.index?.count??m.geometry.attributes.position.count)/3*(m.isInstancedMesh?m.count:1);
      if(!m.isInstancedMesh)return;
      for(let i=0;i<m.count;i+=11){
        m.getMatrixAt(i,matrix);pos.setFromMatrixPosition(matrix);
        assert.ok(Math.abs(pos.y-terrain.ground(pos.x,pos.z))<.001);
        if(m.name==="tree" && Math.hypot(pos.x-x,pos.z-z)<130)close++;
        if(m.name==="forest")assert.ok(Math.hypot(pos.x-x,pos.z-z)>400);
      }
    });
    frames.push({loaded,draws,tris,plots});
    assert.ok(close && plots && loaded<50000 && draws<250 && tris<880000,JSON.stringify(frames.at(-1)));
  }
  t.diagnostic(JSON.stringify(frames));
  assert.equal(frames[0].tris,frames.at(-1).tris);
});

test("the hospital's eastern visitor court and apron stay open",()=>{
  const hospital={siteId:"HF-002",structureId:"hospital",entrance:[545.65,-832.37],addresses:[],
    ring:[[507.63,-829.35],[545.74,-830.5],[545.01,-846.04],[506.93,-844.26]]};
  const data={region:{half:1500,halo:125},buildings:[hospital],bridges:[],river:[],
    roads:[{kind:"street",width:6,points:[[500,-836],[608,-836]]}]};
  const terrain={ground:()=>0,sampleBank:()=>500,onPath:()=>false,water:()=>false};
  const tiles=[{x:562.5,z:-812.5,size:125,buildings:[hospital]}];
  const scene=worldLandscape(T,MarindiKit(T),data,terrain,tiles);
  scene.update(551,-835,2,0,false);
  const matrix=new T.Matrix4(),pos=new T.Vector3();
  for(const m of scene.group.children)if(m.isInstancedMesh)for(let i=0;i<m.count;i++){
    m.getMatrixAt(i,matrix);pos.setFromMatrixPosition(matrix);
    assert.ok(!(pos.x>542 && pos.x<562 && pos.z> -851 && pos.z< -822),m.name);
    assert.ok(!(pos.x>504 && pos.x<549 && pos.z> -849 && pos.z< -826),m.name);
  }
});
