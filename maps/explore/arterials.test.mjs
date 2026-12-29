import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { streetOverview, mapRoadSymbol } from "./landscape.mjs";
import { runInNewContext } from "node:vm";
import { roadKey, streetBends } from "./arterials.mjs";

const source = (name) => readFileSync(new URL(name + ".js", import.meta.url), "utf8");

function scene() {
  const strokes = [];
  const guide = {
    type: "main road",
    xy: [
      [407616.69, 8882623.67],
      [407790, 8881921],
      [407791.69, 8881606.51],
    ],
  };
  const side = { type: "local road", xy: [guide.xy.at(-1), [407838.13, 8881599.03]] };
  const town = {
    origin: [407796.04, 8881307.55],
    bounds: [406000, 8880000, 408000, 8885000],
    lines: [
      ["road", "Island Road", [-17935, 131612, -942, 61232, -435, 29896]],
      ["road", "Navaro Hospital Road", [-435, 29896, 4209, 29148]],
      ["lane", "Old Crane Place", [-4315, 61647, 2174, 63078]],
    ],
  };
  const view = {
    roadKey,
    streetOverview,
    mapRoadSymbol,
    state: {},
    mapOnly: false,
    streetTile: (d) => d,
    scale: 0.081,
    night: false,
    atlas: { roads: [guide, side] },
    frameStreets: new Map(),
    ink: (line, colour, width) => strokes.push({ line, colour, width }),
  };
  runInNewContext(source("settlement-draw"), view);
  const draw = source("draw");
  runInNewContext(draw.slice(draw.indexOf("const roadClasses ="), draw.indexOf("function geography(")), view);
  return { view, strokes, guide, side, town };
}

test("all regional edges go down before paving, including at a main road junction", () => {
  const { view, strokes, guide, side } = scene();
  for (const scale of [0.003, 0.081, 0.39, 1.2]) {
    view.scale = scale;
    strokes.length = 0;
    view.drawRoads([guide, side, { type: "trail" }, { type: "ferry" }], (f) => f);
    assert.deepEqual(
      strokes.map((s) => s.line),
      [side, guide, side, guide]
    );
    const [outer, trunk, local, main] = strokes.map((s) => s.width);
    assert.ok(outer > local && trunk > main && main > local);
    if (scale === 0.081) assert.ok(trunk < 3 && local >= 1 && outer < 2.5);
    if (scale >= 1) assert.ok(main >= 7 * scale && local >= 5 * scale);
  }
});

test("town detail takes over complete roads once, leaving clipped approaches on the chart", () => {
  const { view, strokes, guide, side, town } = scene();
  const kinds = town.lines.map(([kind, , flat]) => view.streetKind(town, kind, flat));
  assert.deepEqual(kinds, ["main", "road", "lane"]);
  const clipped = { ...town, lines: [["road", "", [-179604, 150000, -435, 29896]]] };
  assert.equal(view.streetKind(clipped, "road", clipped.lines[0][2]), null);
  view.frameStreets.set("neighbour", clipped);
  view.drawRoads([guide, side], (f) => f);
  assert.equal(strokes.length, 4);
  view.frameStreets.set("Navaro", town);
  view.drawRoads([guide, side], (f) => f);
  assert.equal(strokes.length, 4);
  view.frameStreets.clear();
  view.drawRoads([guide, side], (f) => f);
  assert.equal(strokes.length, 8);
});

test("shared roads continue across town boundaries with a single surface at each junction", () => {
  const { view, strokes } = scene();
  const first = {
    origin: [407791.69, 8881606.51],
    lines: [
      ["road", "Navaro Hospital Road", [0, 0, 2000, 0, 4644, -748]],
      ["lane", "Near", [500, -800, 500, 0]],
    ],
  };
  const second = {
    origin: [407811.69, 8881606.51],
    lines: [
      ["road", "Navaro Hospital Road", [2644, -748, 0, 0, -2000, 0]],
      ["lane", "Across", [2080, -950, 2080, 1000]],
    ],
  };
  const third = { ...first, lines: [structuredClone(first.lines[0])] };
  const before = structuredClone([first, second, third]);
  const route = view.atlas.roads[1];
  const draw = (tiles) => {
    view.frameStreets.clear();
    for (const [key, tile] of tiles) view.frameStreets.set(key, tile);
    view.resolveStreetCopies();
    view.drawRoads([route], (f) => f);
    assert.equal(strokes.length, 0, "the whole chart line stays hidden while local sections meet");
    return [...view.frameStreets.values()].map((d) => d.lines.find((l) => l[0] === "road")?.[2]);
  };
  const pair = [
    ["first", first],
    ["second", second],
    ["third", third],
  ];
  const [left, right, empty] = draw(pair);
  assert.equal(empty, undefined);
  assert.ok(left.at(-2) > 2000 && left.at(-2) < 4080);
  assert.deepEqual(Array.from(left.slice(0, 4)), [0, 0, 2000, 0]);
  assert.deepEqual(Array.from(right.slice(0, 2)), [2644, -748]);
  assert.ok(Math.abs(left.at(-2) - 2000 - right.at(-2)) < 0.001);
  assert.ok(Math.abs(left.at(-1) - right.at(-1)) < 0.001);
  assert.equal(view.streetKind(view.frameStreets.get("first"), "road", left), "road");
  assert.equal(draw(pair)[0], left, "reuse the road and building caches when panning");
  const [noRoad, other, one] = draw(pair.toReversed());
  assert.equal(noRoad, undefined);
  assert.deepEqual(one, left);
  assert.deepEqual(other, right);
  assert.deepEqual(draw(pair.slice(1)), [second.lines[0][2], undefined]);
  assert.deepEqual(draw(pair.slice(2)), [third.lines[0][2]]);
  assert.deepEqual([first, second, third], before);
});

