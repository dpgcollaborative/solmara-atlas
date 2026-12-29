import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { storyState, linkFor } from "./core.mjs";
import { mappedApproach, doorSummary, approachComparison } from "./settlement.mjs";
import { cityPlanEnabled, streetTile, proposedCity } from "./urban.mjs";
import { planFor, fitBlock, addStreetDesign } from "./street-source.mjs";

function tile(key) {
  const js = readFileSync(new URL("../tiles/" + key + ".js", import.meta.url), "utf8");
  const [, bytes] = JSON.parse("[" + js.slice(12, -3) + "]");
  return JSON.parse(gunzipSync(Buffer.from(bytes, "base64")));
}

test("Navaro's first search hit, free zoom and street guide open the same city", () => {
  const city = tile("ST-0649");
  for (const hash of ["", "#explore/1?pick=ST-0649", "#explore/1?pick=ST-0649.2217", "#navaro/1"]) {
    assert.equal(streetTile(city, storyState(hash)), proposedCity(city));
  }
  for (const hash of ["#navaro/4", "#navaro/6"]) {
    assert.equal(cityPlanEnabled(storyState(hash), true), true);
    assert.equal(cityPlanEnabled(storyState(hash), false), false);
  }
  for (const hash of [
    "#navaro/1?layout=register",
    "#explore/1?layer=access",
    "#explore/1?layer=older",
    "#nela/2",
    "#halvi/3",
  ]) {
    assert.equal(streetTile(city, storyState(hash)), city);
  }
  const adjoining = storyState("#explore/1?layout=register&pick=LC-040204-04.329");
  assert.ok(streetTile(city, adjoining) === city, "Navaro at the edge of a register view");
  const i = 2217,
    p = proposedCity(city);
  assert.notDeepEqual(p.doors[i][2], city.doors[i][2]);
  assert.deepEqual(mappedApproach(p, i), p.doors[i][2].concat(p.fabric.design.paths[i].map((x) => x / 100)));
});

test("a stationary entrance can have a different approach", () => {
  const d = tile("ST-0649");
  const proposed = proposedCity(d);
  const i = 19721;
  assert.deepEqual(proposed.doors[i][2], d.doors[i][2]);
  assert.deepEqual(approachComparison(d, proposed, proposed, i), {
    moved: false,
    designed: true,
    comparison: 2591,
  });
  assert.deepEqual(approachComparison(d, proposed, d, i), {
    moved: false,
    designed: false,
    comparison: 4,
  });
});

test("a registered approach is a shareable comparison at the same address", () => {
  for (const [id, i, h, original, plan] of [
    ["ST-0649", 2217, "#explore/1?layout=register&pick=ST-0649.2217", 280, 5],
    ["ST-0012", 9869, "#eastmere/2?layout=register&pick=D-0012-179826", 2229, 5],
    ["LC-010101-01", 0, "#explore/1?layout=register&pick=LC-010101-01.0", 115, 7],
  ]) {
    const s = storyState(h),
      d = tile(id);
    assert.equal(linkFor(s), h);
    assert.equal(streetTile(d, s), d);
    const proposed = streetTile(d, { ...s, layout: "proposed" });
    assert.equal(doorSummary(d, i).metres, original);
    assert.equal(doorSummary(proposed, i).metres, plan);
    assert.equal(proposed.doors[i][4], d.doors[i][4]);
  }
  for (const hash of [
    "#explore/1?layout=register",
    "#eastmere/1?layout=register",
    "#explore/1?layer=older&layout=register&pick=ST-0012.9",
  ])
    assert.equal(storyState(hash).layout, "proposed");
});

test("rebuilds reject a changed footprint or mismatched guide", () => {
  const d = tile("ST-0012");
  delete d.fabric.fronts;
  delete d.fabric.edge;
  const plan = planFor(d);
  assert.ok(plan.moves.length > 0);
  d.buildings[0][0][0]++;
  assert.throws(() => planFor(d), /ST-0012/);
});

