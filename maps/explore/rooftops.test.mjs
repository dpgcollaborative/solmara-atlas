import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";
import { readAddressPlace } from "./local.mjs";
import { rooftopFrame, terracePlan } from "./rooftops.mjs";

const block = {
  i: 524,
  floors: 5,
  use: "office",
  material: "concrete",
  form: "flat",
  profile: [0, "office", "solar", 2005, "masonry", "slab"],
  materials: { trim: "#236848" },
  points: [
    [0, 0],
    [24, 0],
    [24, 36],
    [0, 36],
  ],
};

test("a roof follows rotation, winding, eaves and the same lift as its walls", () => {
  for (const sign of [-1, 1]) {
    const points = block.points.map(([x, y]) => [12 - sign * 4 * y, 81 + 4 * x]);
    const f = rooftopFrame(points, [-5, -25], 4);
    const [a, b, c, d, x, y] = f.transform;
    assert.deepEqual([f.width, f.depth], [24, 36]);
    assert.deepEqual([x, y], [7, 56]);
    assert.deepEqual([x + a * 24 + c * 36, y + b * 24 + d * 36], [7 - sign * 144, 152]);
    assert.equal(a * b + c * d, 0);
  }
  assert.equal(
    rooftopFrame(
      [
        [0, 0],
        [0, 0],
        [1, 1],
        [1, 0],
      ],
      [0, 0],
      1
    ),
    null
  );
});

test("large terraces vary without covering the shared H3 symbol or corner access", () => {
  const layouts = new Set();
  for (let i = 0; i < 80; i++) {
    const item = { ...block, i };
    const plan = terracePlan(item, 24, 36);
    assert.deepEqual(plan, terracePlan(item, 24, 36));
    layouts.add(JSON.stringify(plan));
    for (const [x, y, w, h] of plan) {
      assert.ok(x >= 1 && y >= 4 && x + w <= 23 && y + h <= 35);
      assert.ok(x + w < 8 || x > 16 || y + h < 14 || y > 22);
    }
  }
  assert.ok(layouts.size >= 6);
  assert.deepEqual(terracePlan(block, 12, 8), []);
  assert.deepEqual(terracePlan({ ...block, form: "hip" }, 24, 36), []);
});

test("the four A4 guides use finite local roof frames, including recessed plans", () => {
  let irregular = 0;
  for (const id of ["ST-0012", "ST-0516", "ST-0692", "ST-0904"]) {
    for (const [, p] of readAddressPlace(id).buildings) {
      const points = [];
      for (let j = 0; j < p.length; j += 2) points.push([p[j], -p[j + 1]]);
      const frame = rooftopFrame(points, [0, 0], 1);
      if (!frame) continue;
      if (points.length > 4) irregular++;
      assert.ok(frame.transform.every(Number.isFinite));
      assert.ok(frame.width > 0 && frame.depth > 0);
    }
  }
  assert.ok(irregular > 3000);
});

test("the painter clips to the supplied roof and skips tiny views, stores and Marindi’s hall", () => {
  const script = readFileSync(new URL("./rooftops-draw.js", import.meta.url), "utf8");
  const roof = {},
    d = { fabric: { style: "Port approaches", quay: { hall: 936 } } };
  let depth = 0,
    clipped = false;
  const calls = [];
  const ctx = new Proxy(
    {
      save() {
        depth++;
      },
      restore() {
        depth--;
      },
      clip(p) {
        if (clipped) assert.equal(p, "evenodd");
        else assert.equal(p, roof);
        clipped = true;
      },
    },
    {
      get: (o, k) =>
        o[k] ??
        ((...args) => {
          assert.ok(clipped && depth > 0);
          for (const a of args) if (typeof a === "number") assert.ok(Number.isFinite(a));
          calls.push([k, ...args]);
        }),
    }
  );
  const scene = { ctx, rooftopFrame, terracePlan };
  runInNewContext(script, scene);
  function paint(item, scale, night = false) {
    calls.length = 0;
    clipped = false;
    Object.assign(scene, { scale, night });
    const points = block.points.map(([x, y]) => [x * scale, y * scale]);
    scene.rooftopDetails(d, { ...block, ...item, points }, roof, [-scale, -5 * scale]);
    assert.equal(depth, 0);
    return calls.slice();
  }
  assert.deepEqual(paint({}, 0.4), []);
  assert.deepEqual(paint({ i: 936 }, 6), []);
  assert.deepEqual(paint({ use: "store" }, 6), []);
  assert.ok(paint({}, 3, true).length > 8);
  for (const feature of ["tank", "vent", "solar"]) {
    const calls = paint({ profile: [0, "office", feature, 2005] }, 6);
    const guard = calls.filter(([k]) => k === "rect").at(-1);
    const [, x, y, w, h] = guard;
    assert.equal(x + w / 2, 66);
    assert.equal(y + h / 2, 78);
    assert.ok(w >= (feature === "solar" ? 36 : 20));
  }
  assert.notDeepEqual(
    paint({ form: "gable", material: "metal" }, 3),
    paint({ form: "hip", material: "tile" }, 3)
  );
});
