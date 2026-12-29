import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { streetOverview, mapRoadSymbol } from "./landscape.mjs";
import { runInNewContext } from "node:vm";
import { streetProfile } from "./settlement.mjs";

const source = readFileSync(new URL("./settlement-draw.js", import.meta.url), "utf8");
function painter() {
  const strokes = [];
  class Path2D {
    parts = [];
    moveTo(x, y) {
      this.parts.push([[x, y]]);
    }
    lineTo(x, y) {
      this.parts.at(-1).push([x, y]);
    }
  }
  const scene = {
    ctx: { save() {}, restore() {}, translate() {} },
    originX: 500,
    originY: 800,
    Path2D,
    streetOverview,
    mapRoadSymbol,
    state: {},
    scale: 3,
    night: false,
    clamp: (x, l, h) => Math.max(l, Math.min(x, h)),
    streetProfile,
    streetKind: (d, kind, xy) => (xy === d.omit ? null : kind),
    ink: (p, colour, w, dash) => strokes.push({ p, colour, w, dash }),
  };
  runInNewContext(source, scene);
  function paint(tile) {
    strokes.length = 0;
    scene.localStreets(tile, new Map(tile.lines.map(([kind]) => [kind, kind])));
    return strokes;
  }
  return { scene, paint };
}

test("arterial dividers stop at a side street and an oblique crossing across several segments", () => {
  const { paint } = painter();
  const tile = {
    origin: [510, 790],
    fabric: { style: "Urban infill" },
    lines: [
      ["road", "Main", [0, 0, 2900, 0, 3000, 0, 9000, 0]],
      ["lane", "North", [3000, 0, 3000, 1200]],
      ["infill", "", [5800, -500, 6200, 500]],
      ["lane", "Near", [8000, 100, 8000, 1200]],
    ],
  };
  const before = structuredClone(tile);
  const divider = () => paint(tile).find(({ dash }) => dash?.length)?.p;
  const line = divider();
  assert.equal(line.parts.length, 3);
  assert.equal(divider(), line, "panning must reuse the cut paths");
  const [first, middle, last] = line.parts;
  assert.ok(first.at(-1)[0] <= 37 && middle[0][0] >= 43);
  assert.ok(middle.at(-1)[0] <= 67 && last[0][0] >= 73);
  assert.ok(last.at(-1)[0] > 90);
  assert.ok(line.parts.flat().every(([, y]) => y === 10));
  assert.deepEqual(tile, before);
});

test("the capital and styled towns pave all junction arms after the last kerb", () => {
  const { paint, scene } = painter();
  const lines = ["main", "road", "infill", "lane"].map((k, i) => [k, "", [0, i * 2000, 5000, i * 2000]]);
  for (const fabric of [{}, { style: "Market streets" }]) {
    const tile = { origin: [500, 800], fabric, lines };
    for (const night of [false, true]) {
      scene.night = night;
      const strokes = paint(tile);
      const face = (k, width) => strokes.findIndex((s) => s.p === k && s.w === width * scene.scale);
      const first = face("lane", 4.2);
      const main = face("main", 7.2);
      assert.ok(first > 0 && first < face("infill", 5.25) && face("infill", 5.25) < face("road", 5.9));
      assert.ok(main > face("road", 5.9));
      assert.ok(strokes.slice(first).every((s) => s.p !== "main" || s.w <= 7.2 * scene.scale));
      assert.notEqual(strokes[first].colour, strokes[main].colour);
    }
  }
});

test("a village path stays visible without plank marks, with one jetty at the landing", () => {
  const { paint, scene } = painter();
  const village = {
    origin: [500, 800],
    fabric: { village: "pyr" },
    lines: ["trail", "path", "jetty"].map((k) => [k, "", [0, 0, 100, 0]]),
  };
  scene.state.view = "landing";
  const strokes = paint(village);
  assert.ok(strokes.some((s) => s.p === "path"));
  assert.ok(!strokes.some((s) => s.p === "jetty" || s.dash?.length));
  scene.state.view = "streets";
  assert.ok(paint(village).some((s) => s.p === "jetty" && s.dash?.length));
  scene.scale = 0.22;
  assert.ok(paint(village).some((s) => s.p === "trail"));
});

test("village tracks remain subordinate to lanes while zooming out", () => {
  const { paint, scene } = painter();
  const tile = {
    origin: [500, 800],
    fabric: { village: "marindi", style: "Market streets" },
    lines: ["lane", "trail", "path", "road", "main"].map((k) => [k, "", [0, 0, 100, 0]]),
  };
  for (const scale of [0.1, 0.18, 0.32]) {
    scene.scale = scale;
    const surfaces = new Map(paint(tile).map(({ p, w }) => [p, w]));
    assert.ok(surfaces.get("path") < surfaces.get("trail"));
    assert.ok(surfaces.get("trail") < surfaces.get("lane"));
    assert.ok(surfaces.get("lane") < surfaces.get("road"));
    assert.ok(surfaces.get("road") < surfaces.get("main"));
  }
});
