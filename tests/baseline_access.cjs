"use strict";
const assert = require("node:assert/strict");
const { test } = require("node:test");
const path = require("node:path");
const { make, locate, replay } = require("../scripts/baseline_access.cjs");
const data = path.resolve(__dirname, "../data");
const router = make(data);
const input = {
  ...require("../data/emergency/access.json").cases.cyclone.stages.response
    .query,
  profile: "walk",
  departure: "11:45",
};
const hms = (t) => new Date(Math.round(t) * 1000).toISOString().slice(11, 19);

test("measure along a bent road and reject unrelated parallel links", () => {
  const match = locate([
    [0, 0],
    [3, 0],
    [3, 4],
  ]);
  assert.ok(Math.abs(match([3, 1]) - 4 / 7) < 1e-8);
  assert.equal(match([3.01, 1]), null);
});

test("remain on Tuesday's timetable but respect the storm on the final approach", () => {
  const { original, stop, best, conflicts } = router.compare(input);
  assert.deepEqual(
    [original, stop, best].map((t) => hms(t.arrival)),
    ["15:26:19", "15:31:15", "15:25:17"],
  );
  assert.deepEqual(
    [original, stop, best].map((t) => t.visitFits),
    [true, false, true],
  );
  assert.equal(best.status, "unknown");
  assert.equal(best.home.status, "unknown");
  assert.equal(conflicts.length, 4);
  assert.equal(best.via, "approach");
  assert.ok(best.home.arrival > best.arrival + input.visit * 60);
  for (const trip of [best, stop, best.home, stop.home]) {
    assert.ok(trip.legs.length);
    assert.ok(
      !trip.legs.flatMap((l) => l.edges).includes("NE-8eeb0b7aa7817537"),
    );
    assert.ok(
      !trip.legs
        .flatMap((l) => l.edges)
        .some((id) => input.closed.includes(id)),
    );
    assert.ok(
      Math.abs(trip.legs.reduce((s, l) => s + l.seconds, 0) - trip.seconds) <
        1e-6,
    );
  }
  assert.equal(
    router.compare({ ...input, weather: "dry" }).conflicts.length,
    0,
  );
});

test("partial trail overlap uses the correct phase and direction without disabling rides", () => {
  const v = router.compare({ ...input, profile: "chair" });
  assert.deepEqual(
    v.conflicts
      .filter((c) => c.place === input.place)
      .map((c) => c.link)
      .sort(),
    [203, 205],
  );
  const atMerel = (x) => x.filter((c) => c.place === "LC-040101-02");
  assert.equal(atMerel(v.conflicts).length, 46);
  assert.equal(atMerel(v.homeConflicts).length, 46);
  assert.equal(v.best.arrival, null);
  assert.equal(v.best.home, null);
  assert.equal(v.best.status, "blocked");
  assert.match(v.best.reason, /Merel/);
  assert.ok(
    v.alternatives.every(
      (a) => a.source !== "NP-LC-040105-03-06d316902851f7af",
    ),
  );
  assert.equal(
    router
      .compare({ ...input, profile: "chair", proposal: true })
      .conflicts.some((c) => c.link === 203),
    false,
  );
  assert.equal(hms(router.original(input).arrival), "15:26:19");
});

test("64 emergency replays agree with R1 before any new constraint", () => {
  const rows = replay(data, router);
  assert.equal(rows.length, 64);
  assert.equal(rows.filter((t) => t.original.arrival != null).length, 24);
  assert.equal(rows.filter((t) => t.conflicts.length).length, 6);
  assert.equal(rows.filter((t) => t.best.arrival != null).length, 20);
  assert.ok(rows.every((t) => !t.conflicts.length || t.exercise === "cyclone"));
  for (const t of rows) {
    if (!t.conflicts.length) assert.equal(t.original.arrival, t.best.arrival);
    if (!t.original.arrival) assert.equal(t.best.arrival, null);
  }
});

test("each flagged comparison has a usable direction, a trace and a visible exercise warning", () => {
  const { compact } = require("../scripts/baseline_access.cjs");
  const checked = compact({
    input,
    exercise: "cyclone",
    stage: "response",
    variant: "test",
    ...router.compare(input),
  });
  assert.equal(checked.best.via, "approach");
  assert.ok(checked.trace.direct.length > 2 && checked.trace.stop.length > 2);
  assert.equal(checked.trace.blocks.length, 4);
  const html = require("node:fs").readFileSync(
    path.join(data, "../emergency/index.html"),
    "utf8",
  );
  assert.match(html, /id="walkEvidence"/);
  assert.equal((html.match(/walk_review: walkReview\(\)/g) || []).length, 2);
  assert.ok(html.includes("Merel"));
  assert.match(html, /baseline-options\/index.html#walk/);
});
