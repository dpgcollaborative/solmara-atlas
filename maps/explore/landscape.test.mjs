import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { previewParks } from "./parks.mjs";
import test from "node:test";
import assert from "node:assert/strict";
import { landCover, peaks } from "./atlas.mjs";
import {
  groundModel,
  fieldGroup,
  printOpacity,
  patchNoise,
  streetOverview,
  roofOpacity,
  mapRoadSymbol,
} from "./landscape.mjs";

test("the street map gives village lanes, connecting roads and main roads distinct weights", () => {
  const state = { mode: "explore", layer: "places", layout: "proposed", base: "map" };
  assert.ok(streetOverview(state));
  for (const changes of [
    { layer: "access" },
    { mode: "navaro" },
    { base: "terrain" },
    { base: "aerial" },
    { layout: "register" },
  ])
    assert.equal(streetOverview({ ...state, ...changes }), false);
  for (const s of [0.055, 0.1875, 0.32, 0.4, 0.41, 0.55]) {
    const [lane, link, main] = ["lane", "road", "main"].map((kind) => mapRoadSymbol(kind, s));
    assert.ok(lane.width < link.width && link.width < main.width);
    assert.ok(link.width >= 1.55);
    assert.notEqual(lane.fill, main.fill);
  }
  assert.equal(roofOpacity(0.055), 0);
  assert.equal(roofOpacity(0.1875), 0);
  assert.equal(roofOpacity(0.66), 1);
  for (let i = 1; i <= 70; i++) {
    const step = roofOpacity(i / 100) - roofOpacity((i - 1) / 100);
    assert.ok(step >= 0 && step <= 0.05);
  }
});

test("small towns and city windows use the same map at 200 m, including after visiting an address", () => {
  const places = ["small", "large"].map((id) => ({
    id,
    street: true,
    print: [0, "", "", "", [0, 0, 100, 100]],
    bounds: [0, 0, 100, 100],
  }));
  const source = readFileSync(new URL("./street-loader.js", import.meta.url), "utf8");
  const scene = {
    atlas: { places },
    bundle: { streets: { large: [[0, 0, 100, 100]] } },
    state: { mode: "explore", layer: "places", base: "map", layout: "proposed" },
    streetOverview,
    scale: 0.1875,
    streetScale: 0.115,
    theme: "base",
    localCache: new Map(),
    selected: null,
    failedStreets: new Set(),
    pending: new Map(),
    visible: () => true,
    document: { querySelector: () => ({ addEventListener() {} }) },
    townBounds: (p) => p.print[4],
    printOpacity,
    details() {
      assert.fail("unnecessary full village request");
    },
  };
  runInNewContext(source, scene);
  const frame = () => scene.streetScene(true, true, false, null, []);
  const visit = frame();
  assert.equal(visit.towns.length, 2);
  assert.equal(visit.showing.size, 0);
  for (const p of places) scene.localCache.set(p.id, p);
  scene.scale = 0.45;
  assert.equal(frame().showing.size, 2);
  scene.scale = 0.1875;
  assert.equal(frame().towns.length, 2);
  scene.state.base = "terrain";
  assert.equal(frame().showing.size, 1);
});

test("at country scale the same occupied area survives a warm street cache without decoding roofs", () => {
  const { scene } = ruralScene();
  const place = { blocks: [[200, 750, 150]], print: [null, null, null, null, [200, 750, 300, 820]] };
  scene.state = { mode: "explore", layer: "places", base: "map", layout: "proposed" };
  scene.scale = 0.009;
  scene.document.createElement = () => ({
    getContext: () => ({ scale() {}, beginPath() {}, fill() {}, moveTo() {}, arc() {} }),
  });
  scene.readTownPrint = () => assert.fail("country-scale view decoded the full town");
  const cold = scene.townSheet(place, 0.0625);
  place.print[1] = "loaded";
  assert.equal(scene.townSheet(place, 0.0625), cold);
  assert.deepEqual(Array.from(scene.townBounds(place)), [125, 675, 425, 975]);
  scene.scale = 0.055;
  assert.deepEqual(scene.townBounds(place), place.print[4]);
});

