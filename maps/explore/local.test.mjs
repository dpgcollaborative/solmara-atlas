import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test, { before } from "node:test";
import { gzipSync } from "node:zlib";
import { readLocal } from "./local.mjs";

function metres({ origin }, points) {
  return points.map((v, i) => (Math.round(origin[i % 2] * 100) + v) / 100);
}

const examples = new Map();
const places = new Set();
let bytes = 0,
  buildings = 0,
  doors = 0,
  streets = 0;

// Inspect all chunks in a single pass, retaining only the story locations.
before(() => {
  for (const place of readLocal()) {
    const { id, lines, nodes } = place;
    places.add(id);
    if (["ST-0516", "ST-0739", "ST-0271"].includes(id)) examples.set(id, place);
    buildings += place.buildings.length;
    doors += place.doors.length;
    streets += lines.length;
    const [west, south, east, north] = place.bounds;
    for (const [label, b, path, , door, tail] of place.doors) {
      assert.ok(label && place.buildings[b] && door.startsWith("D-"));
      assert.ok(path.length >= 4 && path.length % 2 === 0);
      const [x, y] = metres(place, path.slice(0, 2));
      assert.ok(west <= x && x <= east && south <= y && y <= north, door);
      assert.ok(tail === null || nodes[tail]);
    }
    // Shared suffixes always point backwards. Index zero is a valid successor.
    assert.ok(nodes.every(([, , next], i) => next === null || (next >= 0 && next < i)));
    assert.ok(
      lines.every(
        ([, label, line]) => typeof label === "string" && line.length >= 4 && line.length % 2 === 0
      ),
      id
    );
    const payload = JSON.stringify(place);
    assert.doesNotMatch(payload, /HH-|"(?:residents|units|notes|households)"/);
    bytes += gzipSync(payload).length;
  }
});

test("the portable map covers every A4 settlement, street, entrance and H3 building", (t) => {
  assert.deepEqual([places.size, streets, buildings, doors], [415, 62729, 276936, 252263]);
  t.diagnostic(`Gzipped place payloads total ${bytes} bytes`);
  assert.ok(bytes <= 30_000_000);
});

test("Orchard Lane retains east/north axes and follows both shared nodes to the street", () => {
  const place = examples.get("ST-0516");
  assert.equal(place.name, "Marindi");
  const [, b, path, , id, tail] = place.doors.find(([label]) => label === "4 Orchard Lane");
  assert.equal(id, "D-0516-10584");
  const [ring, ...attributes] = place.buildings[b];
  assert.deepEqual(attributes, ["housing", 1, "metal", "#95392e", "gable"]);
  assert.deepEqual(metres(place, ring.slice(0, 4)), [301474.34, 8857416.59, 301450.19, 8857415.04]);
  const approach = [...path];
  for (let at = tail; at !== null; at = place.nodes[at][2]) approach.push(...place.nodes[at].slice(0, 2));
  assert.deepEqual(
    metres(place, approach),
    [301473.99, 8857407.49, 301476.95, 8857406.46, 301481.3, 8857405.45, 301491.83, 8857404.81]
  );
  assert.ok(
    place.lines.some(
      ([kind, name, line]) =>
        kind === "path" &&
        name === "Orchard Lane" &&
        line.length === 6 &&
        line.every((value, i) => value === approach[i + 2])
    )
  );
});

test("all ten G2 kerb contacts use the effective walks around Market Square", () => {
  const place = examples.get("ST-0516");
  const joins = new URL("../../data/reference/walks/market_joins.csv", import.meta.url);
  const rows = readFileSync(joins, "utf8").trim().split("\n").slice(1);
  assert.equal(rows.length, 10);
  for (const row of rows) {
    const [, door, , site, , , , , , , , x, y] = row.split(",");
    const [, , path, linked, , tail] = place.doors.find((d) => d[4] === door);
    assert.equal(linked, site || null);
    assert.equal(tail, null);
    assert.deepEqual(
      metres(place, path.slice(-2)),
      [x, y].map((v) => Math.round(v * 100) / 100)
    );
  }
});

test("Pyr and Carrowen include the A4 doors at both ends of the bank journey", () => {
  const pyr = examples.get("ST-0739");
  const quay = examples.get("ST-0271");
  const home = pyr.doors.find((d) => d[4] === "D-0739-16230");
  const bank = quay.doors.find((d) => d[3] === "BK-006");
  assert.deepEqual(metres(pyr, home[2].slice(0, 2)), [402115.05, 8801942.56]);
  assert.deepEqual(metres(quay, bank[2].slice(0, 2)), [397317.77, 8842109.33]);
  assert.equal(bank[0], "Solmara National Bank Carrowen Harbour");
});
