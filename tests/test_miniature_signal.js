const assert = require("node:assert/strict");
const { test } = require("node:test");
require("../data/source/atlas-2026.4.js");
require("../miniature/heights.js");
require("../miniature/land.js");
require("../miniature/relief.js");
require("../miniature/water.js");
require("../miniature/access.js");
require("../miniature/journeys.js");
require("../miniature/signal.js");

const { solmaraSignal, solmaraLand, solmaraHeights, volcanicRelief, carrowenJourneys, solmaraAccess } = globalThis;
const { atlas, context, gazetteer } = globalThis.solmara;

function fixture() {
  const size = 41, step = 0.4;
  const grid = {
    size, step, coord: i => i * step, project: p => p,
    metres: new Float64Array(size * size),
    coast: new Float32Array(size * size).fill(1),
  };
  grid.index = (x,z) => Math.round(x/step) + size * Math.round(z/step);
  grid.elevation = (x,z) => grid.metres[grid.index(x,z)];
  const rect = (a,b,c,d) => [[a,b],[c,b],[c,d],[a,d],[a,b]];
  const area = (mobile, coordinates) => ({
    properties: { mobile }, geometry: { type: "MultiPolygon", coordinates },
  });
  const scenario = {
    communities: { features: [{
      properties: { settlementId: "A", settlementName: "Village", mobile: "reliable-4g" },
      geometry: { coordinates: [4,8] },
    }] },
    coverage: { features: [
      area("reliable-4g", [[rect(1,1,13,13), rect(2,2,3,3)], [rect(2,14,4,15)]]),
      area("none", [[rect(13,1,15,13)]]),
    ] },
  };
  return { grid, scenario };
}

test("increasing ridge height reduces service while the display scale leaves it unchanged", () => {
  const { grid, scenario } = fixture();
  const flat = solmaraSignal(grid, scenario);
  assert.equal(flat.at(8,8).proposed, 4);
  grid.surface = new Float32Array(grid.metres.length).fill(20);
  assert.deepEqual(solmaraSignal(grid, scenario).proposed, flat.proposed);
  for (const [height, level] of [[8,3], [14,2], [120,1]]) {
    for (let j = 0; j < grid.size; j++) grid.metres[18+j*grid.size] = height;
    const ridge = solmaraSignal(grid, scenario);
    assert.deepEqual(ridge.authored, flat.authored);
    assert.deepEqual(ridge.at(8,8), { authored: 4, proposed: level });
    assert.equal(ridge.at(6,8).proposed, 4);
  }
});

test("moving the grid origin leaves a ridge shadow in the same cells", () => {
  const { grid, scenario } = fixture();
  for (let j = 0; j < grid.size; j++) grid.metres[18+j*grid.size] = 20;
  const model = origin => solmaraSignal({
    ...grid,
    project: ([x,z]) => [x+origin,z+origin],
    coord: i => grid.coord(i)+origin,
    index: (x,z) => grid.index(x-origin,z-origin),
    elevation: x => 20*Math.max(0,1-Math.abs((x-origin)/grid.step-18)),
  }, scenario);
  const local = model(0), shifted = model(-72);
  assert.equal(shifted.proposed.filter((v,k) => v !== local.proposed[k]).length, 0);
});

test("unknown land, holes, water and out-of-bounds queries are distinct from no service", () => {
  const { grid, scenario } = fixture();
  grid.coast[10+10*grid.size] = -1;
  const zone = scenario.coverage.features[1];
  zone.geometry = { type: "Polygon", coordinates: zone.geometry.coordinates[0] };
  const { at, classes } = solmaraSignal(grid, scenario);
  assert.deepEqual(classes, [null, "none", "voice-only", "patchy-4g", "reliable-4g"]);
  for (const point of [[0,0],[2.4,2.4],[4,4],[20,4],[-1,4]]) {
    assert.deepEqual(at(...point), { authored: 0, proposed: 0 });
  }
  assert.equal(at(3.2,14.4).authored, 4);
  assert.deepEqual(at(14,8), { authored: 1, proposed: 1 });
});

test("sites avoid river channels and steep spikes, including a main road relay behind a ridge", () => {
  const { grid, scenario } = fixture();
  const channel = new Uint8Array(grid.coast.length);
  grid.water = { channel };
  channel[grid.index(4,8)] = 1;
  grid.metres[grid.index(4.4,8)] = 150;
  for (let j = 0; j < grid.size; j++) grid.metres[18+j*grid.size] = 120;
  const points = [[8.4,8],[12.4,8]];
  const trail = solmaraSignal(grid, scenario, [{ class: "trail", points }]);
  const main = solmaraSignal(grid, scenario, [{ class: "main road", points }]);
  assert.equal(trail.towers.length, 1);
  assert.equal(trail.at(11.2,8).proposed, 1);
  assert.equal(main.at(11.2,8).proposed, 4);
  assert.equal(main.towers.length, 2);
  for (const {x,z} of main.towers) {
    assert.equal(channel[grid.index(x,z)], 0);
    assert.equal(grid.elevation(x,z), 0);
  }
});

