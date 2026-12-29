import test from "node:test";
import assert from "node:assert/strict";
import { fieldGroup } from "./landscape.mjs";
import { landscape } from "./qgis-landscape.mjs";

test("export preserves the chart, the meadow mask, both village plans and woodland positions", () => {
  const counts = {};
  const examples = new Map();
  // The new Varen street edge covers one illustrated strip. Keep its
  // neighbours and all the registered farm plots.
  const [east, north] = fieldGroup(770, 22146, 1)[0].xy[0];
  let crowns = 0;
  for (const [layer, attrs, { type, coordinates }] of landscape()) {
    counts[layer] = (counts[layer] ?? 0) + 1;
    if (layer === "canopy") {
      assert.equal(type, "MultiPoint");
      assert.ok(attrs.shade >= 96 && attrs.shade <= 255);
      assert.ok(coordinates.length > 0 && coordinates.length <= 16 * 14);
      crowns += coordinates.length;
      const [e, n] = coordinates[0];
      if (counts.canopy === 1) assert.deepEqual([e, n], [377474.63545145676, 8905258.743166836]);
      for (const [x, y] of coordinates) {
        assert.ok(x >= 280000 && x <= 412000 && y >= 8790000 && y <= 8910000);
        assert.ok(Math.abs(e - x) < 460 && Math.abs(n - y) < 460);
      }
    } else if (layer === "field_channels" || layer === "field_edges") {
      assert.equal(type, "LineString");
      assert.ok(coordinates.length > 1 && attrs.place_id);
    } else {
      assert.equal(type, "Polygon");
      const [ring] = coordinates;
      assert.ok(ring.length >= 4);
      assert.deepEqual(ring[0], ring.at(-1));
      if (attrs.tone !== undefined) assert.match(attrs.colour, /^#[0-9a-f]{6}$/);
      const key = attrs.kind ?? layer;
      if (!examples.has(key)) examples.set(key, ring[0]);
      if (layer === "meadows" && ring[0][0] === east && ring[0][1] === north)
        assert.fail("Meadow under the Varen street edge");
      if (layer === "meadows" && counts[layer] === 3)
        assert.deepEqual(ring[0], fieldGroup(940, 22272, 0)[4].xy[0]);
    }
  }
  assert.equal(crowns, 2838343);
  assert.deepEqual(counts, {
    farm_plots: 782,
    meadows: 18582,
    field_beds: 3448,
    field_ponds: 75,
    field_channels: 97,
    field_edges: 1423,
    canopy: 27498,
  });
  assert.deepEqual(examples.get("farm_plots"), [298228.62, 8859181.7]);
  assert.deepEqual(examples.get("planted"), [296759.99 + 449.7, 8852028.52 + 808.64]);
  assert.deepEqual(examples.get("terrace"), [384695.95 - 126.43, 8835569.61 - 501.69]);
  assert.ok(examples.has("flooded"));
});
