import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { readOverview, relief } from "./atlas.mjs";
import { readAddressPlace } from "./local.mjs";
import { bounds, fits } from "./capital-greens.mjs";
import { groundSample } from "./village-data.mjs";
import { fieldLandscape } from "./fields.mjs";

const chart = readOverview(),
  dem = relief();
const scenes = ["ST-0692", "ST-0904"].map((id, i) => {
  const tile = { id, origin: chart.places.find((p) => p.id === id).xy };
  const raw = readAddressPlace(id);
  const style = i ? "Hillside paths" : "Irrigated plots";
  const make = () => fieldLandscape(tile, raw, chart, dem, style);
  const fields = make();
  const absolute = (ring) => ring.map((v, j) => tile.origin[j % 2] + v / 100);
  return {
    id,
    tile,
    raw,
    make,
    fields,
    strips: fields.strips.map(([, r]) => absolute(r)),
    channels: fields.channels.map(absolute),
  };
});

for (const { id, tile, raw, make, fields, strips, channels } of scenes) {
  test(id + " field groups are reproducible and leave all registered features intact", () => {
    assert.deepEqual(make(), fields);
    assert.deepEqual(raw, readAddressPlace(id));
    assert.ok(strips.length > 150);
    assert.ok(fields.trees.length > 150);
    assert.ok(new Set(fields.strips.map(([tone]) => tone)).size >= 5);
    assert.ok(strips.every((ring) => ring.length >= 12 && !(ring.length % 4)));
  });

  test(id + " field edges, channels and crowns avoid roads, parks, yards and water", () => {
    const points = [...fields.trees];
    function trace(flat, radius) {
      for (let i = 2; i < flat.length; i += 2) {
        const x = flat[i - 2],
          y = flat[i - 1],
          dx = flat[i] - x,
          dy = flat[i + 1] - y;
        const steps = Math.ceil(Math.hypot(dx, dy) / 3);
        for (let j = 0; j <= steps; j++) points.push([x + (dx * j) / steps, y + (dy * j) / steps, radius]);
      }
    }
    for (const ring of strips) trace([...ring, ...ring.slice(0, 2)], 2.35);
    for (const channel of channels) trace(channel, 1.95);
    for (const pond of fields.ponds) {
      const ring = pond.map((v, j) => v / 100 + tile.origin[j % 2]);
      trace([...ring, ...ring.slice(0, 2)], 1.6);
    }
    const groups = new Map();
    const cell = (x) => Math.floor(x / 32);
    for (const point of points) {
      const key = cell(point[0]) + "," + cell(point[1]);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(point);
    }
    function check(flat, gap, side) {
      const [w, s, e, n] = bounds(flat),
        pad = gap + 5;
      for (let i = cell(w - pad); i <= cell(e + pad); i++)
        for (let j = cell(s - pad); j <= cell(n + pad); j++)
          for (const [x, y, r] of groups.get(i + "," + j) || [])
            assert.ok(fits(flat, x, y, gap + r, side), [x, y, r, gap, side].join(","));
    }
    for (const [, roof, lot] of raw.buildings) {
      check(lot, 0.4, "outside");
      check(roof, 0.4, "outside");
    }
    for (const [kind, , line] of raw.lines)
      if (kind !== "contour") check(line, { road: 4, river: 13, lane: 2.8 }[kind] ?? 1.4);
    for (const [kind, , shape] of raw.areas)
      if (kind === "park" || kind === "field") check(shape, 0.3, "outside");
    for (const door of raw.doors) check(door.path, 1.2);
    const land = raw.areas.find(([k]) => k === "land")[2];
    for (const [x, y, r] of points.filter((_, i) => !(i % 23))) assert.ok(fits(land, x, y, r, "inside"));
  });
}

