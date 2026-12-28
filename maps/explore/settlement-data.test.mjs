import test from "node:test";
import assert from "node:assert/strict";
import { readOverview } from "./atlas.mjs";
import { readAddressPlace } from "./local.mjs";
import { fits } from "./capital-greens.mjs";
import { plantEdges, settlementStyles } from "./settlement-data.mjs";
const chart = readOverview(),
  types = settlementStyles(chart),
  treePlan = plantEdges(chart);

test("eleven distinct local settings join the same settlement register", () => {
  assert.equal(types.size, 415);
  assert.equal(new Set(types.values()).size, 11);
  assert.equal(types.get("ST-0012"), "Port approaches");
  assert.equal(types.get("ST-0904"), "Hillside paths");
  assert.equal(types.get("LC-010302-02"), "Inland gardens");
});
test("planting is repeatable and stays clear of quays, water, mapped paths and homes", () => {
  for (const id of ["ST-0904", "LC-010101-01", "LC-010304-05"]) {
    const raw = readAddressPlace(id),
      style = types.get(id);
    const apron = raw.buildings[0][2];
    const trees = treePlan(raw, style, apron);
    assert.ok(trees.length > 0, id);
    assert.deepEqual(trees, treePlan(raw, style, apron));
    for (const [x, y, r] of trees) {
      assert.ok(fits(apron, x, y, r, "outside"));
      for (const [, roof] of raw.buildings) assert.ok(fits(roof, x, y, r, "outside"));
      for (const d of raw.doors) assert.ok(fits(d.path, x, y, r + 0.9));
      for (const [kind, , flat] of raw.lines)
        if (kind !== "contour") assert.ok(fits(flat, x, y, r + (kind === "road" ? 4 : 1)));
    }
  }
});

test("a shared highway cannot import other settlements’ trees into Orchard Lane", () => {
  const town = readAddressPlace("ST-0516");
  const { x, y } = town.doors.find((d) => d.label === "4 Orchard Lane");
  const nearby = ([a, b]) => Math.hypot(a - x, b - y) < 120;
  assert.ok(treePlan(town, types.get(town.id), undefined, true).some(nearby));
  for (const id of ["LC-020205-05", "ST-0486"]) {
    const raw = readAddressPlace(id);
    const trees = treePlan(raw, types.get(id));
    assert.ok(trees.length > 0);
    assert.equal(trees.filter(nearby).length, 0, id);
    const parks = raw.areas.filter(([kind]) => kind === "park");
    for (const [a, b, r] of trees) {
      // Rural parks can stand alone. A through road alone cannot seed trees.
      const inPark = parks.some(([, , ring]) => fits(ring, a, b, 0, "inside"));
      assert.ok(inPark || raw.buildings.some(([, roof]) => !fits(roof, a, b, 100, "outside")), id);
      for (const [kind, , line] of town.lines)
        if (kind !== "contour")
          assert.ok(fits(line, a, b, r + ({ road: 4.5, lane: 3, river: 14 }[kind] ?? 1.65)), id);
    }
  }
});
