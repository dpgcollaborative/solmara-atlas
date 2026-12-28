import test from "node:test";
import assert from "node:assert/strict";
import { readAddressPlace } from "./local.mjs";
import { capitalWalk } from "./capital-walk.mjs";
import { cityTrees } from "./capital-greens.mjs";

const place = readAddressPlace("ST-0649");
const trees = cityTrees(place);

test("illustrative crowns are repeatable, varied and close to both street examples", () => {
  assert.deepEqual(trees, cityTrees(place));
  assert.deepEqual(place, readAddressPlace("ST-0649"));
  assert.ok(trees.length >= 12000 && trees.length <= 32000);
  assert.ok(new Set(trees.map((t) => t[2])).size > 15);
  for (const [x, y, r] of trees) {
    assert.ok([x, y, r].every((v) => Number.isInteger(v * 10)));
    assert.ok(r >= 0.8 && r <= 4);
  }
  for (const name of ["50 Old Myrtle Grove", "16 Nutmeg Drive"]) {
    const { x, y } = place.doors.find((d) => d.label === name);
    assert.ok(trees.filter(([a, b]) => Math.hypot(x - a, y - b) < 70).length >= 5, name);
  }
});

test("whole crowns stay in yards and parks, clear of roofs, water, walks and the shelter", () => {
  const cells = new Map(),
    planted = new Set();
  for (const tree of trees) {
    const key = Math.floor(tree[0] / 40) + "," + Math.floor(tree[1] / 40);
    if (!cells.has(key)) cells.set(key, []);
    cells.get(key).push(tree);
  }
  function check(flat, gap, closed = false, plot = false) {
    const xs = flat.filter((_, i) => i % 2 === 0),
      ys = flat.filter((_, i) => i % 2);
    const lo = (v) => Math.floor((Math.min(...v) - gap - 4) / 40);
    const hi = (v) => Math.floor((Math.max(...v) + gap + 4) / 40);
    let count = 0;
    for (let u = lo(xs); u <= hi(xs); u++) {
      for (let v = lo(ys); v <= hi(ys); v++) {
        for (const tree of cells.get(u + "," + v) || []) {
          const [x, y, r] = tree;
          let inside = false,
            distance = Infinity;
          for (let i = closed ? 0 : 1; i < xs.length; i++) {
            const j = (i || xs.length) - 1;
            const a = xs[j] - x,
              b = ys[j] - y,
              c = xs[i] - x,
              d = ys[i] - y;
            if (a > 0 !== c > 0 && b > (a * (d - b)) / (c - a)) inside = !inside;
            const dx = c - a,
              dy = d - b;
            if (a * dx + b * dy < 0 && c * dx + d * dy > 0)
              distance = Math.min(distance, Math.abs(a * d - b * c) / Math.hypot(dx, dy));
            else distance = Math.min(distance, Math.hypot(a, b), Math.hypot(c, d));
          }
          if (plot) {
            if (inside && distance >= r) {
              planted.add(tree);
              count++;
            }
          } else if ((closed && inside) || distance < r + gap) {
            assert.fail(`Crown ${tree} conflicts with ${flat.slice(0, 4)}`);
          }
        }
      }
    }
    return count;
  }
  const { buildings, doors, nodes, site, lines, areas } = place;
  let yards = 0;
  for (const [, roof, lot, use] of buildings) {
    check(roof, 0, true);
    if (use !== "store" && check(lot, 0, true, true)) yards++;
  }
  assert.ok(yards > 5000);
  const parks = areas.filter(([k]) => k === "park");
  for (const [, , park] of parks) assert.ok(check(park, 0, true, true) >= 3);
  assert.equal(planted.size, trees.length);
  for (const [kind, , line] of lines)
    if (kind !== "contour") check(line, { lane: 2.1, road: 3, river: 5 }[kind] ?? 0.8);
  for (const d of doors) {
    check(d.path, 0.8);
    if (d.tail != null) check([d.gx, d.gy, ...nodes[d.tail].slice(0, 2)], 0.8);
  }
  for (const [x, y, next] of nodes) if (next != null) check([x, y, ...nodes[next].slice(0, 2)], 0.8);
  check(capitalWalk().xy.flat(), 0.8);
  check(site.outline, 0, true);
  check(site.path, 0.8);
  for (const [, , , pad] of site.pads) check(pad, 0, true);
});

test("the chart may show a road or inlet absent from A4", () => {
  const centre = 700,
    rect = (x) => [
      [0, 0],
      [x, 0],
      [x, 1400],
      [0, 1400],
      [0, 0],
    ];
  const area = rect(1400).flat();
  const empty = { buildings: [], lines: [], doors: [], nodes: [] };
  const scene = {
    ...empty,
    areas: [
      ["land", "", area],
      ["park", "", area],
    ],
    site: { outline: [1, 1, 1, 2, 2, 2], path: [1, 1, 1, 2], pads: [] },
  };
  const chart = {
    islands: [{ xy: rect(1050) }],
    lakes: [{ xy: rect(100) }],
    roads: [
      {
        xy: [
          [centre, -500],
          [centre, 1800],
        ],
      },
    ],
    rivers: [
      {
        xy: [
          [0, 380],
          [1600, 380],
        ],
      },
    ],
  };
  const local = cityTrees(scene, chart);
  assert.ok(local.length > 100);
  for (const [x, y, r] of local) {
    assert.ok(x > 100 + r && x < 1050 - r);
    assert.ok(Math.abs(x - centre) > 3 + r);
    assert.ok(Math.abs(y - 380) > 5 + r);
  }
});
