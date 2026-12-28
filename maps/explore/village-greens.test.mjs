import test from "node:test";
import assert from "node:assert/strict";
import { readOverview } from "./atlas.mjs";
import { readAddressPlace } from "./local.mjs";
import { fits, bounds } from "./capital-greens.mjs";
import { villageGreens, clearings } from "./village-greens.mjs";

const chart = readOverview();
const near = ([a, b], [x, y]) => Math.hypot(a - x, b - y);
const scenes = ["ST-0739", "ST-0901"].map((id) => {
  const raw = readAddressPlace(id);
  const centre = chart.places.find((p) => p.id === id).xy;
  return { raw, centre, ...villageGreens(raw, chart) };
});

test("village groves and kitchen gardens repeat without changing the address layers", () => {
  for (const { raw, trees, gardens, centre } of scenes) {
    assert.deepEqual({ trees, gardens }, villageGreens(raw, chart));
    assert.deepEqual(raw, readAddressPlace(raw.id));
    assert.ok(trees.length > raw.doors.length * 2);
    assert.ok(gardens.length > raw.doors.length / 5);
    assert.ok(trees.filter((tree) => near(centre, tree) < 150).length > 65);
    const stop = raw.stops.find(([label]) => label.endsWith("tree"));
    assert.ok(trees.some((t) => t[3] === "shade" && t[2] >= 3 && near(stop.slice(1), t) < 25));
    assert.ok(new Set(gardens.map(([kind]) => kind)).size >= 2);
    assert.ok(gardens.every(([, g]) => g.length >= 12 && g.length <= 24));
    assert.ok(
      trees.every(
        ([x, y, r]) => r >= 1.2 && r <= 5 && near([x, y], centre) < (raw.id === "ST-0739" ? 710 : 460)
      )
    );
  }
});

test("Pyr has palm groups while Fenyr has contour strips and market shade", () => {
  const [pyr, fenyr] = scenes;
  const count = (scene, kind) => scene.trees.filter((t) => t[3] === kind).length;
  assert.ok(count(pyr, "palm") > count(pyr, "orchard") && count(pyr, "orchard") > 100);
  assert.equal(count(fenyr, "palm"), 0);
  assert.equal(count(pyr, "pine"), 0);
  assert.ok(count(fenyr, "pine") > 200);
  assert.ok(fenyr.trees.some((t) => t[3] === "shade" && t[2] >= 3 && near(t, fenyr.centre) < 25));
  const terraces = fenyr.gardens.filter(([k]) => k === "beds");
  assert.ok(terraces.length > 35);
  // Match each centreline to a nearby mapped contour segment. The two
  // endpoints use the midpoint of each short edge, despite the taper.
  const contour = fenyr.raw.lines
    .filter(([k]) => k === "contour")
    .flatMap(([, , line]) => {
      const segments = [];
      for (let i = 2; i < line.length; i += 2) {
        const dx = line[i] - line[i - 2],
          dy = line[i + 1] - line[i - 1];
        segments.push([dx, dy, line.slice(i - 2, i + 2)]);
      }
      return segments;
    });
  for (const [, g] of terraces) {
    const dx = g[8] + g[10] - g[0] - g[18],
      dy = g[9] + g[11] - g[1] - g[19];
    assert.ok(
      contour.some(
        ([a, b, segment]) =>
          !fits(segment, g[4], g[5], 900) &&
          Math.abs(a * dy - b * dx) < 0.02 * Math.hypot(a, b) * Math.hypot(dx, dy)
      )
    );
  }
});

