const assert = require("node:assert/strict");
const {test} = require("node:test");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");

const page = vm.createContext({});
function load(name) {
  vm.runInContext(readFileSync(require.resolve("../"+name+".js"), "utf8"), page);
}
load("miniature/vendor/three/three.min");
load("marindi/kit");
load("explorer/surface");
const {THREE, explorerSurface} = page;
const river = [[600,350],[350,225],[-600,225]];
const terrain = {x:-600,z:-600,step:600,cols:3,rows:3,heights:[
  0,6,12, -6,0,6, -12,-6,0
]};
const land = explorerSurface(THREE,{river,terrain,bridges:[],roads:[]});
function below(group,x,z) {
  const ray = new THREE.Raycaster(new THREE.Vector3(x,50,z),new THREE.Vector3(0,-1,0));
  return ray.intersectObject(group)[0]?.point.y;
}

test("relative terrain heights use east and south in metres and the market stays level",()=>{
  assert.equal(land.ground(300,-450),7.5);
  for(const x of [-65,0,65]) for(const z of [-65,0,65]) assert.equal(land.ground(x,z),0);
  assert.ok(below(land.group,0,0)<-.024,"the existing square must remain above the terrain");
  assert.ok(below(land.group,1300,-300)>-100);
});

test("distance uses the nearest point of the river, including on diagonal reaches",()=>{
  assert.equal(land.sampleBank(-134,225),0);
  assert.equal(land.sampleBank(-134,249),24);
  assert.ok(Math.abs(land.sampleBank(470,310)-Math.sqrt(500))<.001);
  assert.equal(land.water(470,285),true);
  assert.equal(land.water(470,310),false);
  assert.ok(land.ground(-134,225)<land.ground(-134,250)-2);
});

load("explorer/district");
load("explorer/navigation");
load("explorer/frontage");
const source = page.marindiDistrict;
const data = page.explorerDistrict(source);
const {group,ground,water,update,onPath} = explorerSurface(THREE,data);
group.updateMatrixWorld(true);

test("the paved network covers Atlas nodes and connectors outside Market Square",()=>{
  const surfaces=["Regional roads","Footpaths","Lanes"].map(name=>group.getObjectByName(name));
  for(const {points,width,kind} of source.roads){
    const surface=surfaces[kind==="alignment"?0:width<3?1:2];
    for (const [x,z] of points){
      if(Math.abs(x)<47 && z>-52 && z<76)continue;
      const candidates=kind==="street_link"?surfaces:[surface];
      assert.ok(candidates.some(s=>Math.abs(below(s,x,z)-ground(x,z))<.075),"surface at "+x+","+z);
    }
  }
  for(const s of surfaces)assert.equal(below(s,0,0),undefined);
});

test("both mapped bridges join the roads on each bank and leave water either side",()=>{
  assert.equal(data.bridges.length,2);
  for(const {x,z,yaw,width} of data.bridges) {
    const dx=Math.sin(yaw), dz=Math.cos(yaw);
    for(const side of [-1,1]) {
      assert.equal(water(x+side*22,z),true);
      assert.ok(below(group,x+side*22,z)<ground(x,z)-1);
      const rail=below(group,x+side*(width/2+1.5)*dz,z-side*(width/2+1.5)*dx);
      assert.ok(rail>ground(x,z)+1,"raised bridge railing");
      // The road network splits at the centre of each crossing. The two
      // sidewalk halves must meet even if their bearings differ slightly.
      const walk=side*(width/2+.75);
      const paving=below(group,x+walk*dz,z-walk*dx);
      assert.ok(paving>ground(x,z)+.1,"continuous walkway at "+x+" side "+side);
    }
    for(const offset of [-45,-22,-9,-.05,0,.05,9,22,45]){
      const px=x+offset*dx+.7*dz,pz=z+offset*dz-.7*dx;
      assert.equal(water(px,pz),false);
      const road=below(group,px,pz);
      assert.ok(Math.abs(road-ground(px,pz))<.075,JSON.stringify({px,pz,road,height:ground(px,pz)}));
    }
  }
});

test("local lanes leave both sidewalks walkable along the full length of each bridge",()=>{
  const nav=page.explorerNavigation(data,{water},page.explorerFootprintVisible);
  const paving=group.getObjectByName("Paving");
  for(const {x,z,yaw,width,name} of data.bridges){
    const dx=Math.sin(yaw),dz=Math.cos(yaw),half=26/Math.abs(dz);
    const offsets=new Set([-half,half,0]);
    for(let s=-half;s<half;s+=.5)offsets.add(s);
    for(const road of source.roads.filter(r=>r.name===name)){
      for(const [a,b] of road.points){
        const s=(a-x)*dx+(b-z)*dz;
        if(Math.abs(s)<half)offsets.add(s);
      }
    }
    for(const s of offsets)for(const side of [-1,1])for(const lateral of [.21,.75,1.27]){
      const walk=side*(width/2+lateral);
      const u=x+s*dx+walk*dz,v=z+s*dz-walk*dx;
      const label=name+" at "+s.toFixed(2)+" m, lateral "+walk+" m";
      assert.ok(nav.can(u,v,"walk"),label);
      assert.ok(Math.abs(below(paving,u,v)-ground(u,v)-.175)<.04,label);
    }
  }
});

