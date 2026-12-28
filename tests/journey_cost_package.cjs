"use strict";
const assert = require("node:assert/strict"),
  fs = require("node:fs"),
  path = require("node:path");
const root = path.resolve(process.argv[2] || "data/journey-costs");
const { run, economy } = require(path.join(root, "query.cjs")).make();
assert.equal(economy.homes.length, 9);
const halvi = economy.examples.halvi,
  c = run(halvi);
assert.deepEqual(
  [c.cost.balance, c.cost.need, c.timing.nights, c.timing.requiredNights],
  [780, 180, 1, 1],
);
assert.equal(run(economy.examples.dry).timing.nights, 0);
assert.equal(run(economy.examples.retry).cost.balance, 420);
assert.equal(run(economy.examples.closed).cost.balance, -2260);
const clinic = run(economy.examples.clinic);
assert.equal(clinic.timing.visit.offset, 1);
assert.equal(clinic.cost.lost, 600);
assert.equal(clinic.cost.lodging, 250);
assert.equal(run({ ...halvi, route: { ...halvi.route, weather: "storm" } }).cost.balance, null);
assert.throws(() => run({ ...halvi, household: "HH-0000001" }));
assert.throws(() => run({ ...halvi, extra: 4 }));
for (const value of Object.values(economy.examples)) assert.ok(run(value).timing.status);
const rows = require(path.join(root, "survey.js"));
assert.equal(rows.length, 830);
const seen = new Set();
for (const r of rows) {
  seen.add(r.place + r.weather);
  if (r.status === "complete") {
    assert.equal(r.total, r.fares + r.food + r.lodging + r.fees + r.lost);
    assert.equal(r.need, r.total - r.lost);
  } else assert.equal(r.total, null);
}
assert.equal(seen.size, 830);
assert.equal(fs.readFileSync(path.join(root, "survey.csv"), "utf8").trim().split("\n").length, 831);
console.log("Verified K1 examples and 830 settlement tests");

const change = (patch = {}, prices = {}) =>
  run({ ...halvi, route: { ...halvi.route, ...patch }, prices: { ...halvi.prices, ...prices } });
assert.throws(() => change({ visit: 0 }), /Allow time/);
assert.equal(change({ departure: "22:00" }).cost.outward, null);
assert.equal(change({ visit: 480 }).cost.outward, 180);
assert.equal(change({ visit: 480 }).cost.total, null);
assert.equal(change({}, { room: 300 }).cost.balance, 480);
assert.equal(change({}, { support: "voucher" }).cost.need, 0);
assert.equal(change({}, { support: "refund" }).cost.need, 180);
assert.equal(change({ weather: "dry", minNights: 2 }).timing.requiredNights, 0);
assert.equal(run(economy.examples.orvan).cost.lost, 300);
for (const weather of ["dry", "rain"]) {
  const group = rows.filter((r) => r.weather === weather);
  assert.equal(group.length, 415);
  assert.equal(group.filter((r) => r.total !== null).length, weather === "dry" ? 388 : 351);
  for (const r of group) if (r.status === "outbound_unavailable") assert.equal(r.outward, null);
  for (const { place, site, total, need, nights } of group.filter((_, i) => i % 29 === 0)) {
    const { cost, timing } = run({ route: { place, site, weather }, prices: economy.surveyPrices });
    assert.deepEqual([cost.total, cost.need, timing.nights], [total, need, nights]);
  }
}
console.log("Verified wet and dry samples against independent uncached journeys");

const byCase = require(path.join(root, "support.json"));
assert.equal(byCase.length, 830);
for (const [i, r] of rows.entries()) {
  const p = byCase[i];
  assert.deepEqual([r.place, r.weather, r.site], [p.place, p.weather, p.site]);
  assert.equal(p.refund_need, r.need);
  if (r.total === null) assert.equal(p.waiver_need, null);
  else {
    assert.equal(p.waiver_need, r.need - r.fares);
    assert.equal(p.refund_total, p.waiver_total);
    assert.equal(p.leave_total, r.total - r.lost);
    assert.equal(p.host_need, r.need - r.lodging);
  }
}
for (const weather of ["dry", "rain"]) {
  const g = byCase.filter((x) => x.weather === weather && x.waiver_need !== null);
  assert.equal(g.filter((x) => x.refund_need > 600).length, weather === "dry" ? 8 : 4);
  assert.equal(g.filter((x) => x.waiver_need > 600).length, 0);
}
console.log("Verified support comparisons");
