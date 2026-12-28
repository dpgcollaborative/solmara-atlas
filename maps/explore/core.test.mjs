import test from "node:test";
import assert from "node:assert/strict";
import { lookup, storyState, linkFor, outline, dayLabel, entrance } from "./core.mjs";

test("stable links retain rehearsal choices and reject invalid steps", () => {
  for (const kind of ["nela", "halvi", "explore"]) {
    const s = storyState("#" + kind + "/3?weather=rain&base=terrain&check=refused&retry=1");
    assert.equal(s.mode, kind);
    assert.deepEqual(storyState(linkFor(s)), s);
    assert.equal(s.base, "terrain");
    assert.equal(s.weather, "rain");
    assert.equal(s.retry, true);
    assert.equal(s.check, "refused");
  }
  assert.equal(storyState("#nela/-8").step, 0);
  assert.equal(storyState("#halvi/100").step, 4);
  assert.equal(storyState("#nela/NaN?base=bad").base, "map");
  assert.equal(dayLabel("2026-03-16"), "16 Mar");
});

test("match addresses and place names, including accents and reversed order", () => {
  const index = ["4 Orchard Lane, Marindi", "14 Orchard Lane, Marindi", "Pyr Village", "Mérine"];
  assert.deepEqual(lookup(index, "Marindi 4 Orchard"), [0]);
  assert.deepEqual(lookup(index, "méri"), [3]);
  assert.deepEqual(lookup(index, "Merine"), [3]);
  assert.deepEqual(lookup(index, ""), []);
});
test("use both axes of the detailed data and retain turns when thinning lines", () => {
  assert.deepEqual(entrance({ origin: [500, 1000] }, ["A", 0, [-150, 300, 0, 0]]), [498.5, 1003]);
  assert.deepEqual(entrance({ origin: [500, 8858000.12] }, ["A", 0, [0, 7560]]), [500, 8858075.72]);
  assert.deepEqual(
    outline(
      [
        [0, 0],
        [1, 0],
        [2, 0],
        [2, 1],
      ],
      0.1
    ),
    [
      [0, 0],
      [2, 0],
      [2, 1],
    ]
  );
});

test("prioritise exact town names over story or service keywords", () => {
  const idx = ["Halvi in Pyr Village", "Nela in Marindi", "Marindi", "Pyr Village"];
  assert.deepEqual(lookup(idx, "Marindi", 1), [2]);
  assert.equal(lookup(idx, "pyr Village")[0], 3);
});