test("street strokes stay inside their town sheet when a distant jetty is in frame", () => {
  const { scene } = ruralScene();
  const boxes = [],
    strokes = [];
  let clipped = false;
  Object.assign(scene.ctx, {
    beginPath() {},
    rect(...args) {
      boxes.push(args);
    },
    clip() {
      clipped = true;
    },
  });
  scene.ink = () => strokes.push(clipped);
  scene.scale = 0.1875;
  scene.districtStreets({ x: 200, y: 800, w: 350, h: 450, hasLanes: false, paths: {} }, 1);
  assert.deepEqual(strokes, [true]);
  assert.deepEqual(boxes, [[200, 39200, 350, 450]]);
});

test("the district preview retains paths in villages without lanes", () => {
  const { scene } = ruralScene();
  const marks = [];
  Object.assign(scene.ctx, { beginPath() {}, rect() {}, clip() {} });
  scene.ink = (path, colour, width) => marks.push({ path, width, opacity: scene.ctx.globalAlpha });
  scene.Path2D = class {
    moveTo() {}
    lineTo() {}
  };
  scene.scale = 0.1875;
  const village = scene.districtLines([["path", [0, 0, 100, 0]]]);
  scene.districtStreets(village, 1);
  assert.equal(marks[0].path, village.paths);
  assert.ok(marks[0].width * marks[0].opacity >= 0.8);
});

test("the land mask keeps source classes, with the same metre frame as the relief", () => {
  const { grid, ...meta } = landCover();
  assert.deepEqual(meta, { left: 280000, top: 8910000, width: 330, height: 300, step: 400 });
  assert.equal(grid.length, 330 * 300);
  assert.match(grid, /^[0-6]+$/);
  for (const [code, n] of [0, 91, 615, 284, 20064, 25741, 895].entries())
    if (code) assert.equal(grid.split(String(code)).length - 1, n);
  assert.deepEqual(
    peaks()
      .map((p) => p[2])
      .sort(),
    [2410, 2470, 3000]
  );
});

test("woodland, rock and open land stay distinct and shorelines cannot cast a cliff", () => {
  const dem = { width: 64, height: 64, left: 0, top: 6400, step: 100 };
  const h = new Int16Array(64 * 64).fill(60);
  for (let y = 0; y < 64; y++) h[y * 64] = -9999;
  const mask = { ...dem, width: 16, height: 16, step: 400, grid: "5555544444466666".repeat(16) };
  const model = groundModel(dem, h, mask);
  assert.equal(model.light[32 * 64 + 1], 0);
  assert.ok(model.wood[32 * 64 + 10] > 230);
  const city = groundModel(dem, h, mask, [{ blocks: [[900, 3000, 350]] }]);
  assert.ok(city.wood[32 * 64 + 10] < 45, "Occupied blocks should break the woodland tint");
  assert.equal(model.wood[32 * 64 + 31], 0);
  assert.ok(model.rock[32 * 64 + 55] > 230);
  assert.equal(model.rock[32 * 64 + 10], 0);
});

test("field boundaries stay fixed across zooms and subdivisions can follow the slope", () => {
  const a = fieldGroup(304, 405, 1);
  assert.deepEqual(a, fieldGroup(304, 405, 1));
  assert.notDeepEqual(a, fieldGroup(305, 405, 1));
  assert.ok(a.length >= 4);
  assert.ok(a.every(({ xy, tone }) => xy.length >= 4 && tone >= 0 && tone < 6));
  assert.notDeepEqual(a, fieldGroup(304, 405, 0));
});

