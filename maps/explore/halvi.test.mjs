import assert from "node:assert/strict";
import test from "node:test";
import query from "../../data/journey-costs/query.cjs";
import { readHalvi } from "./halvi.mjs";

const story = readHalvi();

test("map retains all K1 vertices in each direction without joining separate legs", () => {
  const { economy, run } = query.make();
  const example = economy.examples.halvi;
  assert.equal(story.edition, "2026.8-K1");
  assert.equal(story.routing, "2026.8-R1");
  for (const weather of ["rain", "dry"]) {
    const { timing } = run({ ...example, route: { ...example.route, weather } });
    for (const direction of ["out", "home"]) {
      const legs = story[weather][direction];
      assert.deepEqual(
        legs.map((l) => l.kind),
        ["walk", "walk", "ferry", "walk", "walk"]
      );
      assert.deepEqual(
        legs.map((l) => l.xy),
        timing[direction].legs.map((l) => l.xy)
      );
      assert.deepEqual(
        legs.map((l) => l.metres),
        timing[direction].legs.map((l) => l.metres)
      );
      assert.equal(timing[direction].status, "unknown");
    }
  }
  const { home, village, jetty, port, harbour, bank } = story.anchors;
  const legs = story.rain.out;
  assert.deepEqual(
    [home, village, jetty, port, harbour, bank],
    [legs[0].xy[0], legs[0].xy.at(-1), legs[2].xy[0], legs[2].xy.at(-1), legs[4].xy[0], legs[4].xy.at(-1)]
  );
  assert.equal(legs[2].from, "Pyr jetty");
  assert.equal(legs[2].to, "Carrowen pier");
  assert.doesNotMatch(JSON.stringify(story), /HH-|D-0739|water stand/);
});

test("the rainy visit misses Tuesday's last check-in and resumes at the bank Wednesday", () => {
  const { dry, rain } = story;
  for (const route of [dry, rain]) {
    assert.equal(route.out[0].start, "05:30");
    assert.equal(route.out[2].line, "FR-02");
    assert.equal(route.out[2].depart, "10:45");
    assert.equal(route.visitMinutes, 30);
    assert.equal(route.cutoff, "13:45");
    assert.equal(route.lastFerry, "14:15");
  }
  assert.deepEqual([rain.out[2].land, rain.out[2].end], ["13:01", "13:09"]);
  assert.deepEqual([rain.arrival, rain.visitEnd, rain.missed], ["13:16", "13:46", true]);
  assert.deepEqual(
    [rain.home[0].start, rain.home[2].depart, rain.returnAt, rain.nights],
    ["05:00", "06:45", "11:58", 1]
  );
  assert.deepEqual([dry.arrival, dry.visitEnd, dry.missed], ["12:39", "13:09", false]);
  assert.deepEqual(
    [dry.home[2].start, dry.home[2].depart, dry.returnAt, dry.nights],
    ["13:14", "14:15", "17:57", 0]
  );
});

test("a repeat pays twice for the round trip and collects the money once", () => {
  assert.deepEqual(story.cash, {
    opening: 600,
    both: { need: 180, reserve: 360, fares: 360, balance: 780, received: 3400, repeats: 1 },
    retry: { need: 540, reserve: 720, fares: 720, balance: 420, received: 3400, repeats: 2 },
  });
});
