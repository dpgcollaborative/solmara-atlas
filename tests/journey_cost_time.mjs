import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
const require = createRequire(import.meta.url);
const { engine, study, get, run } = require("../data/regional-access/query.cjs").make();
const { journeyCostTime } = require("../scripts/journey_cost_time.js");
const pyr = { place: "ST-0739", door: "D-0739-16145", site: "BK-006" };
const clinic = { ...pyr, site: "HF-013" };
const bus = { place: "ST-0208", to: "ST-0516", departure: "05:00", walkLimit: 10 };
const local = { place: "ST-0516", door: "D-0516-10584", site: "MK-001" };

function plan(input) {
  const data = {};
  if (input.door) data[input.place] = get(input.place);
  const site = engine.sites.get(input.site);
  if (site) data[site.place_id] = get(site.place_id);
  return journeyCostTime(engine, study, data, input);
}
function near(a, b) {
  assert.ok(Math.abs(a - b) < 1e-6, a + " differs from " + b);
}
function checkComplete(r) {
  assert.equal(r.status, "complete");
  assert.equal(r.home.offset, r.nights);
  assert.equal(r.home.day, 1 + ((r.options.day - 1 + r.nights) % 7));
  near(r.seconds, r.nights * 86400 + r.home.arrival - engine.secs(r.options.departure));
  for (const side of [r.out, r.home]) {
    let t = side === r.out ? engine.secs(r.options.departure) : side.start;
    for (const leg of side.legs) {
      near(leg.start, t);
      near(leg.end - leg.start, leg.seconds);
      t = leg.end;
    }
    near(t, side.arrival);
    near(
      side.legs.reduce((sum, l) => sum + l.seconds, 0),
      side.seconds,
    );
    assert.ok(t < 86400);
  }
}
test("Pyr bank same-day matches R1 and an optional overnight starts at the bank door", () => {
  const raw = run(pyr);
  const now = plan(pyr),
    later = plan({ ...pyr, minNights: 1 });
  checkComplete(now);
  checkComplete(later);
  assert.equal(now.nights, 0);
  assert.equal(later.nights, 1);
  assert.equal(later.requiredNights, 0);
  assert.deepEqual(now.out.legs, raw.legs);
  assert.deepEqual(now.home.legs, raw.home.legs);
  assert.equal(now.home.legs.find((l) => l.mode === "ferry").trip, "FR-02-B-855");
  assert.equal(later.home.legs.find((l) => l.mode === "ferry").trip, "FR-02-B-405");
  assert.deepEqual(now.visit, later.visit);
  assert.equal(later.home.start, 5 * 3600);
  assert.equal(later.home.legs[0].door, "D-0271-08137");
  assert.equal(later.home.legs.at(-1).door, pyr.door);
  assert.deepEqual(later.home.legs[0].edges, raw.home.legs[0].edges);
  assert.deepEqual(later.home.legs.at(-1).edges, raw.home.legs.at(-1).edges);
  assert.notEqual(later.home.legs.at(-1).seconds, raw.legs[0].seconds);
});
test("clinic visit can miss closing, or fit yet miss the ferry", () => {
  const next = plan(clinic);
  checkComplete(next);
  assert.equal(next.requiredNights, 1);
  assert.equal(next.out.window, "in_session");
  assert.equal(next.out.visitFits, false);
  assert.equal(next.visit.day, 3);
  assert.equal(next.visit.offset, 1);
  assert.equal(next.visit.start, 8 * 3600);
  assert.equal(next.home.start, 8.5 * 3600);
  assert.equal(next.home.legs[0].door, "D-0272-08525");
  assert.equal(next.home.legs.at(-1).door, pyr.door);
  assert.deepEqual(
    next.home.legs.filter((l) => l.trip).map((l) => l.trip),
    ["B06-A-560", "FR-02-B-855"],
  );
  const short = plan({ ...clinic, visit: 20 });
  checkComplete(short);
  assert.equal(short.visit.offset, 0);
  assert.equal(short.attempts[0].status, "no_service");
  assert.equal(short.requiredNights, 1);
  assert.equal(short.home.start, 5 * 3600);
});
test("Friday late arrival waits through Sunday, unfit sessions and impossible returns fail visibly", () => {
  const monday = plan({ ...clinic, day: 5, delay: 60 });
  checkComplete(monday);
  assert.equal(monday.out.window, "outside_session");
  assert.equal(monday.visit.day, 1);
  assert.equal(monday.nights, 3);
  assert.equal(monday.requiredNights, 3);
  const tooLong = plan({ ...clinic, visit: 481 });
  assert.equal(tooLong.status, "no_visit");
  assert.equal(tooLong.visit, null);
  const stuck = plan({ ...clinic, day: 5, visit: 480 });
  assert.equal(stuck.status, "no_return");
  assert.equal(stuck.visit.end, 16 * 3600);
  for (const r of [tooLong, stuck]) {
    assert.equal(r.nights, null);
    assert.equal(r.attempts.length, 4);
    assert.equal(r.seconds, null);
    assert.equal(r.home, null);
  }
});
test("full departure IDs apply only to day zero and Sundays have a separate timetable", () => {
  const bank = plan({ ...pyr, full: ["FR-02-B-855", "FR-02-B-405"] });
  checkComplete(bank);
  assert.equal(bank.requiredNights, 1);
  assert.equal(bank.home.legs.find((l) => l.mode === "ferry").trip, "FR-02-B-405");
  const sunday = plan({ ...bus, day: 6, minNights: 1, resume: "06:30", full: ["B01-B-485"] });
  checkComplete(sunday);
  assert.equal(sunday.home.day, 7);
  assert.equal(sunday.home.legs[0].trip, "B01-B-485");
  assert.equal(
    plan({ ...bus, day: 5, minNights: 1, resume: "06:30" }).home.legs[0].trip,
    "B01-B-425",
  );
});
test("one service per door, no inferred shelter activation or early opening", () => {
  const hall = plan({ ...pyr, site: "SC-006" });
  assert.equal(hall.status, "activation_unknown");
  assert.equal(hall.out.destination_door, "D-0271-07654X");
  assert.equal(hall.visit, null);
  assert.equal(hall.home, null);
  const bank = plan({ place: "ST-0271", site: "BK-006" });
  checkComplete(bank);
  assert.equal(bank.out.window, "early_opening_unknown");
  assert.equal(bank.visit.start, 9 * 3600);
  const market = plan(local),
    atm = plan({ ...local, site: "AT-002" });
  checkComplete(market);
  checkComplete(atm);
  assert.equal(market.visit.start, 6.5 * 3600);
  assert.equal(atm.visit.start, 6 * 3600);
  assert.notEqual(market.out.destination_door, atm.out.destination_door);
  assert.deepEqual(market.home.legs[0].edges, run(local).home.legs[0].edges);
});
test("all profiles, wet local paths, proposal and split alignment closures use M2 in reverse", () => {
  for (const profile of [
    "walk",
    "rest",
    "chair",
    "crutches",
    "pushchair",
    "outreach",
    "produce",
    "stretcher",
  ]) {
    const input = { ...local, proposal: true, profile, weather: "rain", minNights: 2 };
    const r = plan(input);
    checkComplete(r);
    const raw = run({ ...local, proposal: true, profile, weather: "rain" });
    assert.deepEqual(r.home.legs[0].edges, raw.home.legs[0].edges);
    near(r.home.seconds, raw.home.seconds);
    assert.equal(r.home.status, raw.home.status);
  }
  const input = { place: "ST-0012", site: "HF-005", closed: ["NE-b02f8a833864a391"] };
  const detour = plan({ ...input, minNights: 1 });
  checkComplete(detour);
  assert.deepEqual(detour.home.legs[0].edges, run(input).home.legs[0].edges);
  assert.notDeepEqual(detour.home.legs[0].edges, run({ ...input, closed: [] }).home.legs[0].edges);
});
test("no outbound cannot be rescued by lodging", () => {
  for (const options of [
    { closed: ["FR-02"] },
    { weather: "storm" },
    { walkLimit: 20 },
    { mode: "walk" },
    { departure: "22:00" },
  ]) {
    const r = plan({ ...pyr, ...options, minNights: 3 });
    assert.equal(r.status, "outbound_unavailable");
    assert.equal(r.nights, null);
    assert.equal(r.seconds, null);
    assert.equal(r.home, null);
    assert.equal(r.visit, null);
  }
  assert.equal(plan({ ...local, profile: "chair" }).out.status, "blocked");
});
test("waiting for the clinic affects check-in and the boarding assumptions persist", () => {
  const input = {
    place: "ST-0187",
    door: "D-0187-06363",
    site: "HF-009",
    departure: "05:00",
    profile: "chair",
    crew: "booked",
  };
  const sameDay = plan(input);
  checkComplete(sameDay);
  assert.equal(sameDay.visit.start, 8 * 3600);
  assert.equal(sameDay.home.start, 8.5 * 3600);
  assert.equal(sameDay.home.legs.find((l) => l.trip).trip, "FR-01-B-570");
  const next = plan({ ...input, minNights: 1 });
  checkComplete(next);
  const boat = next.home.legs.find((l) => l.trip);
  assert.equal(boat.trip, "FR-01-B-450");
  assert.equal(boat.buffer, 40 * 60);
  assert.equal(boat.release, 14 * 60);
  assert.equal(boat.crew, "booked");
  assert.equal(next.home.status, "unknown");
  assert.equal(plan({ ...input, crew: "unavailable" }).out.status, "blocked");
  assert.equal(plan({ ...input, landing: "mainland" }).out.status, "blocked");
});
test("a stop dwell may cross midnight and never implies service hours", () => {
  const r = plan({ place: "ST-0208", to: "ST-0208", departure: "23:50", visit: 30 });
  checkComplete(r);
  assert.equal(r.out.window, "stop");
  assert.equal(r.visit.start, 23 * 3600 + 50 * 60);
  assert.equal(r.visit.end, 20 * 60);
  assert.equal(r.nights, 1);
  assert.equal(r.home.start, 5 * 3600);
});
test("strict controls and classic script entry point", () => {
  for (const minNights of [-1, 4, 1.5, "1", null])
    assert.throws(() => plan({ ...bus, minNights }), /minNights/);
  for (const resume of ["25:30", "23:60", ["08:00"], null])
    assert.throws(() => plan({ ...bus, resume }), /resume/);
  assert.throws(() => plan({ ...bus, typo: true }), /Unknown option/);
  const script = readFileSync(new URL("../scripts/journey_cost_time.js", import.meta.url), "utf8");
  const sandbox = {};
  runInNewContext(script, sandbox);
  const r = sandbox.journeyCostTime(engine, study, {}, bus);
  checkComplete(r);
});
