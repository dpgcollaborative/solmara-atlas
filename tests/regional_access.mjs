import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { resolve } from "node:path";
const folder = resolve(process.argv[2]),
  { make } = createRequire(import.meta.url)("../scripts/regional_access_query.cjs");
const { run, engine, study, table } = make(folder);
const nor = { place: "ST-0187", to: "ST-0208", departure: "04:18" };
const pyr = { place: "ST-0739", door: "D-0739-16145", site: "BK-006", departure: "05:30" };
test("gate includes check-in exactly once and alighting is separate", () => {
  const f = run(nor).legs.find((l) => l.mode === "ferry");
  assert.equal(f.line, "FR-01");
  assert.equal(f.depart, 395 * 60);
  assert.equal(f.cutoff, 365 * 60);
  assert.ok(Math.abs(f.ride - 1157.10013998) < 0.0001);
  assert.equal(f.seconds, f.wait + f.ride + f.release);
  assert.equal(engine.pick([330, 450], 300 * 60, 1800), 0);
  assert.equal(engine.pick([330, 450], 300 * 60 + 1, 1800), 1);
  assert.equal(engine.pick([330, 450], 450 * 60, 1800), -1);
});
test("missed sailing differs from closure and an inaccessible landing", () => {
  assert.equal(run({ ...nor, departure: "20:00" }).status, "no_service");
  for (const o of [{ closed: ["FR-01"] }, { weather: "storm" }, { mode: "walk" }])
    assert.equal(run({ ...nor, ...o }).status, "disconnected");
  for (const landing of ["island", "mainland"])
    assert.equal(run({ ...nor, profile: "chair", crew: "booked", landing }).status, "blocked");
  assert.equal(run({ ...nor, profile: "chair", crew: "unavailable" }).status, "blocked");
  const r = run({ ...nor, profile: "chair", crew: "booked", landing: "level" });
  assert.equal(r.status, "unknown");
  assert.ok(r.seconds > 0);
});
test("one departure for a through bus, skip a full run", () => {
  const o = { place: "ST-0208", to: "ST-0516", departure: "05:00", walkLimit: 10 };
  const r = run(o),
    b = r.legs.filter((l) => l.mode === "bus");
  assert.equal(b.length, 1);
  assert.equal(b[0].line, "B01");
  assert.ok(b[0].edges.length > 20);
  assert.equal(run({ ...o, full: [b[0].trip] }).seconds - r.seconds, 3600);
  assert.equal(run({ ...o, closed: ["B01"] }).status, "no_service");
});
test("door legs, destination hours, return and actual route time", () => {
  const r = run(pyr);
  assert.equal(r.status, "unknown");
  assert.equal(r.destination_door, "D-0271-08137");
  assert.equal(r.legs[0].door, pyr.door);
  assert.equal(r.legs.at(-1).door, r.destination_door);
  assert.equal(r.window, "in_session");
  assert.ok(r.home);
  assert.ok(r.home.seconds > 0);
  assert.ok(Math.abs(r.legs.reduce((a, l) => a + l.seconds, 0) - r.seconds) < 1e-5);
  assert.equal(run({ ...pyr, closed: ["FR-02"] }).seconds, null);
  assert.equal(run({ ...pyr, walkLimit: 20 }).status, "no_service");
});
test("strict references and local access", () => {
  for (const o of [
    { closed: ["bad"] },
    { full: ["bad"] },
    { place: "bad" },
    { day: 8 },
    { departure: "24:00" },
    { profile: "bad" },
    { door: "bad" },
  ])
    assert.throws(() => run({ ...nor, ...o }));
  const o = { place: "ST-0516", door: "D-0516-10584", site: "MK-001", profile: "chair" };
  assert.equal(run(o).status, "blocked");
  assert.equal(run({ ...o, proposal: true }).status, "assistance");
  assert.equal(run({ ...o, site: "AT-002", proposal: true }).destination_door, "D-0516-10948X");
});
test("line topology retains all G2 origins", () => {
  assert.equal(table.lines.length, 12);
  assert.equal(study.places.length, 415);
});
test("no silent closure or reference coercion, disconnection precedes local blockage", () => {
  for (const o of [
    { to: ["ST-0208"] },
    { departure: ["05:30"] },
    { closure: ["FR-01"] },
    { door: false },
    { door: "" },
  ])
    assert.throws(() => run({ ...nor, ...o }));
  assert.equal(run({ ...pyr, weather: "storm", profile: "chair" }).status, "disconnected");
});
test("closing a shared G2 alignment also removes every split M2 segment in either direction", () => {
  const base = { place: "ST-0012", site: "HF-005" },
    id = "NE-b02f8a833864a391",
    data = make(folder),
    d = data.get(base.place);
  const uses = (result) =>
    result.legs.some((l) => l.edges.some((ref) => d.edges[+ref.split("/E")[1]][3] === id));
  assert.ok(uses(data.run(base)));
  for (const proposal of [false, true]) {
    const changed = data.run({ ...base, proposal, closed: [id] });
    assert.ok(!uses(changed));
    if (changed.home) assert.ok(!uses(changed.home));
  }
  assert.ok(uses(data.run(base)));
});
test("do not blame the starting door for a market threshold", () => {
  const r = run({ place: "ST-0516", door: "D-0516-10584", site: "MK-001", profile: "chair" });
  assert.ok(!r.reason.includes("at D-0516-10584"));
  assert.match(
    run({ place: "ST-0208", to: "ST-0516", profile: "chair", crew: "unavailable", walkLimit: 10 })
      .reason,
    /crew/,
  );
});
test("explain a missed last sailing and a late transfer", () => {
  const clinic = run({ ...pyr, site: "HF-013" });
  assert.equal(clinic.home.status, "no_service");
  assert.equal(clinic.home.lastFerries[0].cutoff, 13 * 3600 + 45 * 60);
  assert.equal(clinic.home.lastFerries[0].from, "Carrowen pier");
  assert.ok(clinic.home.lastFerries[0].cutoff < clinic.arrival);
  assert.equal(clinic.window, "in_session");
  assert.equal(clinic.visitFits, false);
  const bus = clinic.legs.find((l) => l.mode === "bus");
  assert.ok(bus.margin > 3000 && bus.margin < 3300);
  const late = run({ ...pyr, site: "HF-013", delay: 60 });
  assert.equal(late.window, "outside_session");
  assert.equal(late.legs.find((l) => l.mode === "bus").trip, "B06-B-875");
  assert.equal(run({ ...pyr, full: ["FR-02-B-855"] }).home.lastFerries[0].depart, 405 * 60);
});