test("streets and gates extend together at the edge, including the capital", () => {
  for (const name of ["ST-0649", "ST-0012", "ST-0516"]) {
    const d = tile(name),
      next = streetTile(d, storyState(""));
    assert.ok(d.fabric.edge?.links.length, name);
    assert.equal(next.fabric.trees.at(-1)[3], "orchard");
    const [x0, y0, radius] = d.fabric.edge.trees.at(-1);
    assert.deepEqual(next.fabric.trees.at(-1).slice(0, 3), [
      d.origin[0] + x0 / 100,
      d.origin[1] + y0 / 100,
      radius / 100,
    ]);
    for (const [i, x, y, , , a, b] of d.fabric.edge.moves) {
      assert.deepEqual(next.doors[i][2].slice(-2), [x, y]);
      assert.deepEqual(mappedApproach(next, i).slice(-2), [a, b]);
    }
    for (const [kind, line] of d.fabric.edge.links)
      assert.ok(next.lines.some((r) => r[0] === kind && r[2] === line));
  }
});

test("each local layout preserves identity, joins moved gates to streets, and leaves analytical views untouched", () => {
  const old = storyState("#explore/1?layer=access"),
    browse = storyState("");
  const names = ["ST-0012", "ST-0516", "ST-0739", "ST-0901", "ST-0692", "ST-0904", "LC-010101-01"];
  for (const name of names) {
    const d = tile(name);
    const before = JSON.stringify(d);
    const local = streetTile(d, browse);
    const plan = d.fabric.fronts;
    assert.ok(plan.moves.length > 0, name);
    assert.equal(streetTile(d, old), d);
    assert.equal(local.lines.length, d.lines.length + plan.links.length + (d.fabric.edge?.links.length || 0));
    assert.equal(local.doors.length, d.doors.length);
    const replacements = new Map(d.fabric.edge?.moves.map((row) => [row[0], row]));
    for (const row of plan.moves) {
      const [index, x, y, , , u, v] = replacements.get(row[0]) || row;
      const door = local.doors[index],
        b = door[1];
      assert.equal(door[4], d.doors[index][4]);
      assert.equal(door[3], null);
      assert.deepEqual(door[2].slice(-2), [x, y]);
      assert.deepEqual(mappedApproach(local, index).slice(-2), [u, v]);
      assert.deepEqual(local.buildings[b].slice(1), d.buildings[b].slice(1));
      assert.notDeepEqual(local.buildings[b][0], d.buildings[b][0]);
    }
    assert.equal(streetTile(d, browse), local);
    assert.equal(JSON.stringify(d), before);
  }
});

test("The end of Civic Street meets Old Crane Place in Places only", () => {
  const raw = tile("ST-0649");
  const [x, y] = raw.origin;
  const a = [407737.59, 8881920.55],
    b = [407737.88, 8881919.61];
  function connected(d) {
    return d.lines.some(([kind, , path]) => {
      if (kind !== "lane" || path.length !== 4) return false;
      const ends = [
        [path[0] / 100 + x, path[1] / 100 + y],
        [path[2] / 100 + x, path[3] / 100 + y],
      ];
      const touches = ([u, v]) => ends.some(([e, n]) => Math.hypot(e - u, n - v) < 0.015);
      return touches(a) && touches(b);
    });
  }
  assert.equal(connected(proposedCity(raw)), true);
  assert.equal(connected(raw), false);
});

test("local alignments reject changes to the parent plan and rebuild the installed geometry", () => {
  const dir = new URL("./", import.meta.url);
  const blocks = JSON.parse(readFileSync(new URL("street-blocks.json", dir), "utf8"));
  const { places } = JSON.parse(gunzipSync(readFileSync(new URL("settlement-edges.json.gz", dir))));
  for (const [id, block] of Object.entries(blocks)) {
    const raw = tile(id),
      city = {};
    const saved = raw.fabric.edge;
    const source = places[id];
    assert.throws(() => fitBlock(id, { ...source, links: [] }, block), new RegExp(id));
    const assembled = fitBlock(id, source, block);
    assert.equal(assembled.links.length, source.links.length + block.links.length);
    delete raw.fabric.fronts;
    delete raw.fabric.edge;
    addStreetDesign(raw, city);
    assert.deepEqual(raw.fabric.edge, saved);
    assert.deepEqual(city.edge, assembled.bounds);
  }
});
