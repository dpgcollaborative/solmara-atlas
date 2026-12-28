import test from "node:test";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import assert from "node:assert/strict";
import { readOverview } from "./atlas.mjs";
import { readAddressPlace } from "./local.mjs";
import { readItineraries } from "./itinerary.mjs";

const chart = readOverview();

test("each guide frames three distinct views with pins inside the map", () => {
  const guides = readItineraries(chart);
  assert.deepEqual(Object.keys(guides).sort(), ["eastmere", "marindi", "odrena", "orvan"]);
  for (const [slug, { id, stops }] of Object.entries(guides)) {
    assert.equal(chart.places.find((p) => p.id === id).name.toLowerCase(), slug);
    assert.equal(stops.length, 3);
    assert.ok(stops[0].span <= 350);
    assert.equal(new Set(stops.map((s) => s.title)).size, 3);
    for (const [i, { title, xy, text, span, pins }] of stops.entries()) {
      assert.ok(title.length < 30 && text.length > 0, title);
      assert.ok(span >= 100 && span <= 600, title);
      assert.ok(pins.length >= 1 && pins.length <= 3, title);
      for (const other of stops.slice(0, i)) {
        assert.ok(Math.hypot(xy[0] - other.xy[0], xy[1] - other.xy[1]) > 100, title);
      }
      for (const pin of pins) {
        assert.ok(pin.name && pin.xy.length === 2);
        assert.ok(
          pin.xy.every((v, j) => Math.abs(v - xy[j]) < span * 0.35),
          pin.name
        );
      }
    }
  }
});

test("only registered entrances open addresses, at the exact local door position", () => {
  const guides = readItineraries(chart);
  for (const { id, stops } of Object.values(guides)) {
    const doors = readAddressPlace(id).doors;
    const active = stops.flatMap((s) => s.pins).filter((p) => p.door);
    assert.ok(active.length > 0, id);
    for (const pin of active) {
      const door = doors.find((d) => d.id === pin.door);
      assert.ok(door, pin.name);
      assert.deepEqual(pin.xy, [door.x, door.y], pin.name);
    }
  }
  for (const slug of ["eastmere", "odrena", "orvan"]) {
    assert.ok(guides[slug].stops[0].pins.every((p) => !p.door));
  }
  const [market, orchard] = guides.marindi.stops;
  assert.ok(market.pins.some((p) => p.door === chart.sites.find((s) => s.id === "MK-001").door));
  assert.ok(orchard.pins.some((p) => p.door === "D-0516-10584"));
});

test("guide distances distinguish paths, road contacts and straight-line spacing", () => {
  const { eastmere, marindi, orvan, odrena } = readItineraries(chart);
  const gap = ([x, y], [a, b]) => Math.round(Math.hypot(a - x, b - y));
  const { doors, nodes } = readAddressPlace(eastmere.id);
  const contacts = eastmere.stops[2].pins.map(({ door }) => {
    let i = doors.find((d) => d.id === door).tail;
    while (nodes[i][2] != null) i = nodes[i][2];
    return nodes[i];
  });
  assert.equal(gap(...contacts), 25);
  assert.equal(gap(...orvan.stops[1].pins.map((p) => p.xy)), 38);
  const orchard = readAddressPlace(marindi.id).doors.find((d) => d.id === marindi.stops[1].pins[0].door);
  assert.equal(Math.round(orchard.distance), 18);
  const store = readAddressPlace(odrena.id).doors.find((d) => d.id === odrena.stops[1].pins[0].door);
  assert.equal(Math.round(store.distance), 59);
});

test("a missing directory entrance stops the build instead of guessing a nearby door", () => {
  const sites = chart.sites.filter((s) => s.id !== "MK-001");
  assert.throws(() => readItineraries({ ...chart, sites }), /MK-001 in ST-0516/);
});

test("Market Square offers both A4 doors by name on the map and in the panel", () => {
  const villages = readItineraries(chart);
  const { marindi } = villages;
  const state = { mode: "marindi", step: 0 };
  const labels = [];
  const { townPins, townPanel } = runInNewContext(
    readFileSync(new URL("./town-panel.js", import.meta.url), "utf8") + "\n({ townPins, townPanel })",
    {
      state,
      bundle: { villages },
      places: new Map(chart.places.map((p) => [p.id, p])),
      villageChapters: {},
      buildingVisit: null,
      scope: "portable",
      icon: () => "",
      townCover: () => "",
      cityBlockToggle: () => "",
      count: String,
      esc: String,
      topLine: String,
      row: (...args) => args.join(" "),
      cityLabel: (...args) => labels.push(args),
      small: true,
    }
  );
  const place = chart.places.find((p) => p.id === marindi.id);
  const html = townPanel(marindi, place);
  townPins(marindi);
  assert.deepEqual(
    labels.map((args) => args.slice(4, 6)),
    [
      ["door", "D-0516-10948"],
      ["door", "D-0516-10948X"],
    ]
  );
  assert.match(labels[1][1], /ATM/);
  for (const [, name, , , , door] of labels) {
    assert.ok(html.includes(name));
    assert.ok(html.includes('data-door="' + door + '"'));
  }
  assert.ok(labels[0][6][0] < 0 && labels[1][6][0] > 0);
  state.step = 1;
  townPins(marindi);
  assert.ok(labels[2][6][0] < 0, "Orchard Lane label stays west of the path");
  state.step = 2;
  const hospital = townPanel(marindi, place);
  assert.doesNotMatch(hospital, /stalls/i);
  assert.match(hospital, /Hospital Road/);
  assert.doesNotMatch(html + hospital, /illustrative|street design adjusts|fictional/i);
});

test("the full walk to the street fits the guide frame at each marked entrance", () => {
  for (const { id, stops } of Object.values(readItineraries(chart))) {
    const { doors, nodes } = readAddressPlace(id);
    for (const { pins, xy, span } of stops)
      for (const { door } of pins) {
        if (!door) continue;
        let i = doors.find((d) => d.id === door).tail;
        while (i != null) {
          const [x, y, next] = nodes[i];
          assert.ok(Math.abs(x - xy[0]) < 0.46 * span && Math.abs(y - xy[1]) < 0.31 * span, door);
          i = next;
        }
      }
  }
});
