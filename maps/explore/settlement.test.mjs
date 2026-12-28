import test from "node:test";
import assert from "node:assert/strict";
import { villageMode, storyState, linkFor } from "./core.mjs";
import { demoLinks } from "./entry.mjs";
import { readOverview } from "./atlas.mjs";
import { readAddressPlace } from "./local.mjs";
import { readItineraries } from "./itinerary.mjs";

test("the four guides have durable views and never import another town’s door", () => {
  const routes = readItineraries(readOverview());
  assert.equal(Object.keys(routes).length, 4);
  for (const [name, route] of Object.entries(routes)) {
    assert.equal(villageMode(name), true);
    for (const scope of ["portable", "site", "full"])
      assert.ok(demoLinks(scope).some((l) => l.href === "#" + name + "/1"));
    const door = route.stops.flatMap((s) => s.pins).find((p) => p.door).door;
    const url = "#" + name + "/3?base=aerial&buildings=flat&pick=" + door;
    const x = storyState(url + "&layer=older&weather=rain&view=landing&phase=recovery");
    assert.equal(linkFor(x), url);
    assert.deepEqual(storyState(linkFor(x)), x);
    assert.equal(linkFor(storyState("#" + name + "/10?pick=D-0901-16561")), "#" + name + "/3");
  }
  assert.equal(linkFor(storyState("#marindi/1?pick=D-0516-10948X")), "#marindi/1?pick=D-0516-10948X");
  assert.equal(
    linkFor(storyState("#explore/1?buildings=flat&pick=ST-0904")),
    "#explore/1?buildings=flat&pick=ST-0904"
  );
});
test("shared buildings have two distinguishable doors including the ATM side", async () => {
  const { entrancesByBuilding } = await import("./settlement.mjs");
  const raw = readAddressPlace("ST-0516");
  const doors = raw.doors.map((d) => [d.label, d.b, d.path, d.site, d.id, d.tail]);
  const market = doors.find((d) => d[3] === "MK-001");
  const lookup = entrancesByBuilding(doors);
  const row = lookup.get(market[1]);
  assert.equal(row.v[3], "MK-001");
  assert.equal(doors[row.index], market);
  assert.equal(doors[row.other][3], "AT-002");
});

test("street character distinguishes a road from a walking path in every setting", async () => {
  const { streetProfile, landscape, localRoofPlanes } = await import("./settlement.mjs");
  const { settlementStyles } = await import("./settlement-data.mjs");
  for (const style of new Set(settlementStyles(readOverview()).values())) {
    const w = (k) => streetProfile(style, k).width;
    assert.ok(w("road") > w("lane") && w("lane") > w("trail") && w("trail") > w("path"), style);
    assert.equal(streetProfile(style, "path").motor, false);
    assert.equal(streetProfile(style, "jetty").motor, false);
    assert.equal(streetProfile(style, "lane").motor, true);
    assert.ok(landscape(style).yards.length >= 4);
  }
  assert.notEqual(landscape("Port approaches").ground, landscape("Hillside paths").ground);
  assert.equal(localRoofPlanes("flat", 4), false);
  assert.equal(localRoofPlanes("hip", 4), true);
  assert.equal(localRoofPlanes("gable", 6), false);
});
test("mapped approaches retain shared nodes including zero and separate the market doors", async () => {
  const { mappedApproach, doorSummary } = await import("./settlement.mjs");
  const d = {
    doors: [
      ["name", 0, [0, 0, 300, 400], "site", "id", 1],
      ["atm", 0, [100, 0, 500, 300], "other", "id2", null],
    ],
    nodes: [
      [600, 800, null],
      [300, 800, 0],
    ],
    buildings: [[[0, 0], "house", 2, "metal", "#efd", "hip"]],
    fabric: { profiles: [[0, "farmhouse", "veranda", 2020]] },
  };
  assert.deepEqual(mappedApproach(d, 0), [0, 0, 300, 400, 300, 800, 600, 800]);
  assert.deepEqual(mappedApproach(d, 1), [100, 0, 500, 300]);
  const summary = doorSummary(d, 0);
  assert.equal(summary.metres, 12);
  assert.equal(summary.other, 1);
  assert.equal(summary.kind, "farmhouse");
  assert.equal(summary.built, 2020);
  assert.equal(doorSummary(d, 1).metres, 5);
  assert.equal(doorSummary(d, 1).other, 0);
});
test("tree crowns retain their species, shadows and stable variation at any zoom", async () => {
  const { crownRecipe } = await import("./settlement.mjs");
  for (const kind of ["shade", "palm", "pine", "orchard"]) {
    const a = crownRecipe(kind, 6);
    assert.deepEqual(a, crownRecipe(kind, 6));
    assert.notDeepEqual(a, crownRecipe(kind, 7));
    assert.ok(a.length >= 6);
    for (const [x, y, r] of a) assert.ok(Math.hypot(x, y) + r <= 1.001 && r > 0, kind);
  }
});

