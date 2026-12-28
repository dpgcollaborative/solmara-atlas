import assert from "node:assert/strict";
import { readAddressPlace } from "./local.mjs";
import { readPyr } from "./pyr-data.mjs";
import { readFenyr } from "./fenyr-data.mjs";
import { villageGreens } from "./village-greens.mjs";
import { guideRoute, routePosition } from "./village.mjs";
import { localRelief } from "./atlas.mjs";

export function groundSample({ left, top, step, width, height, grid }, [x, y]) {
  const i = (x - left) / step,
    j = (top - y) / step;
  if (i < 0 || j < 0 || i > width || j > height) return null;
  const a = Math.floor(i - 0.5),
    b = Math.floor(j - 0.5);
  let num = 0,
    den = 0;
  for (const s of [b, b + 1])
    for (const e of [a, a + 1]) {
      if (e < 0 || s < 0 || e >= width || s >= height) continue;
      const z = grid[s * width + e];
      if (!Number.isFinite(z) || z < 0) continue;
      const w = (1 - Math.abs(e + 0.5 - i)) * (1 - Math.abs(s + 0.5 - j));
      num += w * z;
      den += w;
    }
  return den > 1e-8 ? num / den : null;
}

export function elevationProfile(dem, route, slices) {
  return Array.from({ length: slices + 1 }, (_, i) => {
    const value = groundSample(dem, routePosition(route, i / slices));
    if (value === null) throw Error("Missing terrain at sample " + i + " / " + slices);
    return Math.round(value * 10) / 10;
  });
}

function profile(leg, dem) {
  const route = guideRoute(leg.xy);
  return {
    gridStep: dem.step,
    elevations: elevationProfile(dem, route, Math.max(50, Math.round(route.length / dem.step))),
  };
}
function elapsed(leg) {
  function clock(t) {
    const [h, m] = t.split(":").map(Number);
    return h * 60 + m;
  }
  return clock(leg.end) - clock(leg.start);
}

export function readVillages(chart, features, halvi, dem) {
  const fenyr = readFenyr(chart, features);
  const pyr = readPyr(chart, features, halvi);
  // Only the school route is covered by the local 2 m walking surface.
  // The Pyr walking tile is centred on its landing, far from the village.
  const trail = localRelief(fenyr.id);
  Object.assign(fenyr.path, profile(fenyr.path, trail));
  Object.assign(fenyr.pickup, profile(fenyr.pickup, dem));
  const walk = halvi.dry.out[1];
  pyr.path = {
    ...profile(walk, dem),
    metres: walk.metres,
    dry: elapsed(walk),
    rain: elapsed(halvi.rain.out[1]),
  };
  const office = chart.sites.find((s) => s.id === "PS-004");
  const rows = features(
    "reference/facility-travel.csv",
    "-where",
    "originId = 'ST-0739' AND siteId = 'PS-004' AND mode = 'mixed'"
  ).map((f) => f.properties);
  assert.equal(rows.length, 2);
  assert.ok(rows.every((r) => r.status === "reachable"));
  const dry = rows.find((r) => r.season === "dry"),
    rain = rows.find((r) => r.season === "rainy");
  assert.ok(office.door);
  pyr.mainland = {
    id: office.id,
    name: office.name,
    dry: +dry.minutes,
    rain: +rain.minutes,
    dryWait: +dry.ferryWait,
    rainWait: +rain.ferryWait,
  };
  pyr.landmarks = readAddressPlace(pyr.id).stops.map(([name, x, y]) => ({ name, xy: [x, y] }));
  return { pyr, fenyr };
}

export function villageTile(tile, chart, key) {
  const source = readAddressPlace(tile.id);
  const { trees, gardens } = villageGreens(source, chart);
  const offset = (ring) => ring.map((x, j) => Math.round((x - tile.origin[j % 2]) * 100));
  const profiles = source.buildings.map((row, i) => {
    const p = row[8];
    assert.deepEqual(tile.buildings[i][0], offset(row[1]));
    return [0, p[0], p[5], row[6], p[2], p[3]];
  });
  return {
    village: key,
    profiles,
    lots: source.buildings.map((r) => offset(r[2])),
    parks: source.areas.filter((a) => a[0] === "park").map((a) => a[2]),
    trees,
    gardens: gardens.map(([kind, ring]) => [kind, offset(ring)]),
  };
}