test("even a chart-only inlet and lake veto entire groups where they occupy the land", () => {
  const {
    raw,
    centre: [x, y],
  } = scenes[0];
  const box = (left, right) => [
    [left, y - 800],
    [right, y - 800],
    [right, y + 800],
    [left, y + 800],
  ];
  const islands = [{ name: "Pyr", xy: box(x - 800, x + 250) }];
  const lakes = [{ xy: box(x - 150, x - 70) }];
  const { trees, gardens } = villageGreens(raw, { ...chart, islands, lakes });
  const clear = (a, r) => a + r < x + 250 && (a + r < x - 150 || a - r > x - 70);
  assert.ok(trees.length > 0 && gardens.length > 0);
  for (const [a, , r] of trees) assert.ok(clear(a, r));
  for (const [, g] of gardens) for (let i = 0; i < g.length; i += 2) assert.ok(clear(g[i], 0));
});

for (const { raw, trees, gardens, centre } of scenes) {
  test(raw.id + " crowns and garden edges keep the land, roof, path and landmark clearances", () => {
    const checks = [...trees];
    for (const [, g] of gardens) {
      for (let i = 0; i < g.length; i += 2) {
        const j = (i + 2) % g.length;
        const steps = Math.ceil(near(g.slice(i), g.slice(j)) / 0.75);
        for (let s = 0; s < steps; s++)
          checks.push([
            g[i] + ((g[j] - g[i]) * s) / steps,
            g[i + 1] + ((g[j + 1] - g[i + 1]) * s) / steps,
            0,
          ]);
      }
    }
    function check(flat, gap, side) {
      const [w, s, e, n] = bounds(flat);
      for (const [x, y, r] of checks) {
        const d = gap + r;
        if (side !== "inside" && (x < w - d || x > e + d || y < s - d || y > n + d)) continue;
        if (!fits(flat, x, y, d, side)) assert.fail(`Overlap near ${x},${y} with ${flat.slice(0, 4)}`);
      }
    }
    for (const [, roof, lot] of raw.buildings) {
      check(lot, 0.12, "outside");
      check(roof, 0.12, "outside");
    }
    for (const [kind, , line] of raw.lines) if (kind !== "contour") check(line, kind === "river" ? 13 : 1);
    for (const door of raw.doors) {
      check(door.path, 1);
      if (door.tail != null) check([door.gx, door.gy, ...raw.nodes[door.tail].slice(0, 2)], 1);
    }
    for (const [x, y, next] of raw.nodes) if (next != null) check([x, y, ...raw.nodes[next].slice(0, 2)], 1);
    for (const [, x, y] of raw.stops) check([x, y, x, y], 2);
    if (raw.site) {
      check(raw.site.outline, 1, "outside");
      check(raw.site.path, 1);
      for (const [, , , pad] of raw.site.pads) check(pad, 0.8, "outside");
    }
    for (const { xy } of chart.sites) if (near(xy, centre) < 850) check([...xy, ...xy], 2);
    for (const features of [chart.roads, chart.rivers]) {
      for (const { xy } of features)
        for (let i = 1; i < xy.length; i++) {
          const a = xy[i - 1],
            b = xy[i];
          if (!fits([...a, ...b], ...centre, 760)) check([...a, ...b], features === chart.roads ? 3.5 : 13);
        }
    }
    check(raw.areas.find(([k]) => k === "land")[2], 0, "inside");
    const island = chart.islands.find(({ name }) => name === (raw.id === "ST-0739" ? "Pyr" : "Solmara"));
    assert.ok(fits(island.xy.flat(), ...centre, raw.id === "ST-0739" ? 710 : 460, "inside"));
  });
}

test("a field wider than a crown reserves neighbouring cells for roof clearance", () => {
  const edge = [-200, -200, 200, -200, 200, 200, -200, 200];
  const raw = { buildings: [], lines: [], doors: [], nodes: [], stops: [], areas: [["land", "", edge]] };
  const empty = {
    sites: [],
    roads: [],
    rivers: [],
    lakes: [],
    fields: [],
    islands: [{ name: "Solmara", xy: [edge] }],
  };
  const space = clearings(raw, empty, [0, 0], 100, 30);
  space.reserve([15, 1, 15, 2], 1);
  assert.equal(space.clear(40, 2, 27), false);
  assert.equal(space.clear(40, 2, 20), true);
});
