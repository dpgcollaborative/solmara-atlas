import test from "node:test";
import assert from "node:assert/strict";
import { fieldGroup } from "./landscape.mjs";
import { fieldSites } from "./field-sites.mjs";

test("the field drawing yields to protected uses and steep or wooded ground", () => {
  const dem = { width: 80, height: 80, left: 0, top: 8000, step: 100 };
  const h = new Int16Array(6400).fill(25);
  const cover = { ...dem, width: 20, height: 20, step: 400, grid: "3".repeat(400) };
  const chart = { cover, fields: [], roads: [], rivers: [], lakes: [], places: [] };
  const open = fieldSites(chart, dem, h);
  assert.ok(open.length > 200);
  assert.deepEqual(fieldSites({ ...chart, cover: { ...cover, grid: "5".repeat(400) } }, dem, h), []);
  assert.deepEqual(
    fieldSites(
      chart,
      dem,
      Int16Array.from(h, (_, i) => 20 * (i % 80))
    ),
    []
  );
  const river = {
    xy: [
      [4000, 0],
      [4000, 8000],
    ],
  };
  const plots = {
    xy: [
      [0, 0],
      [1800, 0],
      [1800, 8000],
      [0, 8000],
      [0, 0],
    ],
  };
  const others = fieldSites({ ...chart, rivers: [river], fields: [plots] }, dem, h);
  assert.ok(others.length > 40 && others.length < open.length);
  assert.ok(others.every(([x]) => x >= 4));
  for (const [x, y, turn, mask] of others) {
    for (const [i, field] of fieldGroup(x, y, turn).entries()) {
      if (mask & (1 << i))
        assert.ok(
          field.xy.every(([u]) => u > 1800) &&
            (field.xy.every(([u]) => u > 4000) || field.xy.every(([u]) => u < 4000))
        );
    }
  }
});