test("a missing street tile never clears a visible town", () => {
  assert.equal(printOpacity(0.003, false, false), 0);
  for (const s of [0.019, 0.055, 0.114, 0.117, 0.26, 1]) assert.equal(printOpacity(s, false, false), 1);
  assert.equal(printOpacity(0.055, true, false), 1);
  assert.equal(printOpacity(0.18, true, true), 0);
});

test("preview parks use viable curves even with repeated six metre coordinates", () => {
  const shape = [0, 0, 0, 0, 60, 0, 60, 78, 0, 60, 0, 0];
  const [grove] = previewParks([shape, [12, 12, 12, 12]]);
  assert.ok(grove.lawn.flat().every(Number.isFinite));
  assert.ok(grove.groves.length > 0);
  assert.equal(previewParks([[12, 12, 12, 12]]).length, 0);
});

function ruralScene() {
  const script = readFileSync(new URL("./landscape-draw.js", import.meta.url), "utf8");
  const canvases = [],
    images = [];
  let fields = 0,
    crowns = 0;
  const g = {
    save() {},
    restore() {},
    setTransform(...args) {
      this.transform = args;
    },
    clearRect() {},
    fill() {},
    stroke() {
      fields++;
    },
    drawImage(...args) {
      images.push(args);
    },
  };
  const scene = {
    ctx: g,
    document: {
      createElement(tag) {
        assert.equal(tag, "canvas");
        const context = { ...g };
        const c = { getContext: () => context };
        canvases.push(c);
        return c;
      },
    },
    Path2D: class {
      moveTo() {}
      arc() {
        crowns++;
      }
    },
    path: () => ({ closePath() {} }),
    paint() {},
    ink: () => fields++,
    fieldGroup,
    streetOverview,
    roofOpacity,
    mapRoadSymbol,
    patchNoise,
    clamp: (x, a, b) => Math.min(b, Math.max(a, x)),
    atlas: { meadows: [[7, 95, 0, 7]] },
    dem: { step: 100, width: 400, height: 400 },
    groundData: { wood: new Uint8Array(400 * 400).fill(192) },
    originX: 0,
    originY: 40000,
    scale: 0.055,
    streetScale: 0.115,
    theme: "base",
    night: false,
    width: 393,
    height: 677,
    ratio: 1.5,
    offsetX: -22.75,
    offsetY: -41.5,
  };
  runInNewContext(script, scene);
  function draw(view = {}) {
    images.length = 0;
    Object.assign(scene, view);
    const { width, height, ratio, scale, offsetX, offsetY, originY } = scene;
    scene.canvas = { width: Math.round(width * ratio), height: Math.round(height * ratio) };
    scene.box = [
      -offsetX / scale,
      originY + (offsetY - height) / scale,
      (width - offsetX) / scale,
      originY + offsetY / scale,
    ];
    scene.ruralPaint();
    return { fields, crowns };
  }
  return { scene, draw, canvases, images };
}

test("a pan reuses the ground drawing and covers each device pixel once, even at fractional density", () => {
  const { scene, draw, canvases, images } = ruralScene();
  const first = draw();
  assert.ok(first.fields > 0 && first.crowns > 0);
  assert.ok(images.length > 1, "The fields and crowns should be tiled");
  assert.deepEqual(draw({ offsetX: -24.125, offsetY: -42.125 }), first);
  const { width, height } = scene.canvas;
  const pixels = new Uint8Array(width * height);
  for (const [c, sx, sy, sw, sh, x, y, w, h] of images) {
    assert.ok([x, y, w, h].every(Number.isInteger));
    assert.ok(sx > 0 && sy > 0 && sx + sw < c.width && sy + sh < c.height);
    const [a, , , d, tx, ty] = c.getContext("2d").transform;
    assert.equal((a * w) / sw, scene.scale * scene.ratio);
    assert.equal((d * h) / sh, scene.scale * scene.ratio);
    assert.equal(x + ((tx - sx) * w) / sw, scene.offsetX * scene.ratio);
    assert.equal(y + ((ty - sy) * h) / sh, scene.offsetY * scene.ratio);
    for (let j = Math.max(y, 0); j < Math.min(y + h, height); j++)
      for (let i = Math.max(x, 0); i < Math.min(x + w, width); i++) pixels[j * width + i]++;
  }
  assert.ok(pixels.every((p) => p === 1));
  assert.ok(canvases.reduce((n, c) => n + c.width * c.height, 0) < 2000000);
  const next = draw({ offsetX: -285.125 });
  assert.ok(next.crowns > first.crowns && next.crowns < 2 * first.crowns);
});

