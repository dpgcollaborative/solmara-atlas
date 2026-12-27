import test from "node:test";
import assert from "node:assert/strict";
import { readOverview } from "./atlas.mjs";
import { readRegions, partitionBlocks } from "./regions.mjs";

const totals = ({ residents, older, dry, rain, delay }) => [residents, older, dry, rain, delay];

test("a region label stays on its largest polygon, clear of the hole and detached island", () => {
  const box = (x, y, w) => [
    [x, y],
    [x + w, y],
    [x + w, y + w],
    [x, y + w],
    [x, y],
  ];
  const island = box(0, 0, 3),
    mainland = box(10, 10, 100),
    hole = box(40, 40, 40);
  const area = { level: "district", code: "D", name: "Hill", parent: "P", residents: "200", age65_plus: "7" };
  const features = (file, layer) => {
    if (file === "reconciled/population/areas.csv") return [{ properties: area }];
    if (layer === "adm3") return [];
    assert.equal(layer, "adm2");
    return [
      {
        properties: { admin_code: "D", parent_code: "P", adm2_name: "Hill", residents: 200 },
        geometry: { type: "MultiPolygon", coordinates: [[island], [mainland, hole]] },
      },
    ];
  };
  const places = [
    { districtId: "D", residents: 100, older: 2, dry: 80, rain: 20, delay: 0 },
    { districtId: "D", residents: 100, older: 5, dry: 50, rain: 10, delay: 5 },
  ];
  const [district] = readRegions(features, places);
  assert.deepEqual(district.bounds, [0, 0, 110, 110]);
  assert.deepEqual(district.rings, [island, mainland, hole]);
  assert.deepEqual(totals(district), [200, 7, 130, 30, 5]);
  const [x, y] = district.xy;
  assert.ok(x > 24 && x < 96 && y > 24 && y < 96);
  assert.ok(Math.hypot(Math.max(0, Math.abs(x - 60) - 20), Math.max(0, Math.abs(y - 60) - 20)) > 14);
  area.age65_plus = "8";
  assert.throws(() => readRegions(features, places), /D/);
});

test("districts and communes each reproduce P2 independently and keep every G2 island", () => {
  const { regions, places, islands, lakes } = readOverview();
  const byId = new Map(regions.map((r) => [r.id, r]));
  assert.equal(byId.size, 78);
  for (const [level, count, rings] of [
    ["district", 12, 14],
    ["commune", 66, 66],
  ]) {
    const rows = regions.filter((r) => r.level === level);
    assert.equal(rows.length, count);
    assert.equal(rows.flatMap((r) => r.rings).length, rings);
    assert.deepEqual(
      totals(rows[0]).map((_, i) => rows.reduce((sum, r) => sum + totals(r)[i], 0)),
      [1318200, 91283, 1058380, 845416, 773729]
    );
  }
  assert.deepEqual(totals(byId.get("XS-0202")), [194400, 13275, 150116, 136528, 135881]);
  assert.deepEqual(totals(byId.get("XS-020205")), [69944, 4786, 68093, 67515, 67515]);
  assert.deepEqual(totals(byId.get("XS-0101")), [21900, 1413, 0, 0, 0]);

  function contains(ring, [x, y]) {
    let winding = 0;
    for (let i = 1; i < ring.length; i++) {
      const [a, b] = ring[i - 1],
        [c, d] = ring[i];
      const cross = (c - a) * (y - b) - (x - a) * (d - b);
      if (b <= y && d > y && cross > 0) winding++;
      if (b > y && d <= y && cross < 0) winding--;
    }
    return winding !== 0;
  }
  for (const r of regions) {
    for (const ring of r.rings) assert.deepEqual(ring[0], ring.at(-1));
    assert.ok(
      r.rings.some((ring) => contains(ring, r.xy)),
      r.id
    );
    assert.ok(islands.some((f) => contains(f.xy, r.xy)) && !lakes.some((f) => contains(f.xy, r.xy)), r.id);
  }
  for (const p of places) {
    const commune = byId.get(p.communeId);
    assert.equal(commune.parent, p.districtId);
    for (const r of [commune, byId.get(p.districtId)])
      assert.ok(
        r.rings.some((ring) => contains(ring, p.xy)),
        p.id
      );
  }
});

test("a block shared by two places splits until every shaded cell has exactly one settlement", () => {
  const result = partitionBlocks(
    new Map([
      [
        "A",
        [
          [302, 302],
          [401, 301],
          [600, 300],
        ],
      ],
      [
        "B",
        [
          [370, 356],
          [450, 450],
        ],
      ],
    ])
  );
  assert.deepEqual(result.get("A"), [
    [300, 300, 37.5],
    [375, 300, 75],
    [600, 300, 150],
  ]);
  assert.deepEqual(result.get("B"), [
    [337.5, 337.5, 37.5],
    [450, 450, 150],
  ]);
  assert.throws(
    () =>
      partitionBlocks(
        new Map([
          ["A", [[30, 30]]],
          ["B", [[30, 30]]],
        ])
      ),
    /indistinguishable/i
  );
});
