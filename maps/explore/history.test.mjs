import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { gunzipSync } from "node:zlib";
import { historyFrame, historyYear, historyYears } from "./history.mjs";

function tile(path, key) {
  const text = readFileSync(new URL(path, import.meta.url), "utf8");
  const [id, data, edition] = JSON.parse("[" + text.slice("solmaraTile(".length, -3) + "]");
  assert.equal(id, key);
  return { data, edition };
}

const decode = (encoded) => JSON.parse(gunzipSync(Buffer.from(encoded, "base64")));
const timeline = tile("../history/timeline.js", "history-timeline");
const data = decode(timeline.data);
const overview = decode(tile("../tiles/overview.js", "overview").data.overview);

test("the slider can only select years supplied by the chosen study", () => {
  assert.equal(timeline.edition, "history-v1");
  assert.equal(data.edition, timeline.edition);
  assert.deepEqual(historyYears.urban, [1949, 1979, 1999, 2014, 2026]);
  assert.equal(historyYear("urban", "1979"), 1979);
  assert.equal(historyYear("urban", 1980), 2026);
  assert.equal(historyYear("population", "2007"), 2007);
  assert.equal(historyYear("population", "2007.5"), 2026);
  assert.equal(historyYear("infrastructure", 2026), 2025);
});

test("published January estimates agree with P2 geography without adding overlapping areas", () => {
  const start = historyFrame(data, "population", 2007);
  assert.equal(start.total, 1070802);
  assert.equal(start.previousTotal, null);
  assert.equal(start.values["XS-040204"], 212991);
  assert.equal(historyYears.population.length, 20);
  const end = historyFrame(data, "population", 2026);
  assert.equal(end.total, 1318200);
  assert.equal(end.firstTotal, start.total);
  assert.equal(end.previousTotal, 1303858);
  assert.equal(end.values["XS-040204"], 262200);
  for (const key of ["districtId", "communeId"]) {
    const totals = new Map();
    for (const p of overview.places) totals.set(p[key], (totals.get(p[key]) || 0) + p.residents);
    for (const [id, total] of totals) assert.equal(end.values[id], total, id);
  }
});

test("G2 counts sites in all 415 settlements including explicit zeroes", () => {
  const snapshots = historyYears.urban.map((year) => historyFrame(data, "urban", year));
  assert.deepEqual(
    snapshots.map((f) => f.total),
    [13110, 84952, 192091, 237929, 252261]
  );
  assert.deepEqual(
    snapshots.map((f) => f.values["ST-0649"]),
    [1245, 11486, 25774, 32954, 36484]
  );
  assert.equal(snapshots[1].previousTotal, snapshots[0].total);
  assert.equal(snapshots[4].firstTotal, snapshots[0].total);
  assert.equal(Object.values(snapshots[0].values).filter((value) => value === 0).length, 31);
  assert.deepEqual(new Set(Object.keys(data.urban)), new Set(overview.places.map((p) => p.id)));
});

test("historical openings use the surviving inventory and current site locations", () => {
  const first = historyFrame(data, "infrastructure", 1965);
  const end = historyFrame(data, "infrastructure", 2025);
  assert.equal(historyYears.infrastructure.length, 61);
  assert.equal(first.total, 1);
  assert.equal(first.previousTotal, null);
  assert.equal(first.facilities[0].id, "HF-056");
  assert.equal(first.values["ST-0208"], 1);
  assert.equal(Object.values(first.values).filter((value) => value === 0).length, 414);
  assert.equal(end.total, 261);
  assert.equal(end.firstTotal, 1);
  assert.equal(end.previousTotal, 261);
  assert.equal(end.facilities.length, 261);
  const sites = new Map(overview.sites.map((s) => [s.id, s]));
  const categories = { hospitals: "hospitals", healthCentres: "centres", nursingStations: "stations" };
  for (const f of end.facilities) {
    const site = sites.get(f.id);
    assert.equal(site.place, f.place, f.id);
    assert.equal(categories[site.service], f.category, f.id);
  }
  assert.equal(end.facilities.find((f) => f.id === "HC-001").year, 2000);
  assert.equal(historyFrame(data, "infrastructure", 1967).total, 4);
  assert.equal(historyFrame(data, "infrastructure", 1966).total, 2);
});