test("Orvan benches follow the hillside while Odrena has irrigation runs", () => {
  const [plain, hill] = scenes;
  assert.ok(plain.channels.length > 20);
  assert.equal(hill.channels.length, 0);
  assert.ok(hill.fields.trees.filter((t) => t[3] === "pine").length > 100);
  let aligned = 0;
  for (const strip of hill.strips) {
    const end = strip.length / 2 - 2;
    const dx = strip[end] - strip[0],
      dy = strip[end + 1] - strip[1];
    const x = strip[0] + dx / 2,
      y = strip[1] + dy / 2;
    const along = Math.abs(
      groundSample(dem, [x + dx / 2, y + dy / 2]) - groundSample(dem, [x - dx / 2, y - dy / 2])
    );
    const across = Math.abs(
      groundSample(dem, [x + dy / 2, y - dx / 2]) - groundSample(dem, [x - dy / 2, y + dx / 2])
    );
    if (along < across) aligned++;
  }
  assert.ok(aligned > hill.strips.length * 0.9);
});
test("garden planting and neighbouring hamlets retain priority over illustrative fields", () => {
  for (const { tile, raw, fields, strips } of scenes) {
    const [x, y] = fields.trees[0];
    const fabric = { trees: [[x, y, 4, "shade"]], gardens: [["garden", fields.strips[0][1]]] };
    const style = fields.hill ? "Hillside paths" : "Irrigated plots";
    const redo = fieldLandscape(tile, raw, chart, dem, style, fabric);
    for (const [e, n, r] of redo.trees) {
      assert.ok(Math.hypot(e - x, n - y) > r + 4);
      assert.ok(fits(strips[0], e, n, r, "outside"));
    }
    const others = chart.places.filter((p) => p.id !== tile.id);
    for (const [, flat] of redo.strips) {
      const ring = flat.map((v, i) => tile.origin[i % 2] + v / 100);
      assert.ok(fits(ring, x, y, 4, "outside"));
      assert.ok(fits(strips[0], ring[0], ring[1], 0, "outside"));
      for (const { xy } of others)
        if (Math.hypot(xy[0] - ring[0], xy[1] - ring[1]) < 1000) assert.ok(fits(ring, ...xy, 550, "outside"));
    }
    assert.throws(() => fieldLandscape(tile, raw, chart, dem, "unknown"), /Unknown farm landscape/);
  }
});
test("field rendering caches geometry, culls by frame and distinguishes planted and watered ground", () => {
  const script = readFileSync(new URL("./fields-draw.js", import.meta.url), "utf8");
  const calls = [];
  let depth = 0;
  class Shape {
    closePath() {}
    addPath() {}
  }
  const env = {
    Path2D: Shape,
    cityMetres: (_, r) =>
      Array.from({ length: r.length / 2 }, (_, i) => [r[i * 2] / 100, r[i * 2 + 1] / 100]),
    boundsOf: (points) => bounds(points.flat()),
    visible: () => true,
    path: () => new Shape(),
    ink: (_, colour) => calls.push(colour),
    paint: (_, colour) => calls.push(colour),
    ctx: {
      save() {
        depth++;
      },
      restore() {
        depth--;
      },
      clip() {},
    },
    scale: 0.1,
    night: false,
  };
  const draw = runInNewContext(script + "\ndrawFields", env);
  draw({ fabric: {} }, {});
  assert.equal(calls.length, 0);
  for (const { fields } of scenes) {
    const d = {
      fabric: {
        fields: { ...fields, strips: fields.strips.slice(0, 8), channels: fields.channels.slice(0, 1) },
      },
    };
    const geo = {};
    env.scale = 0.1;
    env.night = false;
    env.visible = () => true;
    draw(d, geo);
    const cached = geo.fields;
    const day = calls.splice(0);
    assert.ok(cached && day.length >= 8);
    env.night = true;
    draw(d, geo);
    assert.notDeepEqual(calls.splice(0), day);
    env.scale = 5;
    draw(d, geo);
    assert.ok(calls.splice(0).length > day.length);
    assert.equal(depth, 0);
    assert.equal(geo.fields, cached);
    env.visible = () => false;
    draw(d, geo);
    assert.equal(calls.length, 0);
  }
});

test("lowland channels have lateral branches and feed from pools in open ground", () => {
  const [{ fields }, hill] = scenes;
  assert.equal(hill.fields.ponds.length, 0);
  assert.ok(fields.ponds.length > fields.channels.length / 4);
  for (const pond of fields.ponds)
    assert.ok(fields.channels.some((c) => fits(pond, ...c.slice(-2), 50, "inside")));
  const feeders = fields.strips.filter(([, , arm]) => arm);
  assert.ok(feeders.length >= fields.channels.length * 2);
  // The 2.36 m channel and 1.07 m branch must touch even at full zoom.
  for (const [, ring] of feeders)
    assert.ok(fields.channels.some((line) => !fits(line, ring[0], ring[1], 171)));
});

test("groups carry tree belts and curved terrace walls", () => {
  for (const { fields, tile } of scenes) {
    const centre = fields.hill ? [384350, 8835570] : [296590, 8852850];
    const near = fields.trees.filter(([x, y]) => Math.hypot(x - centre[0], y - centre[1]) < 155);
    assert.ok(near.length > 65, tile.id + " has " + near.length + " local trees");
  }
  const bends = scenes[1].strips.filter((ring) => {
    const end = ring.length / 2 - 2;
    const chord = [ring[0], ring[1], ring[end], ring[end + 1]];
    for (let i = 2; i < end; i += 2) if (fits(chord, ring[i], ring[i + 1], 4)) return true;
    return false;
  });
  assert.ok(bends.length > scenes[1].strips.length * 0.35);
});

test("long benches break into adjoining beds with shared cross banks", () => {
  const script = readFileSync(new URL("./fields-draw.js", import.meta.url), "utf8");
  const split = runInNewContext(script + "\nfieldBeds");
  const points = Array.from({ length: 15 }, (_, i) => [i * 8, Math.sin(i * 0.5)]);
  const strip = [...points, ...points.map(([x, y]) => [x, y + 9]).reverse()];
  const beds = split(strip, true, 3);
  assert.ok(beds.length >= 3);
  assert.equal(beds[0][0], strip[0]);
  assert.equal(beds.at(-1)[beds.at(-1).length / 2 - 1], points.at(-1));
  for (let i = 1; i < beds.length; i++) {
    const prev = beds[i - 1];
    assert.deepEqual(prev[prev.length / 2 - 1], beds[i][0]);
    assert.deepEqual(prev[prev.length / 2], beds[i].at(-1));
  }
});
