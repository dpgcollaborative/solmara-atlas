import assert from "node:assert/strict";
import { test } from "node:test";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const script = readFileSync(new URL("./village-landscape.js", import.meta.url), "utf8");
const { villageDoors, villageRow } = runInNewContext(script + "\n({villageDoors, villageRow})", { Set });

test("chapter highlights use service doors and keep a point-only nursing station off the roofs", () => {
  const school = { door: "school" };
  const pyr = { school, nursing: { door: "clinic" }, civil: { door: "civil" }, identity: { door: "id" } };
  const fenyr = { school, nursing: { door: null } };
  assert.deepEqual(villageDoors("pyr", pyr, 2), new Set(["school", "clinic", "civil", "id"]));
  assert.deepEqual(villageDoors("pyr", pyr, 3), new Set(["civil", "id"]));
  assert.deepEqual(villageDoors("pyr", pyr, 4), new Set(["clinic"]));
  for (const step of [1, 2, 3]) assert.deepEqual(villageDoors("fenyr", fenyr, step), new Set(["school"]));
  assert.deepEqual(villageDoors("fenyr", fenyr, 4), new Set());
});

test("crop rows follow the paired sides of a bent strip, including its narrower ends", () => {
  const ring = [
    [0, 0],
    [3, 1],
    [6, 2],
    [9, 1],
    [12, 0],
    [12, 2],
    [9, 5],
    [6, 6],
    [3, 5],
    [0, 2],
  ];
  assert.deepEqual(structuredClone(villageRow(ring, 0.25)), [
    [0, 0.5],
    [3, 2],
    [6, 3],
    [9, 2],
    [12, 0.5],
  ]);
});

test("illustrated solar arrays stay on the service buildings whose power source is known", () => {
  const { villageSolar } = runInNewContext(script + "\n({villageSolar})");
  const places = {
    school: { door: "school", power: "solar-battery" },
    nursing: { door: null, power: "solar-battery" },
    civil: { door: "civil", access: "offline · solar-battery" },
    identity: { door: "other" },
  };
  assert.equal(villageSolar(places, "school"), true);
  assert.equal(villageSolar(places, "civil"), true);
  for (const key of [null, undefined, "other", "unregistered"])
    assert.equal(villageSolar(places, key), false);
});
test("overview contours leave space for the village and legible height labels", () => {
  const { contourSpacing } = runInNewContext(script + "\n({contourSpacing})");
  assert.equal(contourSpacing(0.07), 200);
  assert.equal(contourSpacing(0.24), 100);
  assert.equal(contourSpacing(1.2), 0);
});
