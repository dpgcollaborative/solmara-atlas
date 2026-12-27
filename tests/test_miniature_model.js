const assert = require("node:assert/strict");
const {test} = require("node:test");
require("../assets/atlas-data.js");
for (const file of ["heights","land","relief","water","access","signal","journeys","model"])
  require("../miniature/"+file+".js");

test("the published model rebuilds from frozen geometry without feeding fitted lines back into the DEM",()=>{
  assert.equal(solmara.geography.version,"2026.5");
  assert.equal(solmara.atlas.derivation.rivers.features.length,99);
  assert.notDeepEqual(solmara.atlas.derivation.roads.features[0],solmara.atlas.roads.features[0]);
  assert.ok(solmara.atlas.rivers.features.length>200);
});
const build=proposed=>solmaraModel(solmara,solmaraHeights,proposed);
const baseline=build(false), proposal=build(true);
test("models share only inputs, with fitted transport and radio on the same proposed DEM",()=>{
  assert.equal(baseline.water,undefined);
  assert.equal(baseline.access,undefined);
  assert.equal(baseline.towers.length,0);
  assert.ok(proposal.towers.length>0);
  assert.ok(proposal.water.rivers.length>0);
  assert.ok(proposal.access.crossings.length>0);
  assert.notEqual(proposal.metres,baseline.metres);
  assert.ok(proposal.coverage.some((v,i)=>v!==baseline.coverage[i]));
  assert.ok(proposal.coverage.every((v,i)=>v<=baseline.coverage[i]));
  assert.ok(proposal.fields.filter(t=>t).length>100);
  assert.ok(proposal.fields.every((t,i)=>!t || proposal.coast[i]>0 && proposal.metres[i]<300 && !proposal.water.channel[i]));
  for (const {cells,level} of proposal.water.lakes) {
    for(const k of cells) {
      const centre=proposal.surface[k];
      assert.ok(Math.abs(centre-(.22+.0038*level))<1e-6);
    }
  }
});
test("the coastal mesh follows the vector shores without altering the DEM or settlement sites",()=>{
  require("../miniature/coast.js");
  const heights=proposal.metres.slice();
  const shores=solmaraShore(solmara.atlas,proposal);
  assert.ok(shores.patches.size>1000);
  assert.ok(shores.patches.size<12000);
  for(const [i,lake] of solmara.atlas.lakes.features.entries()) {
    const level=.22+.0038*proposal.water.lakes[i].level;
    for(const point of lake.geometry.coordinates[0]) {
      const [x,z]=proposal.project(point);
      const sample=shores.sample(x,z);
      assert.ok(Math.abs(sample.distance)<1e-8);
      assert.ok(Math.abs(sample.level-level)<1e-7);
      assert.ok(Math.abs(sample.y-level)<1e-7);
    }
  }
  for(const island of solmara.atlas.land.features) {
    for(const point of island.geometry.coordinates[0]) {
      const sample=shores.sample(...proposal.project(point));
      assert.ok(Math.abs(sample.y)<1e-8);
    }
  }
  for(const xy of proposal.places) assert.ok(shores.sample(...xy).distance>0);
  // Dry ground downstream of a lake may lie below lake stage. The level
  // surface must never extend onto that bank and inundate a settlement.
  for(const key of shores.patches) {
    const x=proposal.coord(key%proposal.size),z=proposal.coord(Math.floor(key/proposal.size));
    const {distance,level,y}=shores.sample(x,z);
    if(distance>.001) assert.ok(y>level,"Water over dry ground at "+[x,z]);
    if(distance<-.001) assert.ok(y<level,"Land in open water at "+[x,z]);
  }
  assert.deepEqual(proposal.metres,heights);
});

test("all four journey variants use the active network and retain the authored service",()=>{
  for(const season of ["dry","rainy"]) {
    const current=carrowenJourneys(season);
    const fitted=carrowenJourneys(season,proposal.access);
    fitted.forEach((j,i)=>{
      const source=current[i];
      assert.deepEqual(j.points[0],source.points[0]);
      assert.deepEqual(j.points.at(-1),source.points.at(-1));
      assert.ok(j.points.length>source.points.length);
      assert.ok(Math.abs(j.distanceKm/source.distanceKm-1)<.1);
      assert.equal(j.minutes,season==="dry"?[358,239][i]:[534,370][i]);
      assert.equal(j.wait,source.wait);
      assert.equal(j.at(j.minutes).state,"arrived");
      assert.equal(j.at(j.minutes-.5).state,"walking");
    });
  }
});

test("the land cover separates water, cropland, exposed summits and occupied ground",()=>{
  require("../miniature/details.js");
  require("../miniature/cover.js");
  const {cover,roofs,fields}=solmaraCover(proposal,solmaraDetails);
  assert.equal(cover.length,proposal.metres.length);
  for(const lake of proposal.water.lakes) for(const k of lake.cells) assert.equal(cover[k],1);
  for(const peak of solmaraHeights.filter(q=>q[2]===3000))
    assert.equal(cover[proposal.index(...proposal.project(peak))],6);
  assert.ok(cover.filter(c=>c===2).length>=415);
  assert.ok(cover.filter(c=>c===3).length>=100);
  assert.ok(roofs.length>6000 && roofs.length<solmaraDetails.roofs.length);
  assert.ok(fields.length>600 && fields.length<solmaraDetails.fields.length);
  for(const {x,z} of roofs) assert.ok(proposal.land(x,z) && proposal.height(x,z)>0);
});