test("private spurs stay out of public street paint and continue to exist in the source", async () => {
  const { publicStreets } = await import("./settlement-data.mjs");
  const roads = readOverview().roads;
  const visible = publicStreets(roads);
  assert.equal(visible.length, 1201);
  assert.ok(!visible.some((f) => f.name === "HH-0000001"));
  assert.equal(visible.filter((f) => f.type === "ferry").length, 2);
  assert.equal(roads.length, 1280);
  assert.ok(roads.some((f) => f.name === "HH-0000001"));
});
test("path framing leaves space around both ends including a long shared walk", async () => {
  const { frameApproach } = await import("./settlement.mjs");
  const points = [
    [322002, 8858701],
    [322082, 8858568],
    [322120, 8857010],
  ];
  const [[l, b], [r, t]] = frameApproach(points);
  for (const [x, y] of points) {
    assert.ok(x > l && x < r && y > b && y < t);
    assert.ok(Math.min(x - l, r - x) >= (r - l) * 0.07 && Math.min(y - b, t - y) >= (t - b) * 0.07);
  }
});

test("house number markers exclude locator distances", async () => {
  const { houseNumber } = await import("./settlement.mjs");
  assert.equal(houseNumber("55 m north of the boat shed"), undefined);
  assert.equal(houseNumber("40 m south-east of the net racks"), undefined);
  assert.equal(houseNumber("Dew House"), undefined);
  assert.equal(houseNumber("13A Garden Lane"), "13A");
  assert.equal(houseNumber("4 Orchard Lane"), "4");
});

test("street views can be bookmarked for a place and never leak to a theme or household", () => {
  const key = "#explore/1?view=streets&buildings=flat&pick=LC-010101-01";
  assert.equal(linkFor(storyState(key)), key);
  for (const route of [
    "#halvi/1?view=streets&pick=ST-0904",
    "#explore/1?view=streets&layer=access&pick=ST-0904",
    "#explore/1?view=streets&pick=LC-010101-01.0",
    "#explore/1?view=streets",
  ]) {
    assert.equal(storyState(route).view, "auto");
  }
});
test("the flooded marker tracks an irrigated bed as planting changes", async () => {
  const { bedAnchor } = await import("./itinerary.mjs");
  const strip = [0, 0, 3200, 0, 3200, 400, 0, 400];
  const garden = [1, strip.map((x, i) => (i % 2 ? x + 1000 : x))];
  assert.deepEqual(
    bedAnchor(
      { origin: [500, 400], fabric: { fields: { hill: false, strips: [[4, strip], garden] } } },
      [516, 402]
    ),
    [516, 412]
  );
  assert.throws(
    () => bedAnchor({ origin: [0, 0], fabric: { fields: { hill: false, strips: [[2, strip]] } } }, [0, 0]),
    /bed/
  );
});
test("street setting in the Explore map aligns with streets and remains visibly local", async () => {
  const { centralBlock } = await import("./settlement-data.mjs");
  const d = {
    origin: [100, 200],
    buildings: [[[1500, 300, 1600, -10]], [[500, -300, 900, -20]]],
    fabric: { style: "Hillside paths" },
  };
  const result = centralBlock(d);
  assert.equal(result.style, "Hillside paths");
  assert.ok(result.radius >= 90 && result.radius < 400);
});
