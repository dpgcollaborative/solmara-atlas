import {test} from "node:test";
import assert from "node:assert/strict";
import "../data/field/explorer/district.js";
import "../explorer/navigation.js";
import "./mobility.js";

const d=explorerDistrict(marindiDistrict);
const river=explorerPath(d.river);
const water=(x,z)=>river.nearest(x,z).distance<14 && !d.bridges.some(b=>
  Math.abs((x-b.x)*Math.cos(b.yaw)-(z-b.z)*Math.sin(b.yaw))<b.width/2+1.5);
const surface={water,ground:()=>0};
const nav=worldMobility(d,surface);
const {drive,walk,crossing,ride}=nav.paths;

function replay(path,mode,network=nav) {
  let prev=path.at(0);
  for(let m=0;m<path.length+1;m++){
    const p=path.at(m);
    assert.ok(network.free(p.x,p.z,mode),mode+" blocked at "+JSON.stringify(p));
    assert.ok(Math.hypot(p.x-prev.x,p.z-prev.z)<=1.00001);
    if(m){
      const q=network.move(prev.x,prev.z,p.x-prev.x,p.z-prev.z,mode);
      assert.ok(Math.hypot(p.x-q.x,p.z-q.z)<1e-6);
    }
    prev=p;
  }
}

test("Orchard to the registered south door, then up the central aisle to Stall 12",()=>{
  assert.equal(d.addressVersion,"2026.8-A3");
  assert.equal(d.housingVersion,"2026.8-H2");
  assert.deepEqual(walk.points,d.journeys.walk.points);
  replay(walk,"walk");
  const door=d.buildings.find(b=>b.siteId==="MK-001").addresses[0];
  assert.deepEqual(walk.points.at(-1),door.entrance);
  const p=nav.move(...door.entrance,.1,-23,"walk");
  assert.ok(Math.hypot(p.x,p.z+5)<1e-6);
  assert.ok(!nav.free(7,3,"walk"));
  assert.ok(!nav.free(0,-10,"walk"));
  assert.ok(!nav.free(30,18,"walk"));
  assert.ok(nav.free(30,8,"walk"));
  assert.ok(nav.free(30,30,"walk"));
  assert.ok(!nav.free(0,0,"bike"));
  assert.ok(!nav.free(0,28,"drive"));
});

test("bridge tours stay on real public roads and the noded square",()=>{
  const island=d.bridges.find(b=>b.name==="Island Road");
  const salvet=d.bridges.find(b=>b!==island);
  for(const [path,mode] of [[drive,"drive"],[crossing,"drive"],[ride,"bike"]]){
    replay(path,mode);
    assert.ok(path.nearest(island.x,island.z).distance<.01);
    for(let i=0;i<path.length;i++){
      const p=path.at(i);
      assert.ok(Math.abs(p.x)>36 || p.z<=-40 || p.z>=64);
    }
  }
  assert.ok(drive.nearest(salvet.x,salvet.z).distance<.01);
  assert.ok(drive.nearest(0,69).distance<.1);
  assert.ok(crossing.at(0).z>island.z && crossing.at(crossing.length).z<70);
  const back=nav.route(drive.at(drive.length),drive.at(0),"drive");
  assert.ok(Math.abs(back.length-drive.length)<.01);
  replay(back,"drive");
});

test("project to road tangents, use partial edges and respect separated components",()=>{
  const p=nav.snap(290,240,"drive");
  assert.ok(nav.free(p.x,p.z,"drive"));
  assert.ok(Math.abs(Math.tan(p.yaw)+Math.tan(d.bridges[0].yaw))<.001);
  const path=nav.route(drive.at(10),drive.at(35),"drive");
  assert.ok(Math.abs(path.length-25)<.01);
  const ring=nav.snap(0,0,"drive");
  assert.ok(nav.free(ring.x,ring.z,"drive") && Math.abs(ring.x)>40);
  const lane=d.roads.find(r=>r.kind==="path" && r.points[0][0]===-438.36);
  const [x,z]=lane.points[0];
  const home=nav.route({x,z},walk.at(walk.length),"walk");
  assert.ok(home && home.nearest(x,z).distance<.01);
  replay(home,"walk");
  const isolated={name:"spur",width:6,kind:"street",points:[[-360,410],[-360,430]]};
  const separate=worldMobility({...d,roads:[...d.roads,isolated]},surface);
  assert.equal(separate.route({x:-360,z:420},drive.at(0),"drive"),null);
});

