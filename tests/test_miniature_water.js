const assert = require("node:assert/strict");
const { test } = require("node:test");
require("../data/source/atlas-2026.4.js");
require("../miniature/heights.js");
require("../miniature/land.js");
require("../miniature/relief.js");
require("../miniature/water.js");

const { atlas, gazetteer } = globalThis.solmara;

function checkDrainage({ metres, coast, size, step, water }) {
  const { downstream, area, lakes } = water;
  const lake = new Uint8Array(metres.length);
  for (const [i, { cells }] of lakes.entries()) {
    for (const k of cells) lake[k] = i+1;
  }
  let catchment = 0, outlets = 0;
  for (let k=0; k<metres.length; k++) {
    const next = downstream[k];
    if (coast[k]<0 && !lake[k]) {
      assert.equal(next,-1);
      outlets += area[k];
      continue;
    }
    catchment += step*step;
    assert.ok(next>=0 && next!==k);
    assert.ok(Math.abs(k%size-next%size)<=1 && Math.abs(k-next)<=size+1);
    if (lake[k] && lake[k]===lake[next]) assert.equal(metres[k],metres[next]);
    else assert.ok(metres[k]>metres[next], `uphill drainage at ${k} to ${next}`);
    assert.ok(area[k] <= area[next]);
  }
  assert.ok(Math.abs(outlets-catchment)<1e-6);
}

test("a closed depression drains over its low sill without cutting the rim", () => {
  const size=11, step=.1, coord=i=>(i-5)*step;
  const coast=Float32Array.from({ length:size*size }, (_,k) =>
    Math.max(Math.abs(k%size-5),Math.abs(Math.floor(k/size)-5))>4 ? -.2 : .2);
  const metres=Float64Array.from(coast,c=>c>0 ? 120 : 0);
  const centre=60;
  metres[centre]=2;
  for (let k=1; k<=4; k++) metres[centre+k]=30;
  const grid={metres,coast,size,step,coord,places:[]};
  const empty={features:[]};
  grid.water=solmaraWater(grid,{ lakes:empty, rivers:empty });
  checkDrainage(grid);
  assert.equal(grid.water.downstream[centre],centre+1);
  assert.ok(metres[centre]>2 && metres[centre]<30, "balance fill and incision");
  assert.equal(metres[centre-1],120);
});

let country;
function proposal() {
  return country ??= solmaraLand(atlas,solmaraHeights,gazetteer,volcanicRelief);
}

test("the two atlas lakes each feed one river reaching the sea", () => {
  const grid=proposal();
  const { water, coast, metres, index }=grid;
  checkDrainage(grid);
  assert.deepEqual(water.lakes.map(l=>l.name),atlas.lakes.features.map(l=>l.properties.name));
  for (const {cells, level, outlet} of water.lakes) {
    assert.ok(level>0 && cells.length>20);
    const mask=new Set(cells);
    assert.deepEqual(cells.filter(k=>!mask.has(water.downstream[k])),[outlet]);
    for (const k of cells) {
      assert.ok(coast[k]<0);
      assert.equal(metres[k],level);
      assert.ok(Math.abs(water.lakeLevels[k]-level)<1e-4);
    }
    assert.ok(water.rivers.some(line=>mask.has(index(...line.at(-1)))), "lake inflow");
    assert.ok(water.rivers.some(line=>index(...line[0])===outlet), "lake outlet");
    let k=outlet;
    while (water.downstream[k]>=0) k=water.downstream[k];
    assert.ok(coast[k]<0 && metres[k]===0);
  }
});

test("mapped reaches bend between grid vertices, join exactly and run downhill across facets", () => {
  const { water, height, index, coast, step }=proposal();
  const starts=new Set(water.rivers.map(line=>line[0].join()));
  const junctions=new Set();
  let mouths=0, headwaters=0, bends=0;
  for (const [r,line] of water.rivers.entries()) {
    const areas=water.riverAreas[r];
    assert.equal(areas.length,line.length);
    assert.ok(line.length>=2);
    if (starts.has(line.at(-1).join())) junctions.add(line.at(-1).join());
    else {
      assert.ok(coast[index(...line.at(-1))]<0, "orphan reach");
      if (height(...line.at(-1))===0) mouths++;
    }
    if (height(...line[0])>3) headwaters++;
    let last=height(...line[0]);
    for (let i=1; i<line.length; i++) {
      const [x,z]=line[i-1],[u,v]=line[i];
      assert.ok(areas[i]>=areas[i-1]);
      if (Math.abs(x/step-Math.round(x/step))>1e-4) bends++;
      for (let j=1; j<=10; j++) {
        const h=height(x+(u-x)*j/10,z+(v-z)*j/10);
        assert.ok(h<=last+1e-5,`uphill reach ${r} at ${i} from ${last} to ${h}`);
        last=h;
      }
    }
  }
  assert.ok(junctions.size>15 && mouths>20 && headwaters>5);
  assert.ok(bends>100,"avoid grid-aligned waterways");
});

test("river channels leave the centre of each named place dry", () => {
  const { project,water }=proposal();
  for (const f of gazetteer.features) {
    const [x,z]=project(f.geometry.coordinates);
    for (const line of water.rivers) for (let i=1;i<line.length;i++) {
      const [a,b]=line[i-1],[u,v]=line[i],dx=u-a,dz=v-b;
      const t=Math.max(0,Math.min(1,((x-a)*dx+(z-b)*dz)/(dx*dx+dz*dz)));
      assert.ok(Math.hypot(x-a-dx*t,z-b-dz*t)>.15,f.properties.name);
    }
  }
});

test("the Corgans, Riverside Primary and Marindi market stay on the north bank", () => {
  const { project,water }=proposal();
  const rows=require("node:fs").readFileSync(require.resolve("../data/country/locations.csv"),"utf8").split("\n");
  for (const id of ["HH-0000001","SC-002","MK-001"]) {
    const [,lon,lat]=rows.find(row=>row.startsWith(id+",")).split(",");
    const [x,z]=project([+lon,+lat]);
    const crossings=[];
    for (const line of water.rivers) for (let i=1;i<line.length;i++) {
      const [a,b]=line[i-1],[u,v]=line[i];
      if ((a>x)!==(u>x)) crossings.push(b+(x-a)*(v-b)/(u-a)-z);
    }
    assert.ok(crossings.some(d=>d>.1 && d<.65),id);
  }
});

test("dry-season rivers remain connected and rain activates short streams on Pyr", () => {
  const { water,coast,index }=proposal();
  const { rivers,seasonal }=water;
  assert.equal(seasonal.length,rivers.length);
  const dry=rivers.filter((line,i)=>!seasonal[i]);
  const starts=new Set(dry.map(line=>line[0].join()));
  assert.ok(dry.length>30 && dry.length<rivers.length);
  for (const line of dry) {
    const end=line.at(-1);
    assert.ok(starts.has(end.join()) || coast[index(...end)]<0,"dry-season gap");
  }
  const pyr=rivers.filter((line,i)=>seasonal[i] && line[0][0]>43 && line[0][1]>40);
  assert.ok(pyr.some(line=>line.length>=4));
});
