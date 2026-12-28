import test from "node:test";
import assert from "node:assert/strict";
import { gunzipSync } from "node:zlib";
import { readTownPrint } from "./town-print.mjs";
import { collect, assemble } from "./build.mjs";

test("the built atlas joins inhabited areas, destination stops and entrance time bands without age records on homes", async () => {
  const unpack = (data) => JSON.parse(gunzipSync(Buffer.from(data, "base64")));
  const data = JSON.parse(await collect());
  const atlas = unpack(data.overview);
  assert.ok(Array.isArray(atlas.roads[0].xy));
  assert.equal(atlas.cover.grid.length, 330 * 300);
  assert.equal(atlas.peaks.length, 3);
  assert.equal(atlas.places.length, 415);
  assert.equal(
    atlas.places.reduce((n, p) => n + readTownPrint(p.print).roofs.length / 4, 0),
    data.buildings
  );
  assert.deepEqual(Object.keys(data.villages).sort(), [
    "eastmere",
    "fenyr",
    "marindi",
    "odrena",
    "orvan",
    "pyr",
  ]);
  for (const [name, place] of Object.entries(data.villages)) {
    const local = unpack(data.chunks[place.id]);
    assert.equal(local.fabric.village, name);
    assert.equal(local.fabric.profiles.length, local.buildings.length);
    assert.equal(local.fabric.plan, undefined);
    assert.ok(local.fabric.trees.length > 500);
    if (place.stops) {
      assert.equal(place.stops.length, 3);
      assert.ok(
        ["odrena", "orvan"].includes(name)
          ? local.fabric.fields.strips.length
          : local.fabric.quay.apron.length
      );
      continue;
    }
    assert.ok(place.path.elevations.length >= 51);
    assert.ok(local.doors.some((d) => d[4] === place.school.door));
  }
  assert.equal(data.villages.pyr.island.births, 224);
  assert.equal(data.villages.fenyr.nursing.door, null);
  const guide = data.capital;
  assert.equal(guide?.id, "ST-0649");
  assert.equal(guide.areas.length, 5);
  assert.deepEqual(
    Object.values(guide.registration || {}).map(({ id, places, people, under5, registered }) => [
      id,
      places,
      people,
      under5,
      registered,
    ]),
    [
      ["ST-0649", 1, 247200, 18766, 18242],
      ["XS-040204", 6, 262200, 19884, 19329],
      ["XS-0402", 24, 307800, 23732, 22939],
    ]
  );
  assert.equal(data.versions.m2, "dfb0c21503c4706165e51fc5d9d6fd954fe9ffe7e586c1055bc0e5b74756cf43");
  const city = unpack(data.chunks[guide.id]);
  assert.equal(city.fabric.profiles.length, city.buildings.length);
  assert.equal(city.fabric.lots?.length, city.buildings.length);
  assert.ok(city.fabric.trees?.length > 12000, "Missing tree canopy on city blocks");
  assert.ok(
    city.fabric.trees.every(
      ([x, y, r]) =>
        x > city.bounds[0] &&
        x < city.bounds[2] &&
        y > city.bounds[1] &&
        y < city.bounds[3] &&
        r > 0 &&
        r <= 4
    )
  );
  assert.ok(city.fabric.plan, "Missing reversible Navaro plan");
  assert.deepEqual(guide.study, city.fabric.plan.stats);
  assert.equal(guide.study.gates, city.doors.length);
  assert.equal(guide.study.fixed, 907);
  assert.ok(guide.study.after.aligned > guide.study.before.aligned + 20);
  assert.equal(guide.moves, undefined);
  assert.equal(city.fabric.plan.paths.length, city.doors.length);
  for (const i of city.fabric.plan.moves) assert.ok(!city.doors[i[0]][3], "A registered counter moved");
  const myrtle = city.doors[guide.anchors.myrtle.index][1];
  assert.deepEqual(
    city.fabric.lots[myrtle],
    [9001, 18783, 6529, 19008, 6348, 19226, 6416, 19961, 6633, 20142, 9104, 19916, 9285, 19699, 9218, 18964]
  );
  assert.ok(
    city.fabric.lots.every((l) => l.length >= 6 && l.length % 2 === 0 && l.every(Number.isSafeInteger))
  );
  for (const a of Object.values(guide.anchors)) {
    const door = city.doors[a.index];
    assert.equal(door[4], a.id);
    assert.equal(door[0], a.label);
    assert.equal(city.buildings[door[1]][2], a.floors);
    if (a.site) assert.deepEqual(atlas.sites.find((s) => s.id === a.site).xy, a.xy);
  }
  assert.equal(unpack(data.chunks["ST-0516"]).fabric.plan, undefined);
  const styles = new Set();
  assert.equal(atlas.regions.length, 78);
  assert.equal(atlas.roads.length, 1201);
  assert.ok(!atlas.roads.some((r) => r.name === "HH-0000001"));
  assert.equal(atlas.reach?.roads.length, 1278);
  assert.equal(atlas.reach.stops.length, 13);
  assert.equal(atlas.reach.stops.flatMap((s) => s.sites).length, 14);
  assert.equal(atlas.reach.stops.filter((s) => s.proxy).length, 8);
  assert.equal(atlas.reach.doors, undefined);
  let occupied = 0;
  const owners = new Map();
  for (const p of atlas.places) {
    assert.ok(p.blocks.length > 0);
    for (const [x, y, size] of p.blocks) {
      assert.ok([150, 75, 37.5, 18.75].includes(size));
      // Check independence even between a large block and smaller neighbours.
      for (let a = x; a < x + size; a += 18.75)
        for (let b = y; b < y + size; b += 18.75) {
          const key = a + "," + b;
          if (owners.has(key)) assert.fail(p.id + " overlaps " + owners.get(key) + " at " + key);
          owners.set(key, p.id);
        }
    }
    const local = unpack(data.chunks[p.id]);
    assert.equal(local.fabric.profiles.length, local.buildings.length, p.id);
    assert.equal(local.fabric.lots.length, local.buildings.length, p.id);
    if (local.fabric.style) {
      styles.add(local.fabric.style);
      assert.equal(p.street.style, local.fabric.style);
    }
    assert.ok(
      local.doors.some((d) => Math.hypot(d[2][0], d[2][1]) <= 6500),
      p.id + " centre misses its streets"
    );
    assert.equal(local.bands.length, local.doors.length);
    assert.equal(local.older, undefined);
    for (const bands of local.bands) {
      if (bands === null) continue;
      assert.ok(bands.length === 3 && bands.every((i) => Number.isInteger(i) && i >= 0 && i <= 5));
      occupied++;
    }
  }
  assert.equal(styles.size, 11);
  assert.equal(occupied, 251817);
});

test("the portable map includes the city study and accessible comparison", () => {
  const text = assemble("{}");
  for (const name of [
    "streetDivider",
    "openStreets",
    "compareBlocks",
    "urbanFacade",
    "urbanGardens",
    "urbanCourts",
    "proposedCity",
  ])
    assert.ok(text.includes(name), name);
  assert.match(text, /<input[^>]*id="streetDivider"[^>]*aria-label=/);
});

test("the village routes, illustrations and keyboard controls ship inside Maps", () => {
  const text = assemble("{}");
  assert.ok(!text.includes("function elevationProfile("), "Keep terrain sampling in the offline build");
  for (const word of [
    "villagePanel",
    "villageProfile",
    "villageCover",
    "villageChapters",
    "villageFrame",
    "villageCanopy",
    "villagePins",
    "villageScrub",
    "villagePlay",
    "villageChoice",
  ])
    assert.ok(text.includes(word), word);
});
