const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
require("../explorer/navigation.js");
require("../orchard/route.js");
require("../orchard/district.js");
const d=orchardDistrict;
const street=orchardRoute(d);
test("The short walk is two hundred metres and ends at the gate at number 6",()=>{
  assert.ok(Math.abs(street.route.length-200)<.001);
  assert.deepEqual(street.route.points.at(-1),street.six.gate);
  assert.deepEqual(street.four.entrance,[d.home.x,d.home.z]);
  assert.deepEqual(street.jade.entrance,[-443.82,-147.3]);
  assert.ok(street.route.nearest(-449,-164).distance<.1);
  assert.ok(street.route.nearest(-425.54,-136.38).distance<.1);
  assert.ok(street.route.nearest(-478.08,-173.09).distance<.1);
  assert.ok(street.stops.every((s,i)=>s.metres>=0 && (!i||s.metres>street.stops[i-1].metres)));
});
test("A changed gate, approach or road must be reviewed before installing a district",()=>{
  for(const field of ["gate","path","ring"]){
    const c=structuredClone(d);
    const b=c.buildings.find(b=>b.label==="4 Orchard Lane");
    if(field==="gate")b.gate[0]+=2;
    else b[field][1][0]+=3;
    assert.throws(()=>orchardRoute(c),/Orchard Lane/);
  }
  assert.throws(()=>orchardRoute({...d,roads:d.roads.filter(r=>r.name!=="School Lane")}),/School Lane/);
  assert.throws(()=>orchardRoute({...d,buildings:d.buildings.filter(b=>b!==street.jade)}),/38 Jade/);
});
test("The door join survives regenerated IDs and reordered buildings",()=>{
  const changed=structuredClone(d);
  changed.buildings.reverse().forEach(b=>b.doorId="new"+b.id);
  assert.equal(orchardRoute(changed).four.doorId,"new"+d.home.buildingId);
});
test("Crop is derived reproducibly and detects physical drift even with the same edition",async()=>{
  const {crop,compare,parse}=await import("../orchard/refresh.mjs");
  const original=parse(fs.readFileSync(require.resolve("../explorer/district.js"),"utf8"));
  const c=crop(original);
  assert.ok(c.buildings.length<original.buildings.length);
  assert.ok(c.roads.some(r=>r.name==="Orchard Lane"));
  assert.deepEqual(compare(c,structuredClone(c)),[]);
  const moved=structuredClone(c);
  moved.buildings.find(b=>b.label==="38 Jade Way").entrance[0]+=1.5;
  assert.ok(compare(c,moved).some(e=>e.includes("38 Jade Way")));
  assert.throws(()=>parse("globalThis.marindiDistrict = alert(1);"),/JSON/);
});
test("Terrain interpolation stays in Atlas metres and movement respects rotated barriers",()=>{
  const {ground,clear}=street;
  const {x,z,heights,cols,step}=d.terrain;
  assert.ok(Math.abs(ground(x+step*6,z+step*18)-heights[6+18*cols])<.00001);
  assert.equal(clear(-449,-164,.25),true);
  assert.equal(clear(-444,-173,.25),false);
  street.blocks.push({x:-449,z:-164,w:.5,d:4,yaw:Math.PI/2});
  assert.equal(clear(-448,-164,.25),false);
  assert.equal(clear(-449,-163,.25),true);
});
test("Hand-placed doors, ordered walls and label uniqueness survive re-import or stop explicitly",()=>{
  for(const name of ["6 Orchard Lane","4 Orchard Lane","38 Jade Way"]){
    for(const mutate of [b=>b.ring.push(b.ring.shift()),b=>b.ring[2][1]+=.8,b=>b.floors=2]){
      const next=structuredClone(d);
      mutate(next.buildings.find(b=>b.label===name));
      assert.throws(()=>orchardRoute(next),new RegExp(name));
    }
    const next=structuredClone(d);
    next.buildings.unshift({...next.buildings[0],label:name});
    assert.throws(()=>orchardRoute(next),new RegExp(name));
  }
});
test("A duplicate source ID cannot hide a change and the housing edition is tracked",async()=>{
  const {compare,crop}=await import("../orchard/refresh.mjs");
  const duplicate=structuredClone(d);
  duplicate.buildings.unshift({...duplicate.buildings[0],label:"4 Orchard Lane"});
  assert.throws(()=>compare(d,duplicate),/Duplicate/);
  const c=crop({...d,housingVersion:"future"});
  assert.equal(c.housingVersion,"future");
  assert.ok(compare(d,c).includes("housingVersion"));
});
test("A moved junction or a walk inside a building needs attention",()=>{
  const junction=structuredClone(d);
  for(const r of junction.roads)for(const p of r.points){
    if(String(p)==="-425.54,-136.38")p[0]+=2;
  }
  assert.throws(()=>orchardRoute(junction),/junction/);
  const curve=structuredClone(d);
  curve.roads.find(r=>r.name==="School Lane" && String(r.points[0])==="-425.54,-136.38" &&
    String(r.points[1])==="-424.03,-159.05").points.splice(1,0,[-426,-149]);
  assert.ok(orchardRoute(curve).route.points.some(p=>String(p)==="-426,-149"));
  const off=structuredClone(d);
  const six=off.buildings.find(b=>b.label==="6 Orchard Lane");
  six.path[4]=[-464,-172];
  off.roads.find(r=>r.name==="Orchard Lane" && String(r.points[0])===String(six.gate)).points[3]=six.path[4];
  assert.throws(()=>orchardRoute(off),/obstructed/);
});
test("Housing profiles drive neighbouring roof materials and flag conflicting hero roofs",()=>{
  const sample=structuredClone(d);
  const row=sample.buildings.find(b=>b.label==="30 Iris Way");
  row.housing={id:row.id,roof:"metal"};
  const model=orchardSurroundings(sample,orchardRoute(sample));
  assert.equal(model.find(b=>b.id===row.id).roof,"metal");
  assert.ok(!model.some(b=>b.label==="4 Orchard Lane"));
  assert.equal(row.roof,"concrete");
  const home=sample.buildings.find(b=>b.label==="4 Orchard Lane");
  home.housing={id:"B-0516-10584",roof:"tile",form:"gable"};
  assert.throws(()=>orchardRoute(sample),/4 Orchard Lane/);
});
test("the register and housing keys survive the round trip, even for an infill door",()=>{
  assert.ok(d.housingVersion);
  assert.equal(new Set(d.buildings.map(b=>b.housing.id)).size,d.buildings.length);
  const c=structuredClone(d);
  c.buildings.find(b=>b.label==="38 Jade Way").addressId="another-door";
  assert.throws(()=>orchardRoute(c),/38 Jade Way/);
});
test("a read-only check on stdin reports all three editions and individual changed records",()=>{
  const {spawnSync}=require("node:child_process");
  function check(input){
    return spawnSync(process.execPath,[require.resolve("../orchard/refresh.mjs"),"--check","-"],
      {input:JSON.stringify(input),encoding:"utf8"});
  }
  const ok=check(d);
  assert.equal(ok.status,0,ok.stderr);
  assert.equal(ok.stderr,"");
  for(const name of ["version","addressVersion","housingVersion"])assert.ok(ok.stdout.includes(d[name]),name);
  const changed=structuredClone(d);
  changed.buildings.find(b=>b.label==="30 Iris Way").housing.finish="#ffffff";
  const stale=check(changed);
  assert.equal(stale.status,1);
  assert.match(stale.stderr,/Changed Atlas records\n30 Iris Way /);
  assert.equal(stale.stdout,"");
});
