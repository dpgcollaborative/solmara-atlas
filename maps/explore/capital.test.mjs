import test from "node:test";
import assert from "node:assert/strict";
import { readCapital } from "./capital-data.mjs";
import { labelExtent, facingWalls, cityChapter } from "./capital.mjs";
import { shelterPhase, routePoint } from "./capital-exercises.mjs";
import { linkFor, storyState } from "./core.mjs";
import { demoLinks } from "./entry.mjs";

const model = readCapital();

test("the city guide and its current A4 door survive a shared link", () => {
  for (const scope of ["site", "full", "portable"])
    assert.ok(demoLinks(scope).some((r) => r.href === "#navaro/1"));
  const state = storyState("#navaro/8?base=aerial&pick=D-0649-12963&buildings=flat");
  assert.equal(state.mode, "navaro");
  assert.equal(state.step, 7);
  assert.equal(state.buildings, "flat");
  assert.equal(linkFor(state), "#navaro/8?base=aerial&buildings=flat&pick=D-0649-12963");
  assert.deepEqual(storyState(linkFor(state)), state);
  assert.equal(storyState("#navaro/999").step, cityChapter.length - 1);
  assert.equal(storyState("#navaro/0?buildings=oops").buildings, "raised");
  assert.equal(storyState("#navaro/6?phase=recovery").phase, "recovery");
  assert.equal(storyState("#navaro/6?phase=oops").phase, "initial");
  assert.equal(linkFor(storyState("#navaro")), "#navaro/1");
  for (const extent of ["district", "commune"]) {
    const hash = "#navaro/1?extent=" + extent;
    assert.equal(linkFor(storyState(hash)), hash);
  }
  for (const hash of [
    "#navaro/1?extent=unknown",
    "#navaro/2?extent=district",
    "#explore?extent=commune",
    "#navaro/1?extent=district&pick=D-0649-12963",
  ])
    assert.equal(storyState(hash).extent, "city");
  assert.equal(linkFor(storyState("#navaro/5?layer=access&delay=1&weather=rain")), "#navaro/5");
});

test("city colour comes from five registered neighbourhoods, never drawn borders", () => {
  const { guide, fabric } = model;
  assert.equal(guide.id, "ST-0649");
  assert.deepEqual(
    guide.areas.map((a) => [a.name, a.doors, a.people, a.homes]),
    [
      ["Port centre", 992, 12234, 3392],
      ["North west", 16449, 108043, 30110],
      ["North east", 7584, 51549, 14311],
      ["South west", 7159, 48064, 13333],
      ["Western extension", 4300, 27310, 7521],
    ]
  );
  assert.equal(
    guide.areas.reduce((n, a) => n + a.people, 0),
    247200
  );
  assert.equal(
    guide.areas.reduce((n, a) => n + a.homes, 0),
    68667
  );
  assert.equal(fabric.parks.length, 92);
  assert.equal(fabric.profiles.length, 36786);
  assert.equal(fabric.profiles.filter(([area]) => area < 0).length, 302);
  for (const [i, area] of guide.areas.entries()) {
    assert.equal(fabric.profiles.filter(([k]) => k === i).length, area.doors);
    assert.ok(area.xy.every(Number.isFinite));
  }
  assert.equal(guide.areas[0].offices, 43);
  assert.equal(guide.areas[1].shops, 1059);
  assert.equal(guide.areas[3].apartments, 470);
  assert.doesNotMatch(
    JSON.stringify({ guide, fabric }),
    /HH-|"aliases"|"notes"|"residents"|"households"|"refs"/
  );
});

test("anchor details and shared address claims come from the current doors", () => {
  const {
    guide: { anchors: a, claims, walk },
  } = model;
  assert.equal(a.myrtle.label, "50 Old Myrtle Grove");
  assert.equal(a.myrtle.floors, 7);
  assert.equal(a.myrtle.flats, 25);
  assert.equal(a.shop.label, "16 Nutmeg Drive");
  assert.equal(a.shop.flats, 5);
  assert.equal(a.shop.shops, 1);
  assert.equal(a.coast.label, "2 Kite Court");
  assert.equal(a.coast.flats, 28);
  assert.equal(a.office.label, "2 Port Avenue");
  assert.deepEqual(
    claims.map((key) => a[key].label),
    ["2 Garden Lane", "2 Elm Lane"]
  );
  assert.deepEqual([walk.from, walk.to], [a.home.id, a.bank.id]);
  assert.deepEqual([walk.xy[0], walk.xy.at(-1)], [a.home.xy, a.bank.xy]);
  assert.equal(walk.status, "accessible");
  for (const chapter of cityChapter) for (const name of chapter.stops) assert.ok(a[name], name);
});

test("temporary water, wash and shelter pads are independent of permanent dwellings", () => {
  const {
    guide: { shelter },
  } = model;
  for (const [phase, date, total, pads] of [
    ["baseline", "01 Jan 2026", 0, 0],
    ["initial", "12 Feb 2026", 14, 12],
    ["recovery", "15 Apr 2026", 8, 6],
    ["closed", "01 Oct 2026", 0, 0],
  ]) {
    const view = shelterPhase(shelter, phase);
    assert.equal(view.date, date);
    assert.equal(view.items.length, total);
    assert.equal(view.shelters, pads);
    if (phase === "recovery")
      assert.deepEqual(
        view.items.map((item) => item[0]),
        ["water", ...Array(6).fill("core"), "wash"]
      );
  }
  assert.equal(linkFor(storyState("#navaro/6?phase=closed")), "#navaro/6?phase=closed");
});

test("the walk follows distance along each actual bend, even at coincident nodes", () => {
  const xy = [
    [1, 1],
    [1, 1],
    [1, 4],
    [2, 4],
  ];
  assert.deepEqual(routePoint(xy, 0), [1, 1]);
  assert.deepEqual(routePoint(xy, 0.5), [1, 3]);
  assert.deepEqual(routePoint(xy, 0.875), [1.5, 4]);
  assert.deepEqual(routePoint(xy, 1), [2, 4]);
  assert.deepEqual(
    routePoint(
      [
        [0, 1],
        [0, 1],
      ],
      1
    ),
    [0, 1]
  );
});

test("street reservations include the full length of a vertical label", () => {
  assert.deepEqual(labelExtent(100, 14, 0), [100, 14]);
  assert.deepEqual(labelExtent(100, 14, Math.PI / 2).map(Math.round), [14, 100]);
  assert.ok(labelExtent(100, 14, Math.PI / 4).every((n) => n > 80));
});

test("block walls face the same way for both footprint windings and preserve a concave corner", () => {
  const front = [
    [0, 0],
    [12, 0],
    [12, 3],
    [6, 3],
    [6, 7],
    [0, 7],
  ];
  const flipped = front.slice().reverse();
  for (const ring of [front, flipped]) {
    const walls = facingWalls(ring, [-0.32, -1]);
    // Screen coordinates grow down. A block offset to the north west exposes
    // both south-facing walls and both east-facing walls.
    assert.deepEqual(
      walls.map(([a, b]) => [a, b].sort((a, b) => a[1] - b[1] || a[0] - b[0])).sort(),
      [
        [
          [12, 0],
          [12, 3],
        ],
        [
          [6, 3],
          [12, 3],
        ],
        [
          [6, 3],
          [6, 7],
        ],
        [
          [0, 7],
          [6, 7],
        ],
      ].sort()
    );
  }
});
