const assert = require("node:assert/strict");
const {test} = require("node:test");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {execFileSync} = require("node:child_process");
const source = name => JSON.parse(readFileSync(join(__dirname,"../data/country",name+".geojson"),"utf8")).features;
const output = join(__dirname,"../miniature/details.js");

test("detail bundle is reproducible and usable offline",()=>{
  const text=execFileSync(process.execPath,[join(__dirname,"../scripts/export_details.mjs")],{encoding:"utf8"});
  assert.equal(text,readFileSync(output,"utf8"));
  require(output);
  const {fields,hospital,shorePath}=solmaraDetails;
  assert.ok(fields.length>500);
  assert.deepEqual(fields,source("farmland").map(f=>({tone:f.properties.tone,ring:f.geometry.coordinates[0]})));
  assert.deepEqual(hospital,source("services").find(f=>f.properties.id==="HF-004").geometry.coordinates);
  assert.deepEqual(shorePath,source("streets").find(f=>f.properties.name==="Davesa shore path").geometry.coordinates);
});

test("roof boxes tightly span every footprint in east/south kilometres",()=>{
  require(output);
  const {roofs}=solmaraDetails;
  assert.ok(roofs.length>6000);
  let i=0;
  for(const f of source("roofs")) for(const [ring] of f.geometry.coordinates) {
    const {id,lon,lat,width,depth,angle}=roofs[i++];
    assert.equal(id,f.properties.settlementId);
    assert.ok(width>=depth && depth>0 && Math.abs(angle)<=Math.PI/2+.00001);
    const c=Math.cos(angle),s=Math.sin(angle);
    const u=[],v=[];
    for(const [x,y] of ring) {
      const dx=(x-lon)*109.45,dz=(lat-y)*110.61;
      u.push(dx*c+dz*s);
      v.push(dz*c-dx*s);
    }
    for(const [coords,span] of [[u,width],[v,depth]]) {
      assert.ok(Math.abs(Math.max(...coords)-span/2)<.00002);
      assert.ok(Math.abs(Math.min(...coords)+span/2)<.00002);
    }
  }
  assert.equal(i,roofs.length);
});

test("Marindi leaves space for the market hall and its entrance square",()=>{
  require(output);
  const [x,y]=source("services").find(f=>f.properties.id==="MK-001").geometry.coordinates;
  const town=solmaraDetails.roofs.filter(r=>r.id==="ST-0516");
  assert.ok(town.length>2100);
  for(const {lon,lat,width,depth,angle} of town) {
    const east=(lon-x)*109450,south=(y-lat)*110610;
    const c=Math.abs(Math.cos(angle)),s=Math.abs(Math.sin(angle));
    const w=500*(width*c+depth*s),d=500*(width*s+depth*c);
    assert.ok(Math.abs(east)>40+w || south>66+d || south< -42-d,[east,south]);
  }
});

test("the four-hectare Marindi parcel remains visible above the riverbank",()=>{
  require(output);
  require("../assets/atlas-data.js");
  for(const file of ["heights","land","relief","water","access","signal","model","cover"])
    require("../miniature/"+file+".js");
  const index=source("farmland").findIndex(f=>f.properties.area_id==="NAGDI-PARCEL-000006");
  assert.ok(index>=0,"missing Marindi parcel");
  const grid=solmaraModel(solmara,solmaraHeights,true);
  const {fields,dry}=solmaraCover(grid,solmaraDetails);
  const field=fields.find(f=>f.source===index);
  assert.ok(field,"the riverside field was dropped from the 3D model");
  for(const [i,[x,z]] of field.ring.entries()) {
    const [u,v]=field.ring[(i+1)%field.ring.length];
    for(let j=0;j<=100;j++) assert.ok(dry(x+(u-x)*j/100,z+(v-z)*j/100,.025));
  }
});
