import test from "node:test";
import assert from "node:assert/strict";
import { villageMode, storyState, linkFor } from "./core.mjs";
import { demoLinks } from "./entry.mjs";
import { guideRoute, routePosition, villageChapters, durationLabel, distanceLabel } from "./village.mjs";
import { groundSample, elevationProfile } from "./village-data.mjs";

test("the two guides keep their own entrances, scale and weather in links", () => {
  for (const [mode, door] of [
    ["pyr", "D-0739-16399"],
    ["fenyr", "D-0901-16561"],
  ]) {
    assert.equal(villageMode(mode), true);
    assert.equal(villageChapters[mode].length, 5);
    for (const scope of ["portable", "site", "full"])
      assert.ok(demoLinks(scope).some((d) => d.href === "#" + mode + "/1"));
    const state = storyState(
      "#" +
        mode +
        "/8?base=aerial&weather=rain&buildings=flat&layer=older&phase=closed&pick=" +
        door +
        "&layout=compare&block=hill"
    );
    assert.equal(state.mode, mode);
    assert.equal(state.step, 4);
    assert.equal(state.pick, door);
    assert.equal(state.buildings, "flat");
    assert.equal(state.weather, "rain");
    assert.equal(state.phase, "initial");
    assert.equal(state.layer, "places");
    assert.equal(state.block, "");
    assert.deepEqual(storyState(linkFor(state)), state);
    assert.equal(
      linkFor(storyState("#" + mode + "/1?pick=D-0649-15178&layer=access&delay=1")),
      "#" + mode + "/1"
    );
    assert.equal(linkFor(storyState("#" + mode + "/1?pick=ID-004&check=refused&retry=1")), "#" + mode + "/1");
  }
  for (const other of ["explore", "halvi", "nela", "navaro", "constructor", "toString"])
    assert.equal(villageMode(other), false);
});

test("distance scrubbing follows bends and repeated points without inventing a shortcut", () => {
  const xy = [
    [100, 100],
    [100, 104],
    [100, 104],
    [103, 104],
  ];
  const t = guideRoute(xy);
  assert.equal(t.length, 7);
  assert.deepEqual(routePosition(t, -1), xy[0]);
  assert.deepEqual(routePosition(t, 1.1), xy.at(-1));
  assert.deepEqual(routePosition(t, 0.5), [100, 103.5]);
  assert.deepEqual(routePosition(t, 5 / 7), [101, 104]);
  assert.throws(
    () =>
      guideRoute([
        [0, 1],
        [0, 1],
      ]),
    /route/i
  );
  assert.throws(
    () =>
      guideRoute([
        [0, 1],
        [1, NaN],
      ]),
    /route/i
  );
  assert.equal(distanceLabel(240.001), "240 m");
  assert.equal(distanceLabel(13114.88), "13.1 km");
  assert.equal(durationLabel(393.44), "6 h 33 min");
  assert.equal(durationLabel(239.97376), "4 h");
  assert.equal(durationLabel(90), "1 h 30 min");
});

test("relief samples use cell centres, north up, and exclude sea pixels", () => {
  const dem = { left: 0, top: 200, step: 100, width: 2, height: 2, grid: [100, 200, 300, 400] };
  assert.equal(groundSample(dem, [50, 150]), 100);
  assert.equal(groundSample(dem, [150, 50]), 400);
  assert.equal(groundSample(dem, [100, 100]), 250);
  assert.equal(groundSample(dem, [0, 100]), 200);
  assert.equal(groundSample(dem, [-1, 100]), null);
  const land = { ...dem, grid: [100, 200, 300, -32768] };
  assert.equal(groundSample(land, [100, 100]), 200);
  assert.equal(groundSample(land, [150, 50]), null);
  const line = guideRoute([
    [50, 150],
    [50, 50],
    [150, 50],
  ]);
  assert.deepEqual(elevationProfile(dem, line, 4), [100, 200, 300, 350, 400]);
  assert.throws(() => elevationProfile(land, line, 4), /Missing terrain/);
});

test("a landing and a satellite settlement are links local to the right Pyr chapter", () => {
  for (const a of ["#pyr/1?pick=LC-030310-07", "#pyr/2?view=landing", "#pyr/1?pick=ST-0739"]) {
    assert.equal(linkFor(storyState(a)), a);
  }
  for (const a of [
    "#pyr/2?pick=LC-030310-07",
    "#fenyr/2?view=landing",
    "#pyr/1?view=landing",
    "#pyr/1?pick=LC-030310-08",
    "#fenyr/1?pick=ST-0739",
  ]) {
    assert.equal(linkFor(storyState(a)), a.split("?")[0]);
  }
});
