import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import { readNela } from "./nela.mjs";

const { days, checks, sites } = readNela();

test("the seven checkpoints focus on the household and the four Marindi entrances", () => {
  assert.deepEqual(
    days.map((d) => [d.date, d.site]),
    [
      ["2026-01-01", "HH-0000001"],
      ["2026-02-03", "HC-001"],
      ["2026-03-12", "HF-002"],
      ["2026-03-16", "HF-002"],
      ["2026-03-17", "PS-002"],
      ["2026-03-24", "SW-001"],
      ["2026-04-23", "HC-001"],
    ]
  );
  assert.deepEqual(
    Object.values(sites).map(({ id, name, door, xy }) => [id, name, door, xy]),
    [
      ["HH-0000001", "4 Orchard Lane", "D-0516-10584", [301473.99, 8857407.49]],
      ["HC-001", "Marindi Community Health Centre", "D-0516-10749", [301681.69, 8857722.67]],
      ["HF-002", "Marindi District Hospital", "D-0516-11455", [302457.97, 8858075.72]],
      ["PS-002", "Marindi Civil Registration Office", "D-0516-11133", [302113.98, 8857536.27]],
      ["SW-001", "Marindi District Social Welfare Office", "D-0516-11034", [302001.31, 8857404.59]],
    ]
  );
  for (const day of days) assert.equal(sites[day.site].id, day.site);
});

test("one delivery, no receipt evidence and a later child visit remain distinct", () => {
  assert.deepEqual(
    days.map((d) => d.births),
    [0, 0, 1, 1, 1, 1, 1]
  );
  assert.deepEqual(
    days.map((d) => d.events.length),
    [0, 1, 2, 2, 2, 2, 3]
  );
  const [antenatal, birth, vaccination] = days.at(-1).events;
  assert.equal(antenatal.subject, "P-001");
  assert.deepEqual(birth.sources, ["E-012", "E-159"]);
  assert.equal(birth.occurrence, "BIRTH-01");
  assert.equal(birth.newborn, "NELA-01");
  assert.equal(vaccination.subject, birth.newborn);
  for (const day of days) {
    assert.equal(day.notification, day.births ? "sent" : null);
    assert.equal(day.receipt, null);
    assert.equal(day.registered, day.date >= "2026-03-17" ? "2026-03-17" : null);
    assert.equal("registration_number" in day, false);
  }
});

test("authorised answers on 24 March support only a draft", () => {
  assert.deepEqual(checks, {
    matched: { as_of: "2026-03-24", provider: "CRPD", registered: true, status: "matched", under_five: true },
    unavailable: { status: "unavailable" },
    unmatched: { status: "unmatched" },
    refused: { status: "refused" },
  });
  for (const day of days) {
    const intake = day.date >= checks.matched.as_of;
    assert.deepEqual(
      [day.members, day.drafts, day.awards, day.payments],
      [intake ? 5 : 4, intake ? 1 : 0, 0, 0]
    );
  }
});

test("reject altered story inputs and stale editions without changing installed data", (t) => {
  const read = fs.readFileSync;
  let suffix;
  t.mock.method(fs, "readFileSync", (url, encoding) => {
    const body = read(url, encoding);
    return String(url).endsWith(suffix) ? body + " " : body;
  });
  for (suffix of [
    "partner-demos/checkpoints.json",
    "reference/SHA256SUMS",
    "reconciled/SHA256SUMS",
    "directory/combined.csv",
    "addresses/places/ST-0516.js",
  ]) {
    assert.throws(readNela, /checksum/, suffix);
  }
});
