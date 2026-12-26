const assert=require("node:assert/strict");
const {test}=require("node:test");
const vm=require("node:vm");
const {readFileSync}=require("node:fs");
const ctx=vm.createContext({});
for(const module of ["miniature/vendor/three/three.min","marindi/kit","marindi/palm","marindi/flight","explorer/district","explorer/navigation",
  "explorer/frontage","explorer/surface","explorer/journeys","explorer/groves"]) {
  vm.runInContext(readFileSync(require.resolve("../"+module+".js"),"utf8"),ctx);
}
const {marindiDistrict:raw,THREE:T}=ctx;
const data=ctx.explorerDistrict(raw);
const surface=ctx.explorerSurface(T,data);
const nav=ctx.explorerNavigation(data,surface,ctx.explorerFootprintVisible);
const paths=ctx.explorerJourneys(data,nav);
const facades=ctx.explorerFrontages(T,data,surface.ground);
const trees=ctx.explorerGroves(T,ctx.MarindiKit(T),data,surface,nav);
nav.obstacles.push(...trees.userData.trunks,...facades.userData.poles);
test("the flight from the overview joins the original aisle and finishes within waving distance",()=>{
  const start={x:-270,z:375,height:87,pitch:-.16,yaw:.69};
  const tour=ctx.explorerTour(start,surface);
  const first=tour.at(0,1.6);
  assert.equal(first.x,start.x);
  assert.equal(first.yaw,start.yaw);
  let prev=first;
  for(let i=1;i<=tour.length*30;i++){
    const frame=tour.at(i/30,1.6);
    assert.ok(nav.inside(frame.x,frame.z));
    assert.ok(frame.height>1.4);
    assert.ok(Math.hypot(frame.x-prev.x,frame.z-prev.z)<3);
    assert.ok(Math.abs(frame.yaw-prev.yaw)<.06);
    if(frame.height<4)assert.ok(nav.can(frame.x,frame.z,"walk"));
    prev=frame;
  }
  assert.ok(prev.z< -4 && prev.z> -7);
  assert.equal(prev.title,"Elvessa Corgan");
});
test("the address extension is optional and its doors share the original coordinate frame",()=>{
  const bare={buildings:raw.buildings,roads:raw.roads};
  assert.equal(ctx.explorerDistrict(bare).buildings.length,bare.buildings.length);
  assert.equal(data.buildings.length,raw.buildings.length+(raw.additionalBuildings?.length||0));
  assert.equal(data.roads.length,raw.roads.length+(raw.lanes?.length||0));
  if(data.addressVersion){
    const door=nav.doors.find(d=>d.id===data.home.addressId);
    assert.ok(door.gate && door.path.length);
    assert.equal(nav.search(door.doorId)[0].id,door.id);
    assert.ok(nav.doors.some(d=>d.building.generated));
    assert.equal(new Set(nav.doors.map(d=>d.doorId)).size,nav.doors.length);
  }
});
test("an exact numbered service address outranks another building's longer number",()=>{
  const service=nav.doors.find(d=>d.siteId==="SC-001");
  assert.equal(nav.search(service.address)[0].id,service.id);
  assert.equal(nav.search(service.address.split(",")[0])[0].id,service.id);
});
test("three featured locations and each searchable door have a legal point to stand",()=>{
  assert.equal(nav.doors.length,data.buildings.flatMap(b=>b.addresses).filter(d=>nav.inside(...d.entrance)).length);
  for(const d of nav.doors){
    const p=nav.arrival(d,facades.userData.entrances.get(d.building.id));
    assert.ok(nav.can(p.x,p.z,"walk"),d.title);
  }
  assert.equal(nav.pick(0,0).siteId,"MK-001");
  assert.ok(nav.search("4 Orchard Lane").some(d=>d.id===data.home.addressId));
  assert.ok(nav.can(0,-6,"walk"));
});
test("guided walk and each local drive enter from the right direction and end outside the hall",()=>{
  for(const [name,path] of Object.entries(paths)){
    const info=data.journeys[name];
    const walk=info.mode==="walk";
    assert.ok(path.length>300);
    for(let i=0;i<path.length;i+=.5){
      const p=path.at(i);
      assert.ok(nav.can(p.x,p.z,info.mode,info.closed.length>0),name+" at "+i+" "+JSON.stringify(p));
    }
    const start=path.at(0),last=path.at(path.length);
    if(walk) {
      assert.equal(start.x,data.home.stop[0]);
      assert.ok(last.z>18 && last.z<35 && Math.abs(last.x)<2);
    }else{
      assert.ok(Math.max(Math.abs(start.x),Math.abs(start.z))>485);
      assert.ok(Math.hypot(last.x,last.z)<80);
      assert.equal(path.nearest(nav.bridge.x,nav.bridge.z).distance<5,!info.closed.length);
      const car=path.at(path.length*.56);
      const onRoad=nav.road(car.x,car.z);
      assert.ok(onRoad.distance>1.5 && onRoad.distance<2.6,"use the travel lane");
    }
  }
});
test("seeded roadside planting keeps trunks off houses, carriageways and water",()=>{
  const trunks=trees.userData.trunks;
  assert.ok(trunks.length>500);
  for(const {x,z} of trunks){
    assert.ok(surface.sampleBank(x,z)>15);
    assert.ok(!nav.pick(x,z,.35));
    assert.ok(nav.road(x,z).distance>3);
  }
  assert.ok(trees.children.length<500);
  assert.ok(trees.children.some(m=>m.isInstancedMesh));
  const palms=trees.children.filter(m=>m.name==="Coconut palms");
  assert.ok(palms.length);
  trees.userData.setDetail(0,0,180);
  const wide=palms.map(m=>m.geometry.attributes.position.count);
  trees.userData.setDetail(trunks[0].x,trunks[0].z,0);
  assert.ok(palms.some((m,i)=>m.geometry.attributes.position.count>wide[i]));
});
