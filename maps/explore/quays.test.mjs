import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { test } from "node:test";
import { readOverview } from "./atlas.mjs";
import { readAddressPlace } from "./local.mjs";
import { fits } from "./capital-greens.mjs";
import { clearings } from "./village-greens.mjs";
import { quayDetails } from "./quays.mjs";

const chart = readOverview();
const land = chart.islands.find((i) => i.name === "Solmara").xy.flat();
const east = readAddressPlace("ST-0012");
const market = readAddressPlace("ST-0516");

test("Marindi leaves the registered hall, roads, shared paths and both approaches clear", () => {
  const q = quayDetails({ id: market.id }, market, chart, "Market streets");
  assert.deepEqual(q.centre, [301916.6, 8857228.2]);
  assert.deepEqual(
    q.walks,
    ["MK-001", "AT-002"].map((id) => market.doors.find((d) => d.site === id).path)
  );
  assert.equal(market.buildings[q.hall][3], "market");
  assert.ok(q.stalls.length >= 40 && q.stalls.length < 50, "open trading bays between groups");
  assert.ok(q.activity.filter(([, , , kind]) => kind === "person").length >= 35);
  assert.ok(q.activity.some(([, , , kind]) => kind === "cart"));
  assert.ok(q.shade.length >= 6);
  const { clear } = clearings(market, chart, q.centre, 90);
  for (const [i, [x, y]] of q.stalls.entries()) {
    const [e, n] = [q.centre[0] + x, q.centre[1] - y];
    assert.ok(clear(e, n, 2.8), "stall clearance " + [x, y]);
    assert.ok(fits(q.apron.flat(), e, n, 2.8, "inside"));
    for (const [a, b] of q.stalls.slice(0, i)) assert.ok(Math.hypot(a - x, b - y) >= 5.6);
  }
  const obstacles = q.stalls.map(([x, y]) => [x, y, 2.8]);
  for (const [e, n, r] of q.shade) {
    assert.ok(clear(e, n, r));
    obstacles.push([e - q.centre[0], q.centre[1] - n, r]);
  }
  for (const [x, y, r] of q.activity) {
    assert.ok(clear(q.centre[0] + x, q.centre[1] - y, r));
    for (const [a, b, d] of obstacles) assert.ok(Math.hypot(a - x, b - y) >= d + r);
    obstacles.push([x, y, r]);
  }
  assert.deepEqual(market, readAddressPlace(market.id));
});

test("Eastmere keeps ships on water, equipment on dry land and streets clear", () => {
  const q = quayDetails({ id: east.id }, east, chart, "Port approaches");
  const { clear } = clearings(east, chart, q.centre, 180);
  function at(u, v) {
    const [x, y] = q.axis;
    return [q.centre[0] + u * x - v * y, q.centre[1] + u * y + v * x];
  }
  for (let x = -54; x <= 78; x += 2) {
    assert.ok(fits(land, ...at(x, -0.5), 0.3, "inside"));
    assert.ok(fits(land, ...at(x, 0.5), 0.3, "outside"));
  }
  assert.equal(q.cranes.length, 2);
  for (const x of q.cranes) {
    assert.ok(clear(...at(x, -6.5), 4.4), "crane " + x);
    assert.ok(fits(q.apron.flat(), ...at(x, -6.5), 4.4, "inside"));
  }
  assert.ok(q.cargo.length >= 12);
  for (const [x, y] of q.cargo) {
    assert.ok(clear(...at(x, y), 3.4), "box " + [x, y]);
    assert.ok(fits(q.apron.flat(), ...at(x, y), 3.4, "inside"));
  }
  for (const kind of ["truck", "forklift", "person"]) assert.ok(q.activity.some((a) => a[3] === kind));
  for (const [x, y, r] of q.activity) {
    assert.ok(clear(...at(x, y), r));
    assert.ok(fits(q.apron.flat(), ...at(x, y), r, "inside"));
    for (const [a, b] of q.cargo) assert.ok(Math.hypot(a - x, b - y) >= 3.4 + r);
    for (const a of q.cranes) assert.ok(Math.hypot(a - x, -6.5 - y) >= 4.4 + r);
  }
  assert.ok(q.boats.length >= 3);
  const addressLand = east.areas.find(([k]) => k === "land")[2];
  for (const [x, y, length, beam] of q.boats) {
    for (let i = -length / 2; i <= length / 2; i++) {
      for (const ring of [land, addressLand])
        assert.ok(fits(ring, ...at(x + i, y), beam / 2 + 0.5, "outside"));
    }
  }
  assert.deepEqual(east, readAddressPlace(east.id));
});

test("a new coast, missing door or changed city style requires review", () => {
  const run = (d, c, style) => quayDetails({ id: d.id }, d, c, style);
  assert.throws(() => run(east, { ...chart, islands: [] }, "Port approaches"), /shore/);
  assert.throws(() => run({ ...market, doors: [] }, chart, "Market streets"), /hall/);
  const shifted = structuredClone(market);
  const hall = shifted.doors.find((d) => d.site === "MK-001").b;
  shifted.buildings[hall][1][0] -= 1;
  assert.throws(() => run(shifted, chart, "Market streets"), /roof/);
  assert.throws(() => run(east, chart, "Market streets"), /style/);
});

test("drawing in both projections and palettes balances transforms and reuses geometry", () => {
  const script = readFileSync(new URL("./quays-draw.js", import.meta.url), "utf8");
  let saves = 0,
    calls = 0,
    paths = 0;
  function finite(...a) {
    for (const n of a) if (typeof n === "number") assert.ok(Number.isFinite(n));
    calls++;
  }
  class Path2D {
    constructor() {
      paths++;
    }
    moveTo = finite;
    lineTo = finite;
    closePath = finite;
  }
  const ctx = new Proxy(
    {
      save() {
        saves++;
      },
      restore() {
        assert.ok(--saves >= 0);
      },
    },
    { get: (o, k) => o[k] ?? finite }
  );
  const scene = {
    ctx,
    ratio: 2,
    villageCanopy: finite,
    originX: 280000,
    originY: 8910000,
    visible: () => true,
    path: () => new Path2D(),
    paint: finite,
    ink: finite,
    Path2D,
  };
  runInNewContext(script, scene);
  for (const [source, style] of [
    [market, "Market streets"],
    [east, "Port approaches"],
  ]) {
    const quay = quayDetails({ id: source.id }, source, chart, style);
    const d = { fabric: { quay } },
      geo = {};
    for (const night of [true, false])
      for (const scale of [0.24, 1, 5]) {
        Object.assign(scene, { night, scale });
        calls = 0;
        scene.drawQuay(d, geo);
        scene.quayEdge(d);
        assert.ok(calls > 0);
        const n = paths;
        scene.drawQuay(d, geo);
        assert.equal(paths, n);
        if (source === market) {
          const before = calls;
          scene.quayRoof(d, { i: quay.hall, sx: 100, sy: 100 }, {}, [-scale, -3 * scale]);
          assert.ok(calls > before);
        }
        assert.equal(saves, 0);
      }
  }
});
