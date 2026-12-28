import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { gzipSync } from "node:zlib";
import { localRelief, relief } from "./atlas.mjs";
import { groundSample } from "./village-data.mjs";
import { hillsideRelief } from "./slope.mjs";

const dem = relief(),
  id = "ST-0904";
const data = hillsideRelief(id, dem);
const code = readFileSync(new URL("./slope-draw.js", import.meta.url), "utf8");
const { hillsideGrid, hillsideLight } = runInNewContext(code + "\n({hillsideGrid,hillsideLight})", {
  atob,
  Uint8Array,
});
test("Orvan uses the sealed local raster, with a skirt from the national relief", () => {
  const local = localRelief(id);
  assert.throws(() => localRelief("ST-0905"), /Check local walk coverage/);
  assert.throws(() => hillsideRelief("ST-0901", dem), /Orvan/);
  const grid = hillsideGrid(data);
  assert.ok(gzipSync(JSON.stringify(data)).length < 80000);
  assert.equal(grid.length, data.size ** 2);
  const merged = { ...data, width: data.size, height: data.size, grid };
  for (const p of [
    [384700, 8835550],
    [384450, 8835750],
    [384890, 8835510],
  ]) {
    assert.ok(Math.abs(groundSample(merged, p) - groundSample(local, p)) < 0.24);
  }
  for (const p of [
    [384020, 8835500],
    [385520, 8835700],
    [384700, 8834900],
  ]) {
    assert.ok(Math.abs(groundSample(merged, p) - groundSample(dem, p)) < 1.6);
  }
  // Existing terraces climb west from the Orvan guide centre.
  const west = groundSample(merged, [384300, 8835570]),
    east = groundSample(merged, [384400, 8835570]);
  assert.ok(west - east > 2 && west - east < 12);
});
test("the lighting favours slopes facing north-west and fades before every grid edge", () => {
  const lit = hillsideLight(0.06, 0.03, 0);
  const dark = hillsideLight(-0.06, -0.03, 0);
  assert.ok(lit[1] > dark[1] + 70 && lit[3] > 45 && dark[3] > 45);
  assert.ok(hillsideLight(0.06, 0.03, 0.88)[3] < lit[3]);
  assert.equal(hillsideLight(0.06, 0.03, 1)[3], 0);
  assert.equal(hillsideLight(0.06, 0.03, 1.3)[3], 0);
});
test("one projected, north-up texture serves both map styles and the contour overlay", () => {
  let textures = 0,
    strokes = 0,
    segments = 0,
    depth = 0;
  const images = [];
  class Shape {
    moveTo() {}
    lineTo() {
      segments++;
    }
  }
  const env = {
    Uint8Array,
    atob,
    Path2D: Shape,
    scale: 2,
    night: false,
    originX: dem.left,
    originY: dem.top,
    document: {
      createElement() {
        textures++;
        return {
          getContext: () => ({
            createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }),
            putImageData() {},
          }),
        };
      },
    },
    ctx: {
      save() {
        depth++;
      },
      restore() {
        depth--;
      },
      drawImage(_, ...args) {
        images.push(args);
      },
      createRadialGradient() {
        return { addColorStop() {} };
      },
    },
    ink() {
      strokes++;
    },
  };
  const draw = runInNewContext(code + "\ndrawHillside", env);
  draw({ fabric: {} });
  assert.equal(textures, 0);
  const d = { fabric: { relief: data } };
  draw(d);
  env.night = true;
  draw(d);
  assert.equal(textures, 1);
  assert.equal(depth, 0);
  assert.equal(images.length, 2);
  assert.ok(segments > 100 && strokes >= 2);
  assert.deepEqual(images[0], [
    data.left - dem.left,
    dem.top - data.top,
    data.step * data.size,
    data.step * data.size,
  ]);
});