test("district sheets print lanes more clearly than footpaths and leave the trunk to the chart", () => {
  const lines = [];
  const g = {
    scale() {},
    beginPath() {},
    fill() {},
    moveTo(x) {
      this.start = x;
    },
    lineTo() {},
    stroke() {
      lines.push([this.start, this.lineWidth]);
    },
  };
  const scene = {
    document: { createElement: () => ({ getContext: () => g }) },
    streetOverview,
    mapRoadSymbol,
    state: { mode: "explore" },
    scale: 0.081,
    atlas: { meadows: [] },
    night: false,
    readTownPrint: () => ({
      roofs: [],
      parks: [],
      roads: [
        ["road", [20, 6, 40, 6]],
        ["lane", [0, 5, 40, 5]],
        ["path", [10, 8, 12, 8]],
      ],
    }),
    previewParks: () => [],
  };
  runInNewContext(source("landscape-draw"), scene);
  const town = { print: [0, 0, 0, 0, [0, 0, 50, 50]] };
  scene.townSheet(town, 0.125);
  assert.deepEqual(
    lines.map(([x]) => x),
    [10, 0]
  );
  assert.ok(lines[1][1] >= 7 && lines[1][1] > lines[0][1]);
  scene.scale = 0.35;
  scene.townSheet(town, 0.125);
  assert.ok(lines.at(-1)[1] < 5.9, "a lane stays narrower than a collector on the way into street detail");
});

test("Corek follows West Coast Road through both chart resolutions and the A4 handoff", () => {
  const { view, strokes } = scene();
  const xy = [
    [332254.15, 8873636.13],
    [332012.92, 8872887.32],
    [331543.5, 8872063.37],
  ];
  const town = {
    origin: [331330.1, 8873595.83],
    lines: [
      ["road", "West Coast Road", [92405, 4030, 88209, -36914, 69684, -71979, 36993, -99579, 21340, -153246]],
    ],
  };
  const guide = { type: "main road", xy };
  const before = structuredClone({ guide, town });
  const bends = streetBends([guide]);
  bends.add(town);
  const reverse = structuredClone(town);
  reverse.lines[0][2] = [21340, -153246, 36993, -99579, 69684, -71979, 88209, -36914, 92405, 4030];
  bends.add(reverse);
  reverse.lines[0][2][2]++;
  assert.throws(() => bends.add(reverse), /conflicting/i);
  assert.deepEqual({ guide, town }, before);
  view.atlas.streetBends = bends.result();
  Object.assign(view, { path: (p) => p, outline: (p) => p });
  const draw = source("draw");
  runInNewContext(
    draw.slice(draw.indexOf("function boundsOf("), draw.indexOf("function path(")) +
      draw.slice(draw.indexOf("function prepareLines("), draw.indexOf("for (const group of chartGroups)")),
    view
  );
  for (const source of [[xy[0], xy.at(-1)], xy]) {
    const f = { ...guide, xy: source };
    view.prepareLines([f]);
    view.drawRoads([f], (r) => r.near, true);
    assert.deepEqual(structuredClone(strokes.at(-1).line), [
      xy[0],
      [332212.19, 8873226.69],
      [332026.94, 8872876.04],
      [331700.03, 8872600.04],
      xy.at(-1),
    ]);
    view.drawRoads([f], (r) => r.near, false);
    assert.deepEqual(strokes.at(-1).line, source, "retain the regional chart for analysis");
    assert.equal(f.xy, source);
  }
});

test("straight A4 roads discard chart bends, while partial roads and trails stay unchanged", () => {
  const { guide, side, town } = scene();
  const bends = streetBends([guide, side, { ...guide, type: "trail" }]);
  bends.add({
    ...town,
    lines: [
      ["road", "", [-17935, 131612, -435, 29896]],
      ["road", "", [-435, 29896, 0, 0]],
    ],
  });
  assert.deepEqual(bends.result(), { 0: [] });
});

test("clipped chart links match the adjoining street pavement at close zoom", () => {
  const { view, guide, side, strokes } = scene();
  view.scale = 1.2;
  for (const night of [false, true]) {
    view.night = night;
    view.drawRoads([guide, side], (r) => r, true);
    assert.deepEqual(
      strokes.slice(-2).map((s) => s.colour),
      night ? ["#928c80", "#81796c"] : ["#c9c2b4", "#d3b98f"]
    );
  }
});