test("the regional road has broken white lines and the narrow lanes are unmarked",()=>{
  function centre(name,from,to){
    const {data,width,height}=group.getObjectByName(name).material.map.image;
    let total=0,count=0;
    for(let i=Math.floor(height*from);i<height*to;i++){
      total+=data[(i*width+width/2)*4];count++;
    }
    return total/count;
  }
  const contrast=name=>centre(name,.23,.39)-centre(name,.61,.77);
  assert.ok(contrast("Regional roads")>70);
  assert.ok(Math.abs(contrast("Lanes"))<25);
});

test("the Orchard Lane gate and services meet their stops on a graded path",()=>{
  const paths=group.getObjectByName("Garden paths");
  assert.ok(paths);
  const {home}=data;
  for(const b of data.buildings){
    if(b.siteId==="MK-001" || (!b.siteId && b.id!==home.buildingId))continue;
    const [x,z]=b.entrance;
    const [u,v]=b.siteId ? data.roads.find(r=>r.name===b.siteId).points[0] : home.stop;
    for(const f of [.15,.42,.71,.96]){
      const a=x+(u-x)*f,c=z+(v-z)*f;
      assert.ok(Math.abs(below(paths,a,c)-ground(a,c))<.09,b.name||b.address);
    }
  }
  assert.ok(below(group,home.x+.02,home.z+.19)>ground(home.x,home.z)+.06,"front step");
  const [u,v]=home.stop;
  assert.ok(below(group,u-2,v)>ground(u-2,v)-.05,"room to pull up at the end of the lane");
});

test("garden paths avoid intervening buildings",()=>{
  const plot=(x,z)=>[[x-3,z-3],[x-3,z+3],[x+3,z+3],[x+3,z-3]];
  const buildings=[
    {id:"home",ring:plot(100,100),entrance:[100,103],address:"2 Lane",siteId:"office"},
    {id:"wall",ring:plot(100,113),entrance:[100,116],address:"4 Lane"},
    {id:"walk",ring:plot(80,100),entrance:[80,103],address:"2 Sector 08",
      addresses:[{entrance:[80,103],gate:[90,115],path:[[80,103],[90,115],[90,132]]}]},
    {id:"shed",ring:plot(68,100),entrance:[68,103],addresses:[],entranceGenerated:true},
    {id:"river",ring:plot(80,205),entrance:[80,208],path:[[80,208],[80,257]]}
  ];
  const roads=[{name:"Lane",width:6,kind:"street",points:[[80,132],[120,132]]},
    {name:"office",width:6,kind:"approach",points:[[100,127],[100,132]]}];
  const scene=explorerSurface(THREE,{river,terrain,buildings,roads,bridges:[]});
  const paths=scene.group.getObjectByName("Gravel shoulders");
  assert.ok(paths);
  assert.equal(below(paths,100,113),undefined);
  assert.ok(Number.isFinite(below(paths,100,123)));
  assert.equal(scene.onPath(85,109),true,"follow the register's first bend");
  assert.equal(scene.onPath(90,119),true,"follow the register's last leg");
  assert.equal(scene.onPath(74,118),false,"a shed need not have an invented walk");
  assert.equal(scene.onPath(80,225),false,"no informal river crossing");
});

test("registered walks reach the district gates without drawing shared stretches repeatedly",()=>{
  const paths=group.getObjectByName("Gravel shoulders");
  assert.ok(paths.geometry.index.count/3<30000);
  for(const b of data.buildings)for(const {path,gate,label,entrance} of b.addresses){
    if(!path?.length || Math.max(...entrance.map(Math.abs))>500 || b.siteId==="MK-001")continue;
    const [x,z]=gate;
    assert.ok(onPath(x,z),label);
  }
});

test("the valley has grass and exposed soil beyond the street texture",()=>{
  const land=group.getObjectByName("Marindi valley").material.map;
  assert.notEqual(land,group.getObjectByName("Kerbs").material.map);
  const pixels=land.image.data;
  let grass=0,clay=0;
  for(let i=0;i<pixels.length;i+=4){
    if(pixels[i+1]>pixels[i]+5)grass++;
    if(pixels[i]>pixels[i+1]+6)clay++;
  }
  assert.ok(grass>1000 && clay>1000);
});

test("the river flows west and the scenery uses finite, batched meshes",()=>{
  let meshes=0;
  group.traverse(object=>{
    if(!object.isMesh)return;
    meshes++;
    assert.ok(object.geometry.attributes.position.array.every(Number.isFinite));
  });
  assert.ok(meshes<25,"batch the street furniture and terrain");
  const {normalMap:ripples,map:current}=group.getObjectByName("Marindi River").material;
  const x=ripples.offset.x;
  update(1);
  assert.ok(ripples.offset.x>x);
  assert.ok(current && current.offset.x>0 && current.offset.x!==ripples.offset.x,
    "water colour and reflected highlights travel at different speeds");
});
