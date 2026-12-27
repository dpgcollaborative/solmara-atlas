const assert = require("node:assert/strict");
const { before,test } = require("node:test");
require("../assets/atlas-data.js");
for (const name of ["heights","land","relief","water","access","signal","model"]) {
  require("../miniature/"+name+".js");
}

const data=globalThis.solmara;
const grid=solmaraModel(data,solmaraHeights,true);
const { project,index,metres,water }=grid;
const cell=ll=>index(...project(ll));
let graph,nodes,reaches,hydrography,reachId;
before(async()=>{
  ({hydrography,reachId}=await import("../scripts/hydrography.mjs"));
  graph=hydrography(data,grid);
  nodes=new Map(graph.water_nodes.map(f=>[f.properties.node_id,f]));
  reaches=new Map(graph.water_reaches.map(f=>[f.properties.reach_id,f]));
});

function crosses(a,b,c,d) {
  const side=([x,z],[u,v],[p,q])=>(u-x)*(q-z)-(v-z)*(p-x);
  return side(a,b,c)*side(a,b,d)<0 && side(c,d,a)*side(c,d,b)<0;
}

test("lake links stay inside the source polygon even at narrow headlands", () => {
  for (const {geometry,properties:p} of graph.water_reaches) {
    if (p.kind!=="lake_link") continue;
    const ring=graph.lakes.find(l=>l.properties.lake_id===p.lake_id).geometry.coordinates[0];
    const line=geometry.coordinates;
    for (let i=1;i<line.length;i++) for (let j=1;j<ring.length;j++) {
      assert.ok(!crosses(line[i-1],line[i],ring[j-1],ring[j]),p.reach_id);
    }
  }
});

test("rivers cross the vector banks only on entry or exit and meet only at nodes", () => {
  const segments=line=>line.slice(1).map((b,i)=>({a:line[i],b,i}));
  const banks=data.atlas.land.features.flatMap(f=>f.geometry.coordinates.flatMap(segments));
  const network=[];
  for (const {geometry,properties:p} of graph.water_reaches) {
    const line=segments(geometry.coordinates);
    const expected=[];
    if (p.kind==="river") {
      if (nodes.get(p.from_id).properties.kind==="lake_outlet") expected.push(0);
      if (["mouth","lake_inlet"].includes(nodes.get(p.to_id).properties.kind)) expected.push(line.length-1);
    }
    const actual=[];
    for (const {a,b,i} of line) {
      for (const {a:c,b:d} of banks) {
        if (Math.max(a[0],b[0])<Math.min(c[0],d[0]) || Math.min(a[0],b[0])>Math.max(c[0],d[0])) continue;
        if (crosses(a,b,c,d)) actual.push(i);
      }
      network.push({a,b,left:Math.min(a[0],b[0]),right:Math.max(a[0],b[0])});
    }
    assert.deepEqual(actual,expected,p.reach_id);
  }
  network.sort((p,q)=>p.left-q.left);
  for (const [i,{a,b,right}] of network.entries()) {
    for (let j=i+1;j<network.length && network[j].left<=right;j++) {
      assert.ok(!crosses(a,b,network[j].a,network[j].b),"unconnected intersection");
    }
  }
});

test("reach IDs survive reordering and identify the same geometry used to fit crossings", () => {
  const shuffled={...water};
  for (const key of ["rivers","seasonal","riverAreas"]) shuffled[key]=water[key].slice().reverse();
  assert.deepEqual(hydrography(data,{...grid,water:shuffled}),graph);
  assert.equal(reaches.size,graph.water_reaches.length);
  assert.equal(nodes.size,graph.water_nodes.length);
  for (const [i,line] of water.rivers.entries()) {
    const reach=reaches.get(reachId(grid,line));
    assert.equal(reach.properties.kind,"river");
    assert.equal(reach.properties.season,water.seasonal[i] ? "intermittent" : "perennial");
    assert.equal(reach.geometry.coordinates.length,line.length);
    for (const [j,ll] of reach.geometry.coordinates.entries()) {
      const [x,z]=project(ll);
      assert.ok(Math.hypot(x-line[j][0],z-line[j][1])<1e-8);
    }
  }
});

test("every reach follows distinct downhill cell links and connects two named nodes", () => {
  const cells=new Set();
  for (const {properties:p,geometry} of graph.water_reaches) {
    const from=nodes.get(p.from_id),to=nodes.get(p.to_id);
    const line=geometry.coordinates;
    assert.equal(geometry.type,"LineString");
    assert.deepEqual(from.geometry.coordinates,line[0]);
    assert.deepEqual(to.geometry.coordinates,line.at(-1));
    assert.equal(p.basin_id,from.properties.basin_id);
    assert.equal(p.basin_id,to.properties.basin_id);
    assert.equal(p.from_m,from.properties.elevation_m);
    assert.equal(p.to_m,to.properties.elevation_m);
    assert.equal(p.drop_m,p.from_m-p.to_m);
    assert.ok(p.length_km>0);
    assert.ok(p.area_km2>=from.properties.area_km2 && p.area_km2<=to.properties.area_km2);
    if (p.kind==="river") assert.ok(p.drop_m>0);
    else {
      assert.equal(p.kind,"lake_link");
      assert.equal(p.drop_m,0);
      assert.ok(p.lake_id);
    }
    for (let i=1;i<line.length;i++) {
      const k=cell(line[i-1]);
      assert.equal(water.downstream[k],cell(line[i]));
      assert.ok(!cells.has(k),"duplicate channel edge");
      cells.add(k);
    }
  }
});

test("every source drains to one sea cell, through a single outlet per original lake", () => {
  const next=new Map();
  for (const {properties:p} of graph.water_reaches) {
    assert.ok(!next.has(p.from_id));
    next.set(p.from_id,p.to_id);
  }
  for (const {properties:p,geometry} of graph.water_nodes) {
    assert.equal(geometry.type,"Point");
    assert.equal(cell(geometry.coordinates),p.cell);
    assert.equal(p.elevation_m,metres[p.cell]);
    assert.equal(p.area_km2,water.area[p.cell]);
    let id=p.node_id;
    const visited=new Set();
    while (next.has(id)) {
      assert.ok(!visited.has(id),"cycle at "+id);
      visited.add(id);
      id=next.get(id);
    }
    const mouth=nodes.get(id).properties;
    assert.equal(mouth.kind,"mouth");
    assert.equal(mouth.elevation_m,0);
    assert.equal(water.downstream[mouth.cell],-1);
    assert.equal(p.basin_id,"BAS-"+mouth.cell);
  }
  assert.equal(graph.lakes.length,data.atlas.lakes.features.length);
  for (const {properties:p,geometry} of graph.lakes) {
    assert.deepEqual(geometry,data.atlas.lakes.features.find(f=>f.properties.name===p.name).geometry);
    const members=graph.water_nodes.filter(f=>f.properties.lake_id===p.lake_id).map(f=>f.properties);
    assert.ok(members.some(n=>n.kind==="lake_inlet"));
    assert.deepEqual(members.filter(n=>n.kind==="lake_outlet").map(n=>n.node_id),[p.outlet_id]);
    assert.ok(members.every(n=>n.basin_id===p.basin_id && n.elevation_m===p.level_m));
  }
});
