import assert from "node:assert/strict";
import test from "node:test";
import { features } from "./atlas.mjs";
import { hospitalReach } from "./reach.mjs";

const { roads, stops, doors } = hospitalReach(features);

test("a negative mixed journey cost is rejected before relaxing a bidirectional edge", () => {
  const invalid = (_, layer) =>
    layer === "net_edges" ? [{ properties: { id: "invalid", dry_mixed_min: -1 } }] : [];
  assert.throws(() => hospitalReach(invalid), /Invalid mixed minutes/);
});

test("the 14 P2 hospitals use 13 G2 journey endpoints, including the shared Navaro stop", () => {
  assert.equal(stops.length, 13);
  assert.equal(stops.filter((s) => s.proxy).length, 8);
  assert.equal(new Set(stops.flatMap((s) => s.sites)).size, 14);
  assert.deepEqual(
    stops.find((s) => s.sites.includes("HF-213")),
    {
      xy: [407796.04, 8881307.55],
      proxy: true,
      sites: ["HF-213", "HF-214"],
    }
  );
  assert.deepEqual(
    stops.find((s) => s.sites.includes("HF-002")),
    {
      xy: [302483.11, 8858077.05],
      proxy: false,
      sites: ["HF-002"],
    }
  );
});

test("the time bands follow unsimplified G2 land edges, excluding both ferry sailings", () => {
  const land = features("reference/solmara.gpkg", "net_edges", "-t_srs", "EPSG:32744").filter(
    (e) => !e.properties.ferry_id
  );
  assert.equal(roads.length, 1278);
  assert.deepEqual(
    roads.map((r) => r.xy),
    land.map((e) => e.geometry.coordinates)
  );
  for (const [i, { times }] of roads.entries()) {
    const { dry_mixed_min: dry, rainy_mixed_min: rain } = land[i].properties;
    assert.deepEqual(
      times.map((t) => t[2]),
      [dry, rain, rain]
    );
    for (const [a, b, cost] of times) {
      assert.ok(Number.isFinite(a) && Number.isFinite(b));
      assert.ok(Math.abs(a - b) <= cost + 1e-8);
    }
  }
});

test("occupied entrances keep the walk, ferries and unrounded times when ranking hospital stops", () => {
  assert.equal(doors.size, 251817);
  const [dry, rain, delay] = doors.get("D-0516-10584");
  assert.ok(Math.abs(dry - 2.86910333260282) < 1e-8);
  assert.ok(Math.abs(rain - 4.37201576620035) < 1e-8);
  assert.equal(delay, rain);
  assert.ok(Math.abs(doors.get("D-0739-16230")[1] - 386.196424849) < 1e-8);
  assert.ok(doors.get("D-0649-225878")[1] > 60);
  const [, original, reranked] = doors.get("D-0649-244695");
  assert.ok(original < reranked && reranked < original + 15);
});

test("a changed rainy proxy count for one settlement fails the build even at the 15 minute threshold", () => {
  function altered(source, ...args) {
    const records = features(source, ...args);
    if (source.endsWith("access/places.csv")) {
      const { properties: p } = records.find(
        ({ properties: r }) => r.season === "rainy" && r.case === "plus15"
      );
      p.within15 = +p.within15 + 1;
    }
    return records;
  }
  assert.throws(() => hospitalReach(altered), /P2 hospital access mismatch/);
});
