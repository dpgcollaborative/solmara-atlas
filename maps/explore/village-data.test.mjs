import test from "node:test";
import assert from "node:assert/strict";
import { villageTile, readVillages } from "./village-data.mjs";
import { features, readOverview, checkInputs, relief } from "./atlas.mjs";
import { readHalvi } from "./halvi.mjs";
import { readAddressPlace, readLocal } from "./local.mjs";
import { entrance } from "./core.mjs";

test("the two guides share canonical A4, H3, G2, M2 and service records", () => {
  checkInputs();
  const chart = readOverview(),
    dem = relief(),
    halvi = readHalvi();
  const guides = readVillages(chart, features, halvi, dem);
  assert.equal(guides.pyr.island.places.length, 8);
  assert.equal(guides.pyr.island.people, 10218);
  assert.equal(guides.pyr.path.dry, 109);
  assert.equal(guides.pyr.path.rain, 163);
  assert.equal(guides.pyr.mainland.dry, 239.97376);
  assert.equal(guides.pyr.mainland.rain, 372.30189);
  assert.equal(guides.pyr.mainland.name, "Carrowen Civil Registration Office");
  assert.equal(guides.fenyr.nursing.door, null);
  assert.equal(guides.fenyr.school.door, "D-0901-16561");
  for (const [leg, step] of [
    [guides.pyr.path, 100],
    [guides.fenyr.pickup, 100],
    [guides.fenyr.path, 2],
  ]) {
    assert.equal(leg.gridStep, step);
    assert.ok(leg.elevations.length >= 51);
    assert.ok(leg.elevations.every((z) => Number.isFinite(z) && z >= 0 && z < 3000));
    assert.ok(Math.max(...leg.elevations) > Math.min(...leg.elevations));
  }
  assert.ok(Math.max(...guides.fenyr.path.elevations) < 783);
  assert.ok(Math.min(...guides.fenyr.path.elevations) > 765);
  assert.ok(Math.max(...guides.pyr.path.elevations) < 100);
  const only = Array.from(readLocal()).filter((t) => t.id === guides.pyr.id || t.id === guides.fenyr.id);
  for (const [key, g] of Object.entries(guides)) {
    const tile = only.find((p) => p.id === g.id);
    const raw = readAddressPlace(tile.id);
    const before = JSON.stringify(tile);
    const f = villageTile(tile, chart, key);
    assert.equal(f.village, key);
    assert.equal(f.profiles.length, raw.buildings.length);
    assert.equal(f.lots.length, raw.buildings.length);
    assert.ok(f.trees.length > 500 && f.gardens.length > 75);
    assert.equal(f.trees[0][3], "shade");
    assert.equal(f.gardens[0][1].length, 20);
    for (const [i, door] of tile.doors.entries()) {
      assert.deepEqual(entrance(tile, door), [raw.doors[i].x, raw.doors[i].y]);
      const row = raw.buildings[door[1]];
      const profile = row[8];
      assert.deepEqual(f.profiles[door[1]], [0, profile[0], profile[5], row[6], profile[2], profile[3]]);
      assert.deepEqual(
        f.lots[door[1]],
        row[2].map((x, i) => Math.round((x - tile.origin[i % 2]) * 100))
      );
    }
    assert.equal(JSON.stringify(tile), before);
    assert.equal(f.plan, undefined);
  }
});
