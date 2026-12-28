import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { storyState, linkFor } from "./core.mjs";
import { styleFor } from "./thematic.mjs";
import { proposedCity } from "./urban.mjs";
import { mappedApproach } from "./settlement.mjs";
import { streetParts, streetWindow } from "./street-parts.mjs";

test("climate settings survive sharing without leaking into other layers", () => {
  const view = storyState("#explore/1?layer=climate&year=1981&month=2&metric=temperature");
  assert.equal(view.layer, "climate");
  assert.equal(view.year, 1981);
  assert.equal(view.month, 2);
  assert.equal(styleFor(view, "district"), "climate");
  assert.deepEqual(storyState(linkFor(view)), view);
  assert.equal(linkFor({ ...view, layer: "places" }), "#explore/1");
});

for (const key of ["ST-0649", "ST-0516", "ST-0012"]) {
  test(key + " street windows retain every roof, address and route with stable indices", () => {
    const source = readFileSync(new URL("../tiles/" + key + ".js", import.meta.url), "utf8");
    const [, encoded] = JSON.parse("[" + source.slice(12, -3) + "]");
    const city = proposedCity(JSON.parse(gunzipSync(Buffer.from(encoded, "base64"))));
    const { base, parts } = streetParts(city);
    assert.ok(parts.length > 3);
    const all = streetWindow(base, parts);
    assert.ok(Object.keys(all.nodes).length <= city.nodes.length, "Shared walks must stay shared");
    if (key === "ST-0012") {
      const centre = [393366.17, 8896026.41];
      const nearby = parts.filter(
        ({ box: [l, b, r, t] }) =>
          l <= centre[0] + 130 && b <= centre[1] + 150 && r >= centre[0] - 130 && t >= centre[1] - 150
      );
      const slice = streetWindow(base, nearby);
      const edge = city.nodes.findIndex(([x, y]) => x === -47075 && y === -378639);
      assert.ok(
        edge >= 0 && slice.segments.some(([id]) => id === edge),
        "Walk across Eastmere without houses in frame"
      );
    }
    assert.equal(all.buildings.length, city.buildings.length);
    assert.equal(all.doors.length, city.doors.length);
    assert.equal(new Set(all.buildingIds).size, city.buildings.length);
    assert.equal(new Set(all.doorIds).size, city.doors.length);
    for (const [i, id] of all.buildingIds.entries()) {
      assert.deepEqual(all.buildings[i], city.buildings[id]);
      assert.deepEqual(all.fabric.lots[i], city.fabric.lots[id]);
      assert.deepEqual(all.fabric.profiles[i], city.fabric.profiles[id]);
    }
    for (const [i, id] of all.doorIds.entries()) {
      assert.equal(all.doors[i][4], city.doors[id][4]);
      assert.equal(all.buildingIds[all.doors[i][1]], city.doors[id][1]);
      assert.deepEqual(mappedApproach(all, i), mappedApproach(city, id));
    }
  });
}
