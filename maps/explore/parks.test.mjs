import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { proposedCity } from "./urban.mjs";
import { parkPlanting } from "./parks.mjs";

const square = [400000, 8800000, 400100, 8800000, 400100, 8800100, 400000, 8800100];
const tile = {
  origin: [400000, 8800000],
  fabric: { parks: [square] },
  lines: [["road", "", [0, -350, 10000, -350]]],
};

function sample(curves) {
  const points = [];
  let [x, y] = curves.at(-1).slice(-2);
  for (const [a, b, c, d, e, f] of curves) {
    for (let i = 1; i <= 16; i++) {
      const t = i / 16,
        u = 1 - t;
      points.push([
        u ** 3 * x + 3 * u * u * t * a + 3 * u * t * t * c + t ** 3 * e,
        u ** 3 * y + 3 * u * u * t * b + 3 * u * t * t * d + t ** 3 * f,
      ]);
    }
    x = e;
    y = f;
  }
  return points;
}

function area(points) {
  return (
    Math.abs(
      points.reduce((sum, [x, y], i) => {
        const [a, b] = points.at(i - 1);
        return sum + (x - a) * (y + b);
      }, 0)
    ) / 2
  );
}

test("a straight street frontage and curved planting on the other sides are stable across zooms", () => {
  const input = structuredClone(tile);
  const [garden] = parkPlanting(input);
  assert.deepEqual(input, tile);
  assert.deepEqual(parkPlanting(input), [garden]);
  const points = sample(garden.lawn);
  const street = points.filter(([, y]) => Math.abs(y - 8800000) < 1e-6);
  assert.ok(street.at(-1)[0] - street[0][0] > 28);
  assert.ok(points.filter(([x, y]) => x > 400001 && x < 400099 && y > 8800001 && y < 8800099).length > 32);
  assert.ok(area(points) < 9400 && area(points) > 6600);
  assert.ok(garden.beds.length > 0);
  assert.ok(garden.groves.length > 2, "Distinct bands of foliage break up the grass at district scale");
  const shifted = {
    ...tile,
    fabric: { parks: [square.map((v) => v + 700)] },
    origin: tile.origin.map((v) => v + 700),
  };
  assert.notDeepEqual(
    parkPlanting(shifted)[0].lawn,
    garden.lawn.map((c) => c.map((v) => v + 700))
  );
});

function contained(ring, [x, y]) {
  let inside = false;
  for (let i = 0; i < ring.length; i += 2) {
    const j = (i + 2) % ring.length,
      a = ring[i],
      b = ring[i + 1],
      dx = ring[j] - a,
      dy = ring[j + 1] - b;
    const t = Math.max(0, Math.min(1, ((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy || 1)));
    if (Math.hypot(x - a - t * dx, y - b - t * dy) < 1e-6) return true;
    if (b > y !== ring[j + 1] > y && x < a + ((y - b) * dx) / dy) inside = !inside;
  }
  return inside;
}

test("both layouts keep planting inside the original park reserves in every settlement", () => {
  const dir = new URL("../tiles/", import.meta.url);
  const files = readdirSync(dir).filter((name) => /^(ST|LC)-.*\.js$/.test(name));
  assert.equal(files.length, 415);
  let count = 0,
    proposals = 0;
  for (const name of files) {
    const source = readFileSync(new URL(name, dir), "utf8");
    const town = JSON.parse(gunzipSync(Buffer.from(source.split('"')[3], "base64")));
    for (const d of [town, proposedCity(town)]) {
      const parks = parkPlanting(d);
      assert.equal(parks.length, d.fabric.parks.length);
      if (d !== town) proposals += parks.length;
      else count += parks.length;
      for (const [i, { lawn, beds, groves }] of parks.entries()) {
        const ring = d.fabric.parks[i];
        for (const [x, y, r] of groves) {
          assert.ok(r > 0);
          for (let k = 0; k < 24; k++)
            assert.ok(
              contained(ring, [x + r * Math.cos((k * Math.PI) / 12), y + r * Math.sin((k * Math.PI) / 12)]),
              d.id + " grove escapes park " + i
            );
        }
        for (const curves of [lawn, ...beds]) {
          const points = sample(curves);
          assert.ok(area(points) > 0, d.id + " empty park " + i);
          for (const point of points)
            assert.ok(contained(ring, point), d.id + " outside park " + i + " at " + point);
        }
      }
    }
  }
  assert.equal(count, 1859);
  assert.equal(proposals, count);
});

test("the planted margin flows into the corners without spikes", () => {
  const [{ lawn }] = parkPlanting(tile);
  for (const [i, [, , c, d, x, y]] of lawn.entries()) {
    const [u, v] = lawn[(i + 1) % lawn.length];
    assert.ok(Math.abs((x - c) * (v - y) - (y - d) * (u - x)) < 1e-5);
    assert.ok((x - c) * (u - x) + (y - d) * (v - y) > 0);
  }
});

test("cached plantings project into the same local metres as roads on both base maps", async () => {
  const { runInNewContext } = await import("node:vm");
  const source = readFileSync(new URL("./parks-draw.js", import.meta.url), "utf8");
  class Shape {
    count = 0;
    moveTo(x, y) {
      assert.ok(x >= 0 && x <= 100 && y >= -100 && y <= 0);
    }
    arc(x, y, r) {
      this.count++;
      this.moveTo(x - r, y - r);
      this.moveTo(x + r, y + r);
    }
    bezierCurveTo(...points) {
      this.count++;
      for (let j = 0; j < points.length; j += 2) this.moveTo(points[j], points[j + 1]);
    }
    closePath() {}
  }
  const fills = [];
  const context = {
    Path2D: Shape,
    originX: 400000,
    originY: 8800000,
    parkPlanting,
    night: false,
    scale: 0.11,
    paint: (shape, color) => fills.push([shape, color]),
  };
  const { parkPaths, drawParks } = runInNewContext(source + "\n({parkPaths,drawParks})", context);
  const paths = parkPaths(tile);
  drawParks(paths);
  context.night = true;
  drawParks(paths);
  assert.equal(fills.length, 6);
  for (let i = 0; i < 3; i++) {
    assert.ok(fills[i][0].count > 0);
    assert.equal(fills[i][0], fills[i + 3][0]);
    assert.notEqual(fills[i][1], fills[i + 3][1]);
  }
});
