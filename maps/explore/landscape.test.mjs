import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { previewParks } from "./parks.mjs";
import test from "node:test";
import assert from "node:assert/strict";
import { landCover, peaks } from "./atlas.mjs";
import { groundModel, fieldGroup, printOpacity, patchNoise } from "./landscape.mjs";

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
