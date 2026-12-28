// Exercise the public country guide from the same settlement and home in each case.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { make } from "../data/regional-access/query.cjs";

const read = name => readFileSync(new URL("../" + name, import.meta.url));
const digest = name => createHash("sha256").update(read(name)).digest("hex");
const study = make();
const link = "data/regional-access/index.html#place=ST-0739&door=D-0739-16145&site=";

test("the regional timetable uses the same geography, walks and directory", () => {
  for (const name of ["reference", "mobility-national", "service-journeys"]) {
    assert.equal(study.table.parents[name], digest("data/" + name + "/SHA256SUMS"));
  }
  assert.equal(digest("data/service-journeys/inventory.csv"), digest("data/infrastructure/sites.csv"));
  const manifest = read("data/regional-access/SHA256SUMS").toString().trimEnd();
  for (const entry of manifest.split("\n")) {
    const [hash, file] = entry.split("  ");
    assert.equal(digest("data/regional-access/" + file), hash, file);
  }
});

test("the country directory links the emergency exercises and both Pyr visits", () => {
  const guide = read("README.md").toString();
  for (const target of ["REGIONAL-ACCESS.md", "EMERGENCY-ACCESS.md", "data/regional-access/index.html", link + "HF-013", link + "BK-006"]) {
    assert.ok(guide.includes("](" + target + ")"), target);
    assert.ok(read(target.split("#")[0]).length > 0);
  }
  assert.ok(read("COUNTRY-PRIORITIES.md").toString().includes("](REGIONAL-ACCESS.md)"));
});

test("arrival, visit and return are three different questions", () => {
  const trip = site => study.run(Object.fromEntries(new URLSearchParams((link + site).split("#")[1])));
  const clinic = trip("HF-013"), bank = trip("BK-006");
  assert.equal(clinic.window, "in_session");
  assert.equal(clinic.visitFits, false);
  assert.equal(clinic.home.status, "no_service");
  assert.equal(clinic.home.arrival, null);
  assert.equal(bank.visitFits, true);
  assert.equal(Math.floor(bank.home.arrival / 60), 18 * 60);
  assert.equal(bank.home.status, "unknown");
});