test("large steps stop at banks, buildings, trunks, world edges and slide along walls",()=>{
  const h=d.buildings.find(b=>b.id===d.home.buildingId);
  assert.ok(!nav.free(...h.ring[0],"walk"));
  assert.ok(!nav.free(-450,-173,"bike"));
  assert.ok(nav.move(-450,-165,0,-40,"walk").z>-169);
  assert.ok(!nav.free(0,242,"walk"));
  assert.ok(nav.move(0,200,0,85,"bike").z<229);
  assert.ok(nav.move(-480,499,0,100,"walk").z<=500);
  const p=nav.move(0,12,8,-9,"walk");
  assert.ok(p.x<=3.9 && p.x>=2 && Math.abs(p.z-3)<.001);
  nav.obstacles.push({x:-360,z:420,radius:.4});
  assert.ok(!nav.free(-360,420,"walk"));
  assert.ok(nav.move(-370,420,20,0,"bike").x<-360);
});

test("join A3 lane crossings at grade and retain both registered market approaches",()=>{
  const lane=nav.roads.find(r=>r.id==="R-A2-0516-00456");
  const start=lane.path.at(lane.path.length/2);
  const market=d.buildings.find(b=>b.siteId==="MK-001");
  const [main,atm]=market.addresses;
  const [x,z]=atm.entrance;
  const path=nav.route(start,{x,z},"walk");
  assert.ok(path,"Juniper Way crosses Market Street between vertices");
  assert.ok(path.nearest(471.248,-212.057).distance<.01);
  assert.ok(path.nearest(x,z).distance<.01);
  replay(path,"walk");
  assert.deepEqual(crossing.points.at(-1),main.path.at(-1));
});

test("each in-bounds registered address has a legal walking projection",()=>{
  let count=0;
  for(const a of d.buildings.flatMap(b=>b.addresses)){
    if(a.entrance.some(x=>Math.abs(x)>500))continue;
    const p=nav.snap(...a.entrance,"walk");
    assert.ok(nav.free(p.x,p.z,"walk"),a.doorId);
    count++;
  }
  assert.ok(count>0);
});

test("centimetre-rounded A3 crossings introduce no spurious turns on Island Road",()=>{
  for(const path of [ride,drive,crossing]){
    let previous;
    for(let i=1;i<path.points.length;i++){
      const [x,z]=path.points[i-1],[u,v]=path.points[i];
      assert.ok(Math.hypot(u-x,v-z)>.01,"duplicate near "+[x,z]);
      const yaw=Math.atan2(u-x,z-v);
      if(previous!==undefined && x>80 && z>75){
        assert.ok(Math.cos(previous-yaw)>.999,"false turn near "+[x,z]);
      }
      previous=yaw;
    }
  }
});

// Extend the archived, clipped Island Road with its own inbound journey.
// Exercise the wider play boundary without depending on the optional artefact.
function valley(){
  const points=d.journeys.open.points.filter(([x])=>x>600 && x<1500);
  const roads=[...d.roads,
    {name:"Island Road",width:9,kind:"alignment",points:[[262.67,-600],[356.85,-797.78]]},
    {name:"Hospital Road",width:6,kind:"street",points:[[356.85,-797.78],[548.85,-818.59]]},
    {name:"Island Road",width:9,kind:"alignment",points:[[1580,1332.77],...points,[600,506.12]]},
    {name:"West",width:6,kind:"street",points:[[-1625,-900],[-950,-900]]},
    {name:"Crossing",width:2.4,kind:"lane",points:[[-1210,-1200],[-1210,-700]]},
    {name:"Access",width:1.5,kind:"link",points:[[-1340,-899.996],[-1370,-800]]}
  ];
  const wall={ring:[[-1060,880],[-1060,930],[-1049,930],[-1049,880]]};
  const hospital={siteId:"HF-002",path:[[545.65,-832.37],[548.85,-818.59]],
    ring:[[507.63,-829.35],[545.74,-830.5],[545.01,-846.04],[506.93,-844.26]]};
  return worldMobility({...d,roads,region:{half:1500,halo:125},buildings:[...d.buildings,wall,hospital]},surface);
}

