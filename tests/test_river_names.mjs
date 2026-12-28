import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {test} from "node:test";
import "../data/source/atlas-2026.4.js";
import {hydrography} from "../scripts/hydrography.mjs";
for (const name of ["heights","land","relief","water","access","signal","model"]) {
  await import("../miniature/"+name+".js");
}

const grid=solmaraModel(solmara,solmaraHeights,true);
const reference=JSON.parse(execFileSync("ogr2ogr",["-f","GeoJSON","/vsistdout/",
  fileURLToPath(new URL("../data/source/solmara-2026.4.gpkg",import.meta.url)),
  "rivers","-t_srs","EPSG:4326"],{encoding:"utf8"})).features;
const graph=hydrography(solmara,grid);
const cell=ll=>grid.index(...grid.project(ll));
const distance=(a,b)=>{
  const [x,z]=grid.project(a),[u,v]=grid.project(b);
  return Math.hypot(u-x,v-z);
};

test("the small western catchments retain seasonal rivers at their own estuaries",()=>{
  for (const name of ["Halyr","Belva","Dalva","Varan","Orner","Toran","Telen","Arek"]) {
    const mouth=reference.find(f=>f.properties.name===name).geometry.coordinates[0].at(-1);
    assert.ok(graph.water_reaches.some(f=>f.properties.season==="intermittent" &&
      distance(mouth,f.geometry.coordinates.at(-1))<2),name);
  }
});

test("each identity owns one continuous, ordered path and its receiving basin",async()=>{
  const {nameRivers}=await import("../scripts/river_names.mjs");
  const hydro=structuredClone(graph);
  const routes=nameRivers(hydro,reference.toReversed());
  assert.equal(routes.length,99);
  assert.equal(new Set(routes.map(f=>f.properties.name)).size,99);
  const used=new Set();
  for (const old of reference) {
    const {source_id,name,importance,basin_id}=old.properties;
    const {properties:p,geometry}=routes.find(f=>f.properties.source_id===source_id);
    assert.deepEqual([p.name,p.importance,p.source_basin],[name,importance,basin_id]);
    const path=hydro.water_reaches.filter(f=>f.properties.river_id===source_id)
      .sort((a,b)=>a.properties.river_seq-b.properties.river_seq);
    assert.equal(p.reach_count,path.length);
    assert.ok(p.reach_count>0);
    assert.equal(p.from_id,path[0].properties.from_id);
    assert.equal(p.to_id,path.at(-1).properties.to_id);
    assert.ok(["mouth","confluence","lake_inlet"].includes(p.end_kind));
    const coords=[];
    for (const [i,f] of path.entries()) {
      const q=f.properties;
      assert.equal(q.river_name,name);
      assert.equal(q.river_seq,i+1);
      assert.equal(q.basin_id,p.basin_id);
      assert.ok(!used.has(q.reach_id));
      used.add(q.reach_id);
      if (i) {
        assert.equal(path[i-1].properties.to_id,q.from_id);
        assert.deepEqual(coords.at(-1),f.geometry.coordinates[0]);
      }
      coords.push(...f.geometry.coordinates.slice(i?1:0));
    }
    assert.deepEqual(geometry,{type:"LineString",coordinates:coords});
    for (let i=1;i<coords.length;i++) {
      const k=cell(coords[i-1]),q=cell(coords[i]);
      assert.equal(grid.water.downstream[k],q);
      assert.ok(grid.metres[k]>=grid.metres[q]);
    }
    assert.ok(p.support_pct>0 && p.support_pct<=100,name);
    assert.equal(p.assignment,p.support_pct>=70?"retained":"realigned");
    const length=links=>path.reduce((sum,f)=>sum+(!links || f.properties.kind==="lake_link" ? f.properties.length_km : 0),0);
    assert.ok(Math.abs(length(false)-p.length_km)<.00051);
    assert.ok(Math.abs(length(true)-p.link_km)<.00051);
    assert.equal(path.filter(f=>f.properties.kind==="lake_link").length,p.link_count);
    if (p.support_pct<70) assert.ok(p.note,name);
    const delta=distance(old.geometry.coordinates[0].at(-1),coords.at(-1));
    assert.ok(Math.abs(delta-p.end_shift_km)<.00051);
    assert.ok(delta<4.3,name);
    if (importance===1) {
      assert.equal(p.end_kind,"mouth",name);
      assert.ok(delta<1.2,name);
    }
    if ([158,278].includes(source_id)) {
      assert.equal(path[0].properties.kind,"river");
      assert.equal(path.at(-1).properties.kind,"river");
      assert.ok(path.some(f=>f.properties.kind==="lake_link"));
    }
  }
  for (const {properties:p} of hydro.water_reaches) {
    if (!used.has(p.reach_id)) assert.deepEqual([p.river_name,p.river_id,p.river_seq],[null,null,null]);
  }
});

test("the register preserves named drainage families except for two documented divides",async()=>{
  const {nameRivers}=await import("../scripts/river_names.mjs");
  const rivers=nameRivers(structuredClone(graph),reference).map(f=>f.properties);
  const byID=id=>rivers.find(f=>f.source_id===id);
  const changes=rivers.filter(f=>f.basin_id!==byID(f.source_basin).basin_id);
  assert.deepEqual(changes.map(f=>f.name),["Garem","Torek"]);
  for (const f of changes) assert.ok(f.note);
  assert.equal(byID(278).basin_id,"BAS-56733");
  assert.equal(byID(158).basin_id,"BAS-24387");
  assert.equal(byID(313).basin_id,"BAS-40758");
  assert.equal(byID(81).basin_id,"BAS-39791");
  assert.equal(rivers.filter(f=>f.assignment==="retained").length,68);
});

test("changed identities or a missing reach cannot silently reassign a name",async()=>{
  const {nameRivers}=await import("../scripts/river_names.mjs");
  const renamed=structuredClone(reference);
  renamed[0].properties.name="Unknown";
  assert.throws(()=>nameRivers(structuredClone(graph),renamed),/identity/i);
  const broken=structuredClone(graph);
  broken.water_reaches=broken.water_reaches.filter(f=>f.properties.to_id!=="WN-56733");
  assert.throws(()=>nameRivers(broken,reference),/Marindi/);
  const duplicate=structuredClone(graph);
  duplicate.water_reaches.find(f=>f.properties.from_id==="WN-39660").properties.reach_id="WR-58916-58546";
  assert.throws(()=>nameRivers(duplicate,reference),/Duplicate reach for Navaro/);
  const disconnect=structuredClone(graph);
  disconnect.water_reaches.find(f=>f.properties.from_id==="WN-57101").geometry.coordinates[0][0]+=.001;
  assert.throws(()=>nameRivers(disconnect,reference),/Disconnected geometry for Marindi/);
});
