const test=require("node:test");
const assert=require("node:assert/strict");
require("../assets/country-data.js");
require("../assets/atlas-data.js");
for(const module of ["land","water","relief","heights","details"]) require("../miniature/"+module+".js");
require("../marindi/flight.js");
require("../marindi/streets.js");
require("../marindi/valley.js");

test("the flight goes from cloud level through the unobstructed centre aisle to Stall 12",()=>{
  const flight=MarindiFlight();
  assert.ok(flight.at(0).eye[1]>2000);
  const end=flight.at(flight.duration);
  assert.ok(end.eye[2]<-5 && end.eye[2]>-7.5);
  assert.ok(Math.abs(end.look[1]-1.51)<.2);
  assert.equal(flight.chapters.at(-1).title,"Elvessa Corgan");
  let previous=flight.at(0);
  for(let i=1;i<=flight.duration*60;i++) {
    const {eye,look,fov}=flight.at(i/60);
    assert.ok([...eye,...look,fov].every(Number.isFinite));
    const [x,y,z]=eye;
    assert.ok(y>1.3);
    if(z<22) assert.ok(Math.abs(x)<2 && y<5);
    assert.ok(Math.hypot(...eye.map((v,k)=>v-previous.eye[k])) < 0.045*Math.max(3,Math.hypot(...eye)));
    previous={eye};
  }
});

test("Elvessa, business, premises and location join to the same market",()=>{
  const valley=MarindiGeography(solmaraCountry,solmara,solmaraHeights,solmaraDetails);
  const {site,stall,owner,business}=valley;
  assert.equal(owner.name,"Elvessa Corgan");
  assert.ok(owner.siteIds.includes(site.id));
  assert.equal(business.premisesId,stall.id);
  assert.equal(stall.unit,"Stall 12");
  assert.equal(stall.siteId,site.id);
  assert.deepEqual(valley.local([site.longitude,site.latitude]),[0,0]);
  assert.equal(valley.ground(0,0),0);
  assert.ok(valley.roofs.length>2100);
  assert.ok(valley.fields.length>500);
  assert.ok(valley.streams.length>0);
  const flight=MarindiFlight();
  for(let i=0;i<flight.duration*10;i++){
    const [x,y,z]=flight.at(i/10).eye;
    assert.ok(y>valley.ground(x,z)+1.2);
  }
});

test("the valley uses Marindi streets and keeps a clear market plaza",()=>{
  const fs=require("node:fs");
  const streets=JSON.parse(fs.readFileSync(require.resolve("../data/country/streets.geojson"))).features;
  const source=streets.filter(f=>f.geometry.coordinates.every(([x,y])=>Math.abs(x-79.191)<.02 && Math.abs(y+10.333)<.02));
  assert.deepEqual(marindiStreets,source.map(f=>[f.properties.name,f.geometry.coordinates]));
  assert.ok(marindiStreets.length>10);
});

test("the two regional roads bridge the channel outside Lake Indara",()=>{
  const area=MarindiGeography(solmaraCountry,solmara,solmaraHeights,solmaraDetails);
  assert.equal(area.crossings.length,2);
  assert.equal(area.onLake(-1500,240),true);
  assert.equal(area.onLake(0,0),false);
  for(const {x,z,yaw} of area.crossings) {
    assert.ok(!area.onLake(x,z));
    assert.ok(Math.abs(x-z*Math.tan(yaw))<.01);
    assert.ok(z>200&&z<270);
  }
  assert.ok(area.crossings.some(c=>c.x<0)&&area.crossings.some(c=>c.x>0));
});

test("portrait framing keeps the stall number in shot with no change of lens at a chapter mark",()=>{
  const flight=MarindiFlight(), aspect=390/844;
  const frame=flight.at(43,aspect);
  assert.ok(2*aspect*(frame.eye[2]+8.4)*Math.tan(frame.fov*Math.PI/360)>3.42);
  for(const {time} of flight.chapters.slice(1)) {
    assert.ok(Math.abs(flight.at(time-.001,aspect).fov-flight.at(time,aspect).fov)<.01);
  }
});

test("the public way and channel stay clear of street trees",()=>{
  const area=MarindiGeography(solmaraCountry,solmara,solmaraHeights,solmaraDetails);
  for (const [x,z] of [[-160,14],[-36,243],[-1600,230],[0,0],[280,235]]) {
    assert.equal(area.canPlant(x,z,3),false);
  }
  assert.equal(area.canPlant(88,-90,3),true);
});

test("the beans stop at the buyer in Marindi, before the separate bank visit",()=>{
  const area=MarindiGeography(solmaraCountry,solmara,solmaraHeights,solmaraDetails);
  assert.deepEqual(area.consignment.map(e=>e.id),["E-015","E-048","E-016"]);
  assert.equal(area.consignment.at(-1).siteId,area.site.id);
});

test("traffic uses the street network and keeps out of the market and river",()=>{
  const area=MarindiGeography(solmaraCountry,solmara,solmaraHeights,solmaraDetails);
  require("../marindi/traffic.js");
  const routes=MarindiTraffic(area);
  assert.ok(routes.length>=8);
  for(const trip of routes) {
    for(let i=0;i<431;i++){
      const {x,y,z,yaw}=trip.at(i*.1);
      assert.ok([x,y,z,yaw].every(Number.isFinite));
      assert.ok(Math.abs(x)>46||Math.abs(z)>74);
      assert.ok(Math.abs(z-243)>35||x>400);
      assert.equal(y,area.ground(x,z));
      assert.equal(area.canPlant(x,z,0),false);
    }
    const a=trip.at(4),b=trip.at(5);
    assert.ok(Math.hypot(a.x-b.x,a.z-b.z)>1);
  }
});

test("the lake chapter flies over the water before banking towards the road crossing",()=>{
  const area=MarindiGeography(solmaraCountry,solmara,solmaraHeights,solmaraDetails);
  const flight=MarindiFlight();
  const [x,,z]=flight.at(7).eye;
  assert.ok(area.onLake(x,z));
  const eye=flight.at(16).eye;
  assert.ok(area.crossings.some(point=>Math.hypot(point.x-eye[0],point.z-eye[2])<20));
});
