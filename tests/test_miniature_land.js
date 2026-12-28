const assert = require("node:assert/strict");
const { test } = require("node:test");
require("../data/source/atlas-2026.4.js");
require("../miniature/heights.js");
require("../miniature/land.js");

test("the land model covers all three islands and clips water to sea level", () => {
  const {atlas} = globalThis.solmara;
  const {project, height, land} = globalThis.solmaraLand(atlas, globalThis.solmaraHeights);
  const place = name => project(atlas.settlements.features.find(f => f.properties.name === name).geometry.coordinates);
  for (const name of ["Orvan", "Pyr Village", "Nor Village", "Marindi"]) {
    assert.ok(land(...place(name)), name);
    assert.ok(height(...place(name)) > 0, name);
  }
  assert.ok(height(...place("Orvan")) > height(...place("Pyr Village")));
  assert.ok(height(...project([79.824337, -10.370505])) > height(...place("Orvan")));
  const offshore = project([80.16, -10.65]);
  assert.equal(land(...offshore), false);
  assert.equal(height(...offshore), 0);
  assert.ok(place("Orvan")[0] < place("Pyr Village")[0]);
  assert.ok(place("Pyr Village")[1] > place("Orvan")[1]);
});

require("../miniature/relief.js");
require("../miniature/water.js");
const {atlas, gazetteer} = globalThis.solmara;
const before = structuredClone(gazetteer);
const old = solmaraLand(atlas, solmaraHeights, gazetteer);
const plan = solmaraLand(atlas, solmaraHeights, gazetteer, volcanicRelief);

test("the new ground fits the named places, without restoring the plateau under each house", () => {
  assert.deepEqual(plan.coast, old.coast);
  assert.deepEqual(gazetteer,before);
  assert.equal(before.features.length,415);
  assert.equal(atlas.settlements.features.length,66);
  for (const {geometry,properties} of before.features) {
    const point=plan.project(geometry.coordinates);
    assert.deepEqual(point,old.project(geometry.coordinates));
    assert.ok(plan.height(...point)>0 && old.height(...point)>0,properties.name);
    assert.ok(plan.elevation(...point)>0,properties.name);
    const [u,v]=point.map(m=>(m-plan.coord(0))/plan.step);
    const k=Math.floor(u)+Math.floor(v)*plan.size;
    const corner=u%1+v%1<=1?k:k+plan.size+1;
    const m=plan.metres;
    const slope=Math.hypot(m[corner]-m[k+1],m[corner]-m[k+plan.size])/(1000*plan.step);
    assert.ok(slope<.12,properties.name+" "+slope);
  }
  for (const {properties:{name},geometry} of atlas.settlements.features) {
    const [x,z]=plan.project(geometry.coordinates);
    const m=plan.elevation(x,z);
    if (["Fenyr","Ulmek","Orvan","Murek","Arnyr"].includes(name)) {
      assert.ok(m>=700 && m<1800,name+" "+m);
      assert.ok(m<old.elevation(x,z)-100,name);
    }
    if (["Marindi","Navaro","Carrowen Harbour","Pyr Village","Nor Village"].includes(name))
      assert.ok(m<150,name);
    const grade=Math.hypot(plan.elevation(x+.4,z)-plan.elevation(x-.4,z),
      plan.elevation(x,z+.4)-plan.elevation(x,z-.4))/800;
    assert.ok(grade<.12,name+" "+grade);
  }
});

test("three distinct volcanic summits, separated by traversable saddles", () => {
  assert.ok(plan.metres instanceof Float64Array);
  const peaks=solmaraHeights.filter(p=>[2470,3000,2410].includes(p[2]));
  assert.equal(peaks.length,3);
  for (const point of peaks) {
    const [x,z]=plan.project(point);
    const k=plan.index(x,z);
    assert.equal(plan.metres[k],point[2]);
    assert.ok(plan.elevation(x,z)>point[2]-.05*point[2]);
    for (const d of [-1,1,plan.size,-plan.size]) assert.ok(plan.metres[k+d]<point[2]);
  }
  for (const coords of [[79.82,-10.28],[79.78,-10.50]]) {
    const xy=plan.project(coords);
    assert.ok(plan.elevation(...xy)<old.elevation(...xy)*.73);
  }
  const high = grid => grid.metres.filter(h=>h>1500).length;
  assert.ok(high(plan)<high(old)*.55);
  assert.equal(Math.max(...plan.metres.filter(h=>h>0)),3000);
});

test("the eastern cirque has a steep headwall, two enclosing spurs and an open throat", () => {
  const h=plan.elevation;
  assert.ok(h(26,0)-h(28,0)>850);
  assert.ok(h(30,-5)>h(30,0)+800);
  assert.ok(h(30,6)>h(30,0)+800);
  assert.ok(h(30,0)>h(36,1) && h(36,1)>h(41,1));
  assert.ok(h(36,1)<h(36,-2) && h(36,1)<h(36,4));
});

test("Nor has a low eroded backbone behind its harbour, distinct from the larger island of Pyr",()=>{
  function high(x,z,r) {
    return Math.max(...plan.metres.filter((h,k)=>
      Math.hypot(plan.coord(k%plan.size)-x,plan.coord(Math.floor(k/plan.size))-z)<r));
  }
  const nor=high(-62,5.5,3),pyr=high(52,45,10);
  assert.ok(nor>65 && nor<160 && pyr>nor);
  const village=atlas.settlements.features.find(f=>f.properties.name==="Nor Village");
  assert.ok(plan.elevation(...plan.project(village.geometry.coordinates))<25);
});

test("western valley follows the interlocking spurs rather than a straight trench",()=>{
  const thalweg=[];
  for(let x=-4;x<12;x++) {
    let bed=Infinity,low;
    for(let j=-42;j<=-20;j++) {
      const h=plan.elevation(x,j*plan.step);
      if(h<bed) { low=j*plan.step;bed=h; }
    }
    thalweg.push(low);
  }
  assert.ok(Math.max(...thalweg)-Math.min(...thalweg)>3);
});

test("the paired ravines at the base of the headwall flank a surviving ridge",()=>{
  const h=plan.elevation;
  assert.ok(h(29,.5)>h(29,-1)+170 && h(29,.5)>h(29,1.5)+100);
});
