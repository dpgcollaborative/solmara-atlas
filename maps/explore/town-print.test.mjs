import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { gunzipSync, gzipSync } from "node:zlib";
import { proposedCity } from "./urban.mjs";
import { readTownPrint, townPrint } from "./town-print.mjs";

const dir = new URL("../tiles/", import.meta.url);
function tile(id) {
  const script = readFileSync(new URL(id + ".js", dir), "utf8");
  return JSON.parse(gunzipSync(Buffer.from(script.split('"')[3], "base64")));
}

test("the standalone decoder places Navaro and rural roofs on their designed streets", () => {
  const decode = Function("return " + readTownPrint.toString())();
  for (const id of ["ST-0649", "LC-010101-01"]) {
    const raw = tile(id),
      city = proposedCity(raw),
      source = JSON.stringify(raw),
      data = JSON.parse(JSON.stringify(townPrint(raw))),
      { roofs, roads, parks, bounds } = decode(data);
    assert.deepEqual(bounds, data[0]);
    const [west, south, east, north] = data[4];
    assert.ok(
      (east - west) * (north - south) < (bounds[2] - bounds[0]) * (bounds[3] - bounds[1]),
      "Exclude distant highways from the town sheet"
    );
    for (let i = 0; i < roofs.length; i += 4)
      assert.ok(roofs[i] >= west && roofs[i] <= east && roofs[i + 1] >= south && roofs[i + 1] <= north);
    assert.equal(JSON.stringify(raw), source);
    assert.deepEqual(new Set(roads.map(([kind]) => kind)), new Set(city.lines.map(([kind]) => kind)));
    assert.equal(parks.length, city.fabric.parks.length);
    for (const [i, ring] of parks.entries()) {
      assert.equal(ring.length, city.fabric.parks[i].length);
      assert.ok(ring.every((v, j) => Math.abs(v - city.fabric.parks[i][j]) <= 3));
    }
    const centres = [];
    for (let i = 0; i < roofs.length; i += 4) {
      assert.ok(roofs[i + 2] > 0 && roofs[i + 3] > 0);
      centres.push(roofs.slice(i, i + 4).join(","));
    }
    const expected = city.buildings.map(([ring]) => {
      const dimensions = [];
      const centre = city.origin.map((o, axis) => {
        const v = ring.filter((_, j) => j % 2 === axis);
        dimensions.push(5 * Math.round((Math.max(...v) - Math.min(...v)) / 500) || 2);
        return 6 * Math.round((o + (Math.min(...v) + Math.max(...v)) / 200) / 6);
      });
      return centre.concat(dimensions).join(",");
    });
    assert.deepEqual(centres.sort(), expected.sort());
  }
});

test("all town prints fit the national payload and their own culling bounds", () => {
  const names = readdirSync(dir).filter((name) => /^(ST|LC)-.*\.js$/.test(name));
  assert.equal(names.length, 415);
  const prints = names.map((name) => {
    const local = tile(name.slice(0, -3)),
      data = townPrint(local),
      {
        bounds: [left, bottom, right, top],
        roads,
        parks,
        roofs,
      } = readTownPrint(data);
    const inside = (x, y) => x >= left && x <= right && y >= bottom && y <= top;
    assert.equal(roofs.length, local.buildings.length * 4);
    for (let i = 0; i < roofs.length; i += 4) assert.ok(inside(roofs[i], roofs[i + 1]), name);
    for (const line of [...parks, ...roads.map(([, points]) => points)]) {
      assert.ok(line.length >= 4);
      for (let i = 0; i < line.length; i += 2) assert.ok(inside(line[i], line[i + 1]), name);
    }
    const vertices = new Set();
    for (const [kind, line] of roads) {
      for (let i = 0; i < line.length; i += 2) vertices.add([kind, line[i], line[i + 1]].join());
    }
    const point = (p) => p.map((v, axis) => 6 * Math.round((local.origin[axis] + v / 100) / 6)).join();
    for (const [kind, , path] of proposedCity(local).lines) {
      const first = point(path.slice(0, 2)),
        last = point(path.slice(-2));
      if (first === last) continue;
      assert.ok(vertices.has(kind + "," + first) && vertices.has(kind + "," + last), name + " " + kind);
    }
    return data;
  });
  const bytes = gzipSync(JSON.stringify(prints)).length;
  assert.ok(bytes <= 650000, bytes + " bytes");
});
