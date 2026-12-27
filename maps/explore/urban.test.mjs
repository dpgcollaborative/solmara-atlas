import test from "node:test";
import assert from "node:assert/strict";
import { readOverview, checkInputs } from "./atlas.mjs";
import { readLocal } from "./local.mjs";
import { readCapital } from "./capital-data.mjs";
import { readUrban, verifyUrban } from "./urban-source.mjs";
import { proposedCity, cityPlanEnabled, addressHeading, cityStudySites, streetFrame } from "./urban.mjs";
import { storyState, linkFor, entrance } from "./core.mjs";

test("the street study is a shareable city view, independent of the analytical layers", () => {
  for (const [key] of Object.entries(cityStudySites)) {
    for (const layout of ["proposed", "register", "compare"]) {
      const s = storyState("#navaro/1?layout=" + layout + "&block=" + key);
      assert.equal(s.layout, layout);
      assert.equal(s.block, key);
      assert.deepEqual(storyState(linkFor(s)), s);
      assert.equal(cityPlanEnabled(s), layout !== "register");
    }
  }
  for (const a of [
    "#explore/1?layer=access",
    "#explore/1?layer=older",
    "#nela/2",
    "#halvi/3",
    "#navaro/4",
    "#navaro/6",
    "#navaro/1?extent=district",
  ]) {
    const s = storyState(a + (a.includes("?") ? "&" : "?") + "block=olive&layout=compare");
    assert.equal(s.block, "");
    assert.equal(cityPlanEnabled(s), false);
    assert.equal(linkFor(s), a);
  }
  assert.equal(storyState("#navaro/1?block=unknown").block, "");
  assert.equal(storyState("#navaro/1?layout=compare").layout, "proposed");
  assert.equal(storyState("#navaro/1?block=olive&layout=compare&pick=D-0649-15178").layout, "proposed");
  assert.equal(storyState("#navaro/2?block=olive").block, "");
  assert.equal(linkFor(storyState("#navaro/3?layout=register")), "#navaro/3?layout=register");
});

test("real Navaro data keeps one source of truth for every door, case and height", () => {
  const versions = checkInputs(),
    chart = readOverview(),
    { guide, fabric } = readCapital(chart);
  const plan = readUrban(chart, guide, versions, fabric.trees);
  const raw = Array.from(readLocal()).find((d) => d.id === guide.id);
  raw.fabric = {
    ...fabric,
    lots: fabric.lots.map((row) => row.map((v, i) => Math.round((v - raw.origin[i % 2]) * 100))),
    plan,
  };
  const moves = new Set(plan.moves.map((row) => row[0]));
  assert.throws(() => verifyUrban({ ...plan, source: "stale" }, plan.source, raw.doors.length), /source/);
  assert.throws(() => verifyUrban({ ...plan, paths: [] }, plan.source, raw.doors.length), /paths/);
  assert.throws(
    () =>
      verifyUrban(
        { ...plan, moves: [plan.moves[0], ...plan.moves.slice(0, -1)] },
        plan.source,
        raw.doors.length
      ),
    /move/
  );
  assert.throws(() => verifyUrban({ ...plan, gardens: [] }, plan.source, raw.doors.length), /garden/);
  assert.throws(() => verifyUrban({ ...plan, courtLinks: [] }, plan.source, raw.doors.length), /court/);
  assert.equal(moves.size, plan.stats.moved);
  assert.ok(plan.stats.after.aligned > 80);
  const original = JSON.stringify(raw);
  const city = proposedCity(raw);
  assert.strictEqual(city, proposedCity(raw));
  assert.notEqual(raw, city);
  assert.equal(JSON.stringify(raw), original);
  assert.equal(city.doors.length, 36484);
  assert.equal(city.buildings.length, 36786);
  assert.equal(city.nodes.length, 0);
  assert.equal(city.fabric.trees.length, plan.stats.trees);
  assert.equal(city.lines.length, raw.lines.length + plan.newStreets.length + plan.passages.length);
  assert.ok(city.fabric.design);
  assert.ok(!raw.fabric.design);
  for (const [i, row] of city.doors.entries()) {
    const [name, b, coords, site, id, tail] = row;
    assert.deepEqual(
      [name, b, site, id, tail],
      [...raw.doors[i].slice(0, 2), ...raw.doors[i].slice(3, 5), null]
    );
    const updated = city.buildings[b],
      base = raw.buildings[b];
    assert.deepEqual(updated.slice(1), base.slice(1));
    if (!moves.has(i)) {
      assert.deepEqual(coords, raw.doors[i][2]);
      assert.equal(updated, base);
    } else {
      assert.ok(coords.every(Number.isSafeInteger));
      assert.ok(updated[0].every(Number.isSafeInteger));
      const dims = (p) => [Math.hypot(p[2] - p[0], p[3] - p[1]), Math.hypot(p[4] - p[2], p[5] - p[3])];
      const src = dims(base[0]);
      assert.ok(dims(updated[0]).every((w, n) => Math.abs(w - src[n]) < 1.6));
    }
  }
  for (const a of Object.values(guide.anchors)) assert.deepEqual(entrance(city, city.doors[a.index]), a.xy);
  const hosted = new Set(
    chart.sites
      .filter((s) => s.place === guide.id)
      .map((s) => s.door)
      .filter(Boolean)
  );
  const fixed = raw.doors.filter((d) => hosted.has(d[4]));
  assert.equal(fixed.length, 314);
  for (const d of fixed) assert.equal(city.buildings[d[1]], raw.buildings[d[1]]);
  const visit = raw.doors.find((d) => d[4] === "D-0649-282372");
  assert.deepEqual(addressHeading(city, visit), {
    title: "Courtyard house",
    near: "Grove Way",
    locator: visit[0],
  });
  assert.equal(addressHeading(raw, raw.doors[3]).title, "2 Elm Lane");
});

test("phone views keep visible façades and the street that gives Old Olive its name", () => {
  for (const site of Object.values(cityStudySites)) {
    const wide = streetFrame(site, 1080);
    assert.equal(wide.span, site.span);
    assert.deepEqual(wide.xy, site.xy);
    for (const width of [250, 310, 620]) {
      const v = streetFrame(site, width);
      assert.ok(width / v.span >= 2.2);
      assert.ok(Math.hypot(site.xy[0] - v.xy[0], site.xy[1] - v.xy[1]) < site.span * 0.25);
    }
  }
  const phone = streetFrame(cityStudySites.olive, 310);
  assert.ok(Math.abs(phone.xy[0] - 408251.5) < phone.span * 0.35);
});
