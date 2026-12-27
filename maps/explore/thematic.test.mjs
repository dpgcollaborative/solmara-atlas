import test from "node:test";
import assert from "node:assert/strict";
import { storyState, linkFor } from "./core.mjs";
import {
  mapLevel,
  styleFor,
  rateColor,
  timeBand,
  travelBands,
  bestHit,
  listings,
  radiusFor,
} from "./thematic.mjs";

test("the first two zoom steps change geography relative to the fitted country on wide and narrow screens", () => {
  assert.equal(mapLevel(0, 0.008), "district");
  assert.equal(mapLevel(0.85, 0.004), "commune");
  assert.equal(mapLevel(1.7, 0.017), "commune");
  assert.equal(mapLevel(2.55, 0.014), "settlement");
  assert.equal(mapLevel(5, 0.12), "street");
});
test("shared links restore the chosen measure and never tint story chapters", () => {
  for (const [layer, option, val] of [
    ["older", "measure", "people"],
    ["access", "view", "times"],
  ]) {
    const s = storyState("#explore/1?layer=" + layer + "&" + option + "=" + val + "&pick=XS-0101");
    assert.equal(s[option], val);
    assert.deepEqual(storyState(linkFor(s)), s);
    assert.equal(styleFor(s, "district"), val);
    assert.equal(styleFor({ ...s, mode: "halvi" }, "district"), "base");
  }
  const access = storyState("#explore/1?layer=access&view=bad");
  assert.equal(styleFor(access, "district"), "access");
  assert.equal(styleFor(access, "commune"), "access");
  assert.equal(styleFor(access, "settlement"), "times");
  assert.equal(styleFor(access, "street"), "times");
  assert.equal(styleFor(storyState("#explore/1?layer=older&measure=bad"), "street"), "older");
  assert.equal(styleFor(storyState("#explore/1?layer=health"), "district"), "directory");
  assert.equal(styleFor(storyState(""), "district"), "base");
});
test("one continuous key distinguishes the observed age range and saturates at the labelled limits", () => {
  assert.notEqual(rateColor("older", 0.06), rateColor("older", 0.067));
  assert.equal(rateColor("older", 0), rateColor("older", 0.055));
  assert.equal(rateColor("older", 0.08), rateColor("older", 0.163));
  assert.notEqual(rateColor("access", 0), rateColor("access", 1));
  assert.equal(radiusFor(400), 2 * radiusFor(100));
  assert.equal(radiusFor(0), 0);
});
test("bands include the boundary and distinguish no journey from a long journey", () => {
  assert.deepEqual(
    [0, 15, 15.1, 30, 30.1, 60, 60.1, 120, 121, null].map(timeBand),
    [0, 0, 1, 1, 2, 2, 3, 3, 4, 5]
  );
  assert.deepEqual(
    travelBands(
      [
        [0, 0],
        [1, 1],
      ],
      [null, null, 1]
    ),
    [
      {
        band: 5,
        xy: [
          [0, 0],
          [1, 1],
        ],
      },
    ]
  );
  assert.deepEqual(
    travelBands(
      [
        [0, 0],
        [1, 1],
      ],
      [15, 15, 0]
    ),
    [
      {
        band: 0,
        xy: [
          [0, 0],
          [1, 1],
        ],
      },
    ]
  );
});
test("times on a bent road can be fastest at both ends, with crossings measured by length", () => {
  const strips = travelBands(
    [
      [0, 0],
      [20, 0],
      [20, 0],
      [20, 80],
    ],
    [10, 10, 100]
  );
  assert.deepEqual(
    strips.map((s) => s.band),
    [0, 1, 2, 1, 0]
  );
  assert.deepEqual(
    strips.map((s) => s.xy.at(-1).map(Math.round)),
    [
      [5, 0],
      [20, 0],
      [20, 60],
      [20, 75],
      [20, 80],
    ]
  );
  for (let i = 1; i < strips.length; i++) assert.deepEqual(strips[i - 1].xy.at(-1), strips[i].xy[0]);
  assert.deepEqual(
    travelBands(
      [
        [0, 0],
        [2, 0],
        [7, 0],
      ],
      [0, 7, 7]
    ),
    [
      {
        band: 0,
        xy: [
          [0, 0],
          [2, 0],
          [7, 0],
        ],
      },
    ]
  );
});
test("drawn directory marks win over invisible door targets at the same entrance", () => {
  const cursor = { x: 22, y: 33 };
  const door = { x: 22, y: 33, h: 16, w: 16, kind: "pick", address: true };
  const visible = { x: 22.0001, y: 33, w: 10, h: 10, kind: "pick" };
  const step = { x: 30, y: 31, w: 12, h: 12, kind: "step" };
  assert.equal(bestHit([door, visible], cursor), visible);
  assert.equal(bestHit([step, door, visible], cursor), step);
  assert.equal(bestHit([door], cursor), door);
  assert.equal(bestHit([door, visible], { x: 70, y: 30 }), undefined);
});
test("service counts partition directory entries without losing shared locations or moving proxies", () => {
  const towns = new Map([
    ["E", { id: "E", communeId: "C1", districtId: "D" }],
    ["W", { id: "W", communeId: "C2", districtId: "D" }],
  ]);
  const directory = [
    { place: "E", id: "a", xy: [1, 2] },
    { place: "E", id: "b", xy: [1, 2] },
    { place: "W", id: "c", xy: [2, 3] },
  ];
  for (const [level, size] of [
    ["district", 1],
    ["commune", 2],
    ["settlement", 2],
    ["street", 2],
  ]) {
    const groups = listings(directory, towns, level);
    assert.equal(groups.size, size);
    assert.deepEqual([...groups.values()].flat(), directory);
  }
  assert.equal(listings(directory, towns, "district").get("D").length, 3);
  assert.equal(listings(directory, towns, "commune").get("C1").length, 2);
});