test("aerial colours, changed zoom and street detail cannot reuse stale district tiles", () => {
  const { draw, canvases, images } = ruralScene();
  const first = draw();
  const dark = draw({ night: true });
  assert.ok(dark.fields > first.fields && dark.crowns > first.crowns);
  const far = draw({ scale: 0.024 });
  assert.ok(far.fields > dark.fields);
  assert.equal(far.crowns, dark.crowns);
  assert.ok(images.length > 0);
  const street = draw({ scale: 0.16 });
  assert.ok(street.crowns > far.crowns);
  assert.equal(images.length, 0);
  assert.ok(canvases.every((c) => c.width === 0));
});

test("low memory and oversized screens still draw the ground directly", () => {
  const { scene, draw, images, canvases } = ruralScene();
  scene.groundData.wood.fill(0);
  const first = draw({ width: 4000, height: 3000, ratio: 2 });
  assert.equal(first.fields, 3);
  assert.equal(canvases.length, 0);
  const create = scene.document.createElement;
  scene.document.createElement = (tag) => {
    const c = create(tag);
    if (canvases.length === 2) c.getContext = () => null;
    return c;
  };
  const failed = draw({ width: 393, height: 677 });
  assert.ok(failed.fields > first.fields);
  assert.equal(images.length, 0, "Never blend half a tile grid over the direct drawing");
  assert.ok(canvases.every((c) => c.width === 0));
});

test("ridge crests catch light and gullies hold shadow at both country and district scales", () => {
  for (const step of [100, 300]) {
    const dem = { width: 24, height: 24, left: 0, top: 24 * step, step };
    const cover = { ...dem, step: 400, width: 24, height: 24, grid: "4".repeat(576) };
    const mid = 12 * 24 + 12;
    function shade(profile) {
      const heights = Int16Array.from({ length: 576 }, (_, k) => 1300 + profile((k % 24) - 12) * step);
      return groundModel(dem, heights, cover).light[mid];
    }
    assert.equal(
      shade(() => 0),
      0
    );
    assert.ok(shade((x) => -Math.abs(x) * 0.4) > 10);
    assert.ok(shade((x) => Math.abs(x) * 0.4) < -10);
    assert.ok(shade((x) => x * 0.2) > 30 && shade((x) => x * 0.2) < 75);
  }
});

test("rock faces read differently from gullies within the same exposed highland class", () => {
  const dem = { width: 32, height: 32, left: 0, top: 3200, step: 100 };
  const cover = { ...dem, width: 8, height: 8, step: 400, grid: "6".repeat(64) };
  const h = Int16Array.from({ length: 32 * 32 }, (_, k) => 1900 + 90 * Math.cos(((k % 32) * Math.PI) / 4));
  const { rock } = groundModel(dem, h, cover);
  const crest = 16 * 32 + 16;
  assert.ok(rock[crest] - rock[crest + 4] > 55);
  assert.ok(rock[crest + 4] > 100);
});

