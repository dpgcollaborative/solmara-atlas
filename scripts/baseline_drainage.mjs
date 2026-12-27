// Run the same benched landscape twice. Only water's list of protected points changes.
import { strict as assert } from "node:assert";
import { hydrography } from "./hydrography.mjs";
import "../data/source/atlas-2026.4.js";
import "../miniature/heights.js";
import "../miniature/land.js";
import "../miniature/relief.js";
import "../miniature/water.js";

const atlas = { ...solmara.atlas, ...solmara.atlas.derivation };
const route = globalThis.solmaraWater;
let prior;

function run(protect) {
  globalThis.solmaraWater = (grid, inputs) => {
    const { metres, coast, places } = grid;
    assert.equal(places.length, 415);
    if (protect) prior = structuredClone({ metres, coast, places });
    else assert.deepEqual({ metres, coast, places }, prior);
    return route(protect ? grid : { ...grid, places: [] }, inputs);
  };
  try {
    const grid = solmaraLand(atlas, solmaraHeights, solmara.gazetteer, volcanicRelief);
    const { metres, water, size, step } = grid;
    assert.equal(size, 361);
    assert.equal(step, 0.4);
    const { water_reaches, lakes } = hydrography(solmara, grid);
    return {
      metres: [...metres], receiver: [...water.downstream],
      channel: [...water.channel], area: [...water.area],
      reaches: water_reaches, lakes,
      sites: solmara.gazetteer.features.map(({ properties, geometry }, i) => ({
        id: properties.place_id, xy: geometry.coordinates, cell: grid.index(...grid.places[i])
      })),
    };
  } finally {
    globalThis.solmaraWater = route;
  }
}

const current = run(true), terrain = run(false);
assert.deepEqual(current.sites, terrain.sites);
process.stdout.write(JSON.stringify({ current, terrain }));
