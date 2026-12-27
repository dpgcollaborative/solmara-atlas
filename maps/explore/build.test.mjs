import test from "node:test";
import assert from "node:assert/strict";
import { gunzipSync } from "node:zlib";
import { collect } from "./build.mjs";

test("the built atlas joins inhabited areas, destination stops and entrance time bands without age records on homes", async () => {
  const unpack = (data) => JSON.parse(gunzipSync(Buffer.from(data, "base64")));
  const data = JSON.parse(await collect());
  const atlas = unpack(data.overview);
  assert.equal(atlas.regions.length, 78);
  assert.equal(atlas.reach?.roads.length, 1278);
  assert.equal(atlas.reach.stops.length, 13);
  assert.equal(atlas.reach.stops.flatMap((s) => s.sites).length, 14);
  assert.equal(atlas.reach.stops.filter((s) => s.proxy).length, 8);
  assert.equal(atlas.reach.doors, undefined);
  let occupied = 0;
  const owners = new Map();
  for (const p of atlas.places) {
    assert.ok(p.blocks.length > 0);
    for (const [x, y, size] of p.blocks) {
      assert.ok([150, 75, 37.5, 18.75].includes(size));
      // Check independence even between a large block and smaller neighbours.
      for (let a = x; a < x + size; a += 18.75)
        for (let b = y; b < y + size; b += 18.75) {
          const key = a + "," + b;
          if (owners.has(key)) assert.fail(p.id + " overlaps " + owners.get(key) + " at " + key);
          owners.set(key, p.id);
        }
    }
    const local = unpack(data.chunks[p.id]);
    assert.equal(local.bands.length, local.doors.length);
    assert.equal(local.older, undefined);
    for (const bands of local.bands) {
      if (bands === null) continue;
      assert.ok(bands.length === 3 && bands.every((i) => Number.isInteger(i) && i >= 0 && i <= 5));
      occupied++;
    }
  }
  assert.equal(occupied, 251817);
});
