import assert from "node:assert/strict";
import test from "node:test";
import { costJourney } from "../scripts/journey_cost_ledger.js";
const h = {
  id: "HH-0000003",
  place: "ST-0739",
  door: "D-0739-16230",
  opening: 600,
  cash: 600,
  income: 3400,
  spending: 3220,
  transport: 360,
};
const ferry = { mode: "ferry", line: "FR-02", start: 27000 };
const trip = {
  options: { place: h.place, door: h.door, site: "BK-006", day: 2, departure: "05:30" },
  out: { legs: [ferry], arrival: 47000 },
  visit: { end: 49000, endOffset: 0 },
  home: { legs: [ferry], arrival: 61200 },
  nights: 1,
  status: "complete",
};
test("January replacement, payment timing and a second trip", () => {
  for (const [collection, balance, total, need] of [
    ["both", 780, 360, 180],
    ["pension", -1020, 360, 180],
    ["missed", -2620, 360, 360],
    ["retry", 420, 720, 540],
  ]) {
    const c = costJourney(trip, h, { collection });
    assert.deepEqual([c.balance, c.total, c.need], [balance, total, need]);
  }
});
test("party spends together, room shared, two workdays each", () => {
  const c = costJourney(trip, h, {
    companion: true,
    wage: 300,
    helperWage: 150,
    meal: 25,
    room: 250,
    care: 60,
  });
  assert.deepEqual(
    [c.lost, c.food, c.lodging, c.care, c.fares, c.total, c.balance],
    [900, 150, 250, 120, 720, 2140, -1360],
  );
});
test("reimbursement still requires money at departure", () => {
  for (const [support, need] of [
    ["refund", 360],
    ["voucher", 0],
  ]) {
    const c = costJourney(trip, h, { support, cash: 100 });
    assert.deepEqual([c.total, c.need, c.gap], [0, need, Math.max(0, need - 100)]);
  }
});
test("unknown return remains unknown", () => {
  const c = costJourney({ ...trip, home: null, status: "no_return", nights: null }, h);
  assert.deepEqual([c.outward, c.total, c.need, c.balance], [180, null, null, null]);
});
test("reject invalid assumptions", () => {
  for (const prices of [
    { room: -1 },
    { wage: 3.5 },
    { meal: "5" },
    { cost: 50 },
    { collection: "unknown" },
  ])
    assert.throws(() => costJourney(trip, h, prices));
  assert.throws(() => costJourney(trip, { ...h, door: "wrong" }));
});

test("no outward is unknown and zero time cannot collect", () => {
  assert.equal(
    costJourney({ ...trip, status: "outbound_unavailable", out: { legs: [], arrival: null } }, h)
      .outward,
    null,
  );
  assert.throws(() =>
    costJourney({ ...trip, options: { ...trip.options, visit: 0 } }, h, { collection: "both" }),
  );
});

test("through fares, transfers, paid leave and partial work", () => {
  const bus = { mode: "bus", line: "B01", metres: 5001, start: 28800 };
  const same = {
    ...trip,
    nights: 0,
    out: { arrival: 31000, legs: [bus, { ...bus, line: "B02", metres: 5000 }] },
    visit: { end: 32400, endOffset: 0 },
    home: { legs: [], arrival: 36000 },
  };
  const c = costJourney(same, h, { wage: 300, work: "hourly", cash: null });
  assert.deepEqual([c.fares, c.lost, c.gap], [26, 75, null]);
  assert.equal(
    costJourney({ ...same, options: { ...same.options, day: 6 } }, h, { wage: 300 }).lost,
    0,
  );
  assert.equal(costJourney(same, h).lost, 0);
});