test("the valley drive crosses three map squares and Island Road bridge to the east ring",()=>{
  assert.equal(nav.paths.valley,undefined);
  const region=valley(),path=region.paths.valley;
  assert.ok(path && path.length>1800);
  replay(path,"drive",region);
  assert.deepEqual(path.points.at(-1),crossing.points.at(-1));
  assert.ok(path.nearest(1454.96,1227.31).distance<.01);
  assert.ok(path.nearest(287.62,242.62).distance<.01);
  const squares=new Set();
  for(let m=0;m<path.length;m++){
    const p=path.at(m);
    squares.add([p.x,p.z].map(v=>Math.floor((v+500)/1000)).join(","));
  }
  assert.equal(squares.size,3);
  for(const name of ["drive","walk","ride","crossing"]){
    // Extending clipped edges can change projections below bake precision.
    const before=nav.paths[name],after=region.paths[name];
    assert.ok(Math.abs(before.length-after.length)<.01);
    for(let i=0;i<before.length;i++){
      const a=before.at(i),b=after.at(i);
      assert.ok(Math.hypot(a.x-b.x,a.z-b.z)<.01);
    }
  }
  const hospital=region.paths.hospital;
  assert.ok(hospital && hospital.length>1250);
  replay(hospital,"bike",region);
  assert.deepEqual(hospital.points[0],walk.points[0]);
  assert.ok(hospital.nearest(548.85,-818.59).distance<.01);
});

test("remote at-grade crossings and rounded A4 links stop before the halo",()=>{
  const region=valley();
  assert.ok(region.free(-1500,-900,"drive"));
  assert.ok(!region.free(-1500.01,-900,"walk"));
  const p=region.snap(-1490,-898,"drive");
  assert.ok(Math.hypot(p.x+1490,p.z+900)<.01);
  const path=region.route({x:-1370,z:-800},{x:-1210,z:-1200},"walk");
  assert.ok(path && path.nearest(-1340,-900).distance<.01);
  assert.ok(path.nearest(-1210,-900).distance<.01);
  replay(path,"walk",region);
  assert.ok(region.move(-1490,-900,-120,0,"drive").x>=-1500);
  assert.ok(region.move(-1110,890,180,0,"bike").x<-1060);
});

test("collision work stays local as the host appends distant trees, poles and sockets",()=>{
  const region=valley();
  let reads=0;
  for(let i=0;i<30000;i++){
    region.obstacles.push({get x(){reads++;return -1200+i%80},z:-1300+i%130,radius:.4});
  }
  assert.ok(region.free(1300,-1310,"walk"));
  reads=0;
  for(const [x,radius] of [[1300,.35],[1340,.4],[1380,1.55]]){
    region.obstacles.push({x:x-.1,z:-1300,radius});
    assert.ok(!region.free(x+.1,-1300,"walk"));
    const p=region.move(x,-1310,0,20,"walk");
    assert.ok(p.z< -1300);
  }
  assert.equal(reads,0);
});

test("switching to a vehicle from open land stays on the accessible side of walls and banks",()=>{
  const walls=[{ring:[[94,-100],[94,-74],[98,-74],[98,-100]]}];
  const roads=[80,103,145].map(x=>({kind:"street",name:"road",width:6,points:[[x,-160],[x,-50]]}));
  const map=worldMobility({...d,roads,buildings:walls},{water:x=>x>110&&x<118});
  assert.equal(map.snap(93,-90,"drive").x,80);
  assert.equal(map.snap(119,-90,"drive").x,145);
  assert.ok(!map.snap(115,-90,"drive"));
  assert.equal(map.move(119,-90,-50,0,"walk").x>=118,true);
  assert.equal(map.route({x:119,z:-90},{x:145,z:-125},"drive").at(0).x,145);
});