test("forest light varies within a stand and recedes at the occupied edge without moving canopy centres", () => {
  const dem = { width: 64, height: 64, left: 0, top: 6400, step: 100 };
  const h = new Int16Array(64 * 64).fill(400);
  const mask = { ...dem, width: 16, height: 16, step: 400, grid: "5555555555444444".repeat(16) };
  const { wood, woodTint } = groundModel(dem, h, mask, [{ blocks: [[1500, 3000, 400]] }]);
  const i = 32 * 64;
  assert.equal(wood[i + 15], 32);
  assert.equal(wood[i + 14], 255);
  assert.ok(woodTint[i + 15] < 70 && woodTint[i + 14] < 205);
  assert.equal(woodTint[i + 48], 0);
  const stand = woodTint.slice(10 * 64 + 4, 10 * 64 + 35);
  assert.ok(Math.max(...stand) - Math.min(...stand) > 24);
  assert.ok(Math.min(...stand) > 145);
});

test("planted rows follow the long parcel edge, are clipped to the true ring and survive a style change", () => {
  const { scene } = ruralScene();
  const plot = {
    xy: [
      [100, 100],
      [220, 190],
      [205, 210],
      [186, 188],
      [85, 120],
      [100, 100],
    ],
    tone: 3,
  };
  const ring = {},
    strokes = [],
    clips = [];
  let saves = 0;
  scene.Path2D = class {
    segments = [];
    moveTo(x, y) {
      this.start = [x, y];
    }
    lineTo(x, y) {
      this.segments.push([this.start, [x, y]]);
    }
  };
  Object.assign(scene.ctx, {
    save() {
      saves++;
    },
    restore() {
      saves--;
    },
    clip(shape) {
      clips.push(shape);
    },
    stroke(shape) {
      strokes.push(shape);
    },
  });
  scene.ink = (shape) => strokes.push(shape);
  scene.scale = 0.023;
  scene.drawFarmPlot(plot, ring);
  assert.deepEqual(clips, []);
  scene.scale = 0.8;
  scene.drawFarmPlot(plot, ring);
  const rows = strokes.find((p) => p.segments?.length);
  assert.ok(rows.segments.length >= 3);
  for (const [[a, b], [c, d]] of rows.segments) assert.ok(Math.abs((b - d) / (c - a) - 0.75) < 1e-6);
  strokes.length = 0;
  scene.night = true;
  scene.scale = 1.3;
  scene.drawFarmPlot(plot, ring);
  assert.ok(strokes.includes(rows));
  assert.deepEqual(clips, [ring, ring]);
  assert.equal(saves, 0);
});

test("the starter view uses occupied clusters until each full town print arrives", () => {
  const { scene } = ruralScene();
  const arcs = [],
    boxes = [];
  const place = {
    blocks: [
      [200, 750, 150],
      [350, 750, 150],
    ],
    print: [null, null, null, null, [255, 780, 385, 865]],
  };
  scene.state = { mode: "explore" };
  scene.readTownPrint = (print) => {
    assert.notEqual(print[1], null);
    return { roofs: [260, 810, 10, 20], roads: [], parks: [] };
  };
  scene.previewParks = previewParks;
  scene.document.createElement = () => ({
    getContext: () => ({
      scale() {},
      beginPath() {},
      fill() {},
      stroke() {},
      moveTo() {},
      arc(...args) {
        arcs.push(args);
      },
      fillRect(...args) {
        boxes.push(args);
      },
    }),
  });
  const first = scene.townSheet(place, 0.125);
  assert.ok(arcs.length > place.blocks.length && !boxes.length);
  assert.ok(arcs.every(([x, y, r]) => x > r && y > r && x + r < first.w && y + r < first.h));
  assert.equal(scene.townSheet(place, 0.125), first);
  place.print[1] = "loaded";
  const full = scene.townSheet(place, 0.125);
  assert.notEqual(full, first);
  assert.ok(boxes.length > 0);
});

test("zooming through the first leaf details keeps the phone drawing budget stable", () => {
  const { scene, draw } = ruralScene();
  scene.offsetX = scene.offsetY = 0;
  const before = draw({ scale: 0.23 }).crowns;
  const after = draw({ scale: 0.231 }).crowns - before;
  assert.ok(before > 0 && after < 1.3 * before, "Do not add every lobe in the same frame");
});