test("an unknown source category cannot silently become a reception level", () => {
  const { grid, scenario } = fixture();
  scenario.coverage.features[0].properties.mobile = "other";
  assert.throws(() => solmaraSignal(grid, scenario), /Unknown mobile category/);
});

test("a better vantage across a river can receive service without needing a new crossing to a mast", () => {
  const { grid, scenario } = fixture();
  grid.water = { channel: new Uint8Array(grid.coast.length) };
  for (let j = 0; j < grid.size; j++) {
    grid.water.channel[11 + j*grid.size] = 1;
    for (let i = 12; i < grid.size; i++) grid.metres[i+j*grid.size] = 24;
  }
  const { towers, at } = solmaraSignal(grid, scenario);
  assert.ok(towers[0].x < 4.4);
  assert.equal(at(4.8,8).proposed, 4);
});

test("the proposed network preserves community access and only reduces service within authored zones", () => {
  const grid = solmaraLand(atlas, solmaraHeights, gazetteer, volcanicRelief);
  const access = solmaraAccess(grid, atlas, grid.water);
  const original = structuredClone(context);
  const { classes, towers, authored, proposed, at } = solmaraSignal(grid, context, access.roads);
  assert.deepEqual(context, original);
  assert.equal(context.communities.features.length, 33);
  assert.equal(context.coverage.features.length, 26);
  assert.equal(towers.filter(t => t.id.startsWith("ST-")).length, 24);
  assert.ok(towers.length > 24 && towers.length <= 34);
  assert.equal(new Set(towers.map(t => [t.x,t.z].join())).size, towers.length);
  for (const {x,z,name} of towers) {
    assert.ok(grid.land(x,z), name);
    assert.equal(grid.water.channel[grid.index(x,z)], 0, name);
  }
  for (const { properties: p, geometry } of context.communities.features) {
    const [x,z] = grid.project(geometry.coordinates);
    const level = classes.indexOf(p.mobile);
    assert.deepEqual(at(x,z), { authored: level, proposed: level }, p.settlementName);
    const mast = towers.find(t => t.id === p.settlementId);
    if (level === 1) {
      assert.equal(mast, undefined);
    } else {
      assert.equal(mast.mobile, p.mobile);
      assert.equal(mast.name, p.settlementName);
      assert.ok(Math.hypot(mast.x-x, mast.z-z) <= 1.5);
    }
  }
  assert.equal(authored.length, grid.coast.length);
  assert.equal(proposed.length, grid.coast.length);
  let changed = 0;
  for (let k = 0; k < authored.length; k++) {
    if (grid.coast[k] < 0) assert.equal(authored[k], 0);
    if (authored[k] <= 1) assert.equal(proposed[k], authored[k]);
    else assert.ok(proposed[k] >= 1 && proposed[k] <= authored[k]);
    if (proposed[k] !== authored[k]) changed++;
  }
  assert.ok(changed > 0);

  // Sample the fitted centreline every 100 m, independent of the model's
  // 400 m grid. Check only stretches with authored reliable 4G service.
  let distance = 0, reliable = 0;
  for (const {points, class: kind} of access.roads) {
    if (kind !== "main road") continue;
    for (let i=1; i<points.length; i++) {
      const [x,z] = points[i-1], [u,v] = points[i];
      const km = Math.hypot(u-x,v-z), n = Math.ceil(km/0.1);
      for (let j=0; j<n; j++) {
        const signal = at(x+(u-x)*j/n,z+(v-z)*j/n);
        if (signal.authored !== 4) continue;
        distance += km/n;
        if (signal.proposed === 4) reliable += km/n;
      }
    }
  }
  assert.ok(distance > 80);
  assert.ok(reliable > 0.85*distance, `${reliable} of ${distance} km reliable`);

  for (const season of ["dry", "rainy"]) {
    const journeys = carrowenJourneys(season, access);
    for (const journey of journeys) {
      const along = t => at(...grid.project(journey.at(t).position));
      assert.deepEqual(along(0), { authored: 1, proposed: 1 });
      assert.deepEqual(along(journey.minutes), { authored: 3, proposed: 3 });
      if (journey.mode === "ferry") {
        for (let t = 0; journey.at(t).state !== "sailing" && t < journey.minutes; t++) {
          assert.deepEqual(along(t), { authored: 1, proposed: 1 });
        }
        assert.deepEqual(along(journey.minutes * 0.75), { authored: 0, proposed: 0 });
      }
    }
  }
});

test("the mast approach stays on the village side even where a diagonal river misses sampled cells",()=>{
  const {grid,scenario}=fixture();
  grid.water={channel:new Uint8Array(grid.coast.length),rivers:[[[4.15,7.6],[4.3,8.4]]]};
  grid.metres[grid.index(4.4,8)]=28;
  assert.ok(solmaraSignal(grid,scenario).towers[0].x<=4);
});
