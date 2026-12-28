import { serviceLabel } from "./core.mjs";
import test from "node:test";
import { execFileSync } from "node:child_process";
import assert from "node:assert/strict";
import { readOverview, checkInputs, relief } from "./atlas.mjs";
import { readHalvi } from "./halvi.mjs";
import { readNela } from "./nela.mjs";

test("the field, service, and training editions form a coherent release", () => {
  const versions = checkInputs();
  assert.equal(versions.geography, "2026.8-G2");
  assert.equal(versions.services, "2026.8-P2");
  assert.throws(() => checkInputs({ current: "another edition" }), /geography/i);
});

test("one projected chart, P2 access estimates and the original routes agree", () => {
  const o = readOverview();
  assert.equal(o.places.length, 415);
  assert.equal(
    o.places.reduce((n, p) => n + p.residents, 0),
    1318200
  );
  assert.equal(o.sites.length, 2393);
  assert.equal(o.sites.filter((s) => s.service === "hospitals").length, 14);
  assert.equal(o.sites.filter((s) => s.position === "point" && !s.door).length, 257);
  assert.equal(
    o.places.reduce((n, p) => n + p.rain, 0),
    845416
  );
  assert.equal(
    o.places.reduce((n, p) => n + p.delay, 0),
    773729
  );
  assert.equal(o.islands.length, 3);
  assert.equal(o.fields.length, 782);
  assert.ok(o.fields.every((f) => f.tone >= 0 && f.tone <= 5 && f.xy.length > 3));
  assert.equal(o.roads.filter((r) => r.type === "ferry").length, 2);
  assert.deepEqual(o.sites.find((s) => s.id === "HF-002").door, readNela().sites["HF-002"].door);
  const pier = o.places.find((p) => p.name === "Carrowen Harbour").xy;
  const [x, y] = readHalvi().anchors.harbour;
  assert.ok(Math.hypot(pier[0] - x, pier[1] - y) < 1);
});

test("100 m ground samples are north-up in the same projection", () => {
  const { grid, left, top, width, height, step } = relief();
  assert.equal(grid.length, width * height);
  const { places } = readOverview();
  const close = places.filter(
    ({ xy: [x, y], elevation }) =>
      Math.abs(grid[Math.floor((top - y) / step) * width + Math.floor((x - left) / step)] - elevation) < 30
  );
  assert.ok(close.length > 375, close.length);
  assert.equal(grid[0], -9999);
});

test("verify the published inputs and both explicit edition selectors", async () => {
  const { publishedSources } = await import("./atlas.mjs");
  const snapshots = publishedSources();
  assert.equal(snapshots.size, 29);
  assert.equal(
    snapshots.get("data/country/people.csv").blob,
    execFileSync("git", ["--no-optional-locks", "hash-object", "data/country/people.csv"], {
      cwd: new URL("../../", import.meta.url),
      encoding: "utf8",
    }).trim()
  );
  assert.equal([...snapshots.values()].filter((s) => s.preserved).length, 4);
  const versions = checkInputs();
  assert.equal(versions.addresses, "2026.8-A4");
  assert.equal(versions.housing, "2026.8-H3");
  assert.equal(versions.published, 29);
  assert.throws(() => checkInputs(undefined, { current: "2026.8-P1" }), /service edition/);
});

test("The directory distinguishes a proposal from an established market and preserves the location evidence", () => {
  const places = readOverview().sites;
  const proxies = places.filter((s) => s.source === "scenario" && !s.door);
  assert.equal(proxies.length, 930);
  assert.equal(proxies.filter((s) => s.service === "markets").length, 43);
  for (const site of proxies) {
    assert.match(serviceLabel(site), /^(Proposed|Scenario) /);
    assert.match(serviceLabel(site), /settlement proxy/);
  }
  assert.equal(
    serviceLabel(places.find((s) => s.id === "I1-MK-ST-0012")),
    "Proposed market · settlement proxy"
  );
  assert.equal(serviceLabel(places.find((s) => s.id === "MK-001")), "market");
  assert.match(serviceLabel(places.find((s) => s.id === "I1-AT-0101-001")), /^Candidate/);
  assert.equal(serviceLabel({ kind: "Street address" }), "Street address");
});

test("thematic layers can drill from the named district to a settlement without averaging rates", () => {
  const overview = readOverview();
  const village = overview.places.find((p) => p.name === "Falem");
  assert.equal(village.districtId, "XS-0101");
  assert.equal(village.communeId, "XS-010101");
  assert.equal(overview.regions.length, 78);
  const district = overview.regions.find((a) => a.id === village.districtId);
  assert.equal(district.name, "Ketterin");
  assert.equal(district.older, 1413);
  assert.equal(district.residents, 21900);
  assert.equal(district.rain, 0);
  assert.equal(
    overview.places.reduce((total, p) => total + p.older, 0),
    91283
  );
});