test("close woodland develops overlapping lobes on the same national canopy centres", () => {
  const { draw, scene } = ruralScene();
  const arcs = [];
  const colours = new Set();
  scene.ctx.fill = function () {
    colours.add(this.fillStyle);
  };
  scene.Path2D = class {
    moveTo() {}
    arc(x, y, r) {
      arcs.push([x, y, r]);
    }
  };
  scene.groundData.wood.fill(0);
  for (let i = 3; i < 9; i++) scene.groundData.wood[3 * 400 + i] = 255;
  draw({ scale: 0.1 });
  const far = arcs.splice(0);
  colours.clear();
  assert.ok(far.length > 0);
  draw({ scale: 0.55, height: 850, width: 850 });
  assert.ok(arcs.length > far.length);
  assert.ok(colours.size >= 3, "Break up contiguous woodland with multiple leaf tones");
  assert.ok(far.every(([x, y, r]) => arcs.some(([a, b, c]) => x === a && y === b && r === c)));
});

function riverScene() {
  const { scene } = ruralScene();
  const calls = [];
  let depth = 0;
  const reaches = [4, 81, 625, 700].map((area) => ({
    area,
    bounds: area !== 700,
    far: { area },
    near: { area },
  }));
  scene.visible = (bounds) => bounds;
  scene.regionalFill = () => false;
  Object.assign(scene.ctx, {
    save() {
      depth++;
    },
    restore() {
      depth--;
    },
    setLineDash(pattern) {
      assert.equal(pattern.length, 0);
    },
    stroke(path) {
      calls.push({ path, width: this.lineWidth * scene.scale, color: this.strokeStyle });
    },
  });
  return (scale, base = "map", regional = false) => {
    calls.length = 0;
    Object.assign(scene, { scale, state: { base }, night: base === "aerial", regionalFill: () => regional });
    const key = scale < 0.039 ? "far" : "near";
    scene.drawRiverNetwork(reaches, (f) => f[key]);
    assert.equal(depth, 0);
    assert.ok(calls.every(({ path }) => reaches.some((f) => path === f[key])));
    return calls;
  };
}

test("district rivers shade all banks before the water, following existing visibility and line detail", () => {
  const draw = riverScene();
  assert.deepEqual(draw(0.05, "map", true), []);
  assert.deepEqual(
    draw(0.005).map((s) => s.path.area),
    [81, 625]
  );
  const hues = new Set();
  for (const style of ["map", "aerial", "terrain"]) {
    for (const scale of [0.015, 0.026, 0.027, 0.04, 0.1]) {
      const strokes = draw(scale, style);
      const areas = scale > 0.026 ? [4, 81, 625] : [81, 625];
      assert.deepEqual(
        strokes.map((s) => s.path.area),
        [...areas, ...areas]
      );
      for (let i = 0; i < areas.length; i++) {
        const bank = strokes[i],
          water = strokes[i + areas.length];
        assert.notEqual(bank.color, water.color);
        assert.ok(bank.width > water.width && bank.width - water.width <= 1.5);
        assert.ok(water.width >= 0.5);
        hues.add(water.color);
      }
    }
  }
  assert.equal(hues.size, 3);
});

test("at street crossings every painted river stays inside its original bridge opening", () => {
  const draw = riverScene();
  const before = draw(0.11499).at(-1).width;
  assert.ok(Math.abs(draw(0.11501).at(-1).width - before) < 0.01);
  for (const scale of [0.115, 0.25, 1, 4, 12]) {
    const strokes = draw(scale);
    for (const [area, w] of [
      [4, 0.5],
      [81, 1],
      [625, 2],
    ]) {
      const widths = strokes.filter((s) => s.path.area === area).map((s) => s.width);
      const original = Math.max(w, Math.min(28, scale * (w * 3 + 2.5)));
      assert.ok(Math.abs(Math.max(...widths) - original) < 1e-9);
      assert.ok(widths.every((width) => width > 0));
    }
  }
});
