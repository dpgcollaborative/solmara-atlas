import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readAddressPlace } from "./local.mjs";
import { cityTrees } from "./capital-greens.mjs";
import { capitalWalk } from "./capital-walk.mjs";
import { neighbourhoods } from "./capital.mjs";

const namedDoors = {
  office: "15034",
  myrtle: "15062",
  shop: "198873",
  falcon: "232920",
  coast: "14709",
  moor: "14736",
  garden: "12963",
  elm: "12964",
  home: "14504",
};
const namedServices = {
  station: "AT-001",
  bank: "BK-002",
  registry: "PS-001",
  identity: "ID-001",
  welfare: "SW-002",
  hospital: "HF-001",
  university: "SC-009",
  school: "SC-007",
};

// The P2 settlement row is an allocation within its commune. Compare like
// denominators at each scale, using the published controls above city level.
export function readRegistration(features, overview, cityId) {
  const town = overview.places.find((p) => p.id === cityId);
  const local = new Map(
    features("reconciled/population/registration/places.csv").map(({ properties: p }) => [p.place_id, p])
  );
  const regional = new Map(
    features("reconciled/population/registration/areas.csv").map(({ properties: p }) => [p.code, p])
  );
  const result = {};
  for (const [extent, key] of [
    ["city", "id"],
    ["commune", "communeId"],
    ["district", "districtId"],
  ]) {
    const id = town[key];
    const record = (extent === "city" ? local : regional).get(id);
    assert.ok(record && record.name === town.name, "Review Navaro registration join " + id);
    if (extent !== "city") assert.equal(record.level, extent);
    const members = overview.places.filter((p) => p[key] === id);
    let registered = 0,
      under5 = 0,
      people = 0;
    for (const p of members) {
      const row = local.get(p.id);
      assert.deepEqual(
        [row.commune_code, row.district_code, +row.residents, +row.age0_4],
        [p.communeId, p.districtId, p.residents, p.young]
      );
      assert.equal(+row.under5_registered + +row.under5_unregistered, p.young);
      people += p.residents;
      under5 += p.young;
      registered += +row.under5_registered;
    }
    assert.deepEqual(
      [people, under5, registered, under5 - registered],
      [+record.residents, +record.age0_4, +record.under5_registered, +record.under5_unregistered]
    );
    result[extent] = { id, people, under5, registered, places: members.length };
  }
  return result;
}

export function readCapital(overview) {
  const id = "ST-0649";
  const place = readAddressPlace(id);
  const { buildings, doors, areas: polygons, site } = place;
  const areas = neighbourhoods.map(([name]) => ({
    name,
    doors: 0,
    people: 0,
    homes: 0,
    offices: 0,
    shops: 0,
    apartments: 0,
    xy: [0, 0],
  }));
  // Aligned with the local building array. Detached stores with no entrance
  // have no neighbourhood. No occupancy, case notes or names travel with a roof.
  const profiles = buildings.map((b) => [-1, b[8][0], b[8][5], b[6]]);
  const bounds = [Infinity, Infinity, -Infinity, -Infinity];
  const byId = new Map(),
    bySite = new Map();
  for (const [index, d] of doors.entries()) {
    const k = areas.findIndex((a) => a.name === d.neighbourhood);
    assert.ok(k >= 0 && profiles[d.b][0] === -1 && !byId.has(d.id), "Review Navaro door " + d.id);
    profiles[d.b][0] = k;
    const a = areas[k],
      kind = profiles[d.b][1];
    a.doors++;
    a.people += d.residents;
    a.homes += d.households;
    if (kind === "office") a.offices++;
    if (kind === "apartments") a.apartments++;
    if (kind === "shop-house") a.shops++;
    a.xy[0] += d.x;
    a.xy[1] += d.y;
    bounds[0] = Math.min(bounds[0], d.x);
    bounds[1] = Math.min(bounds[1], d.y);
    bounds[2] = Math.max(bounds[2], d.x);
    bounds[3] = Math.max(bounds[3], d.y);
    byId.set(d.id, index);
    if (d.site) {
      assert.ok(!bySite.has(d.site), d.site);
      bySite.set(d.site, index);
    }
  }
  for (const a of areas) {
    assert.ok(a.doors > 0, a.name);
    a.xy = a.xy.map((n) => Math.round(n / a.doors));
  }
  const anchors = {};
  function keep(key, index) {
    const d = doors[index];
    assert.ok(d, "Missing capital stop " + key);
    const units = d.units || [];
    anchors[key] = {
      id: d.id,
      index,
      label: d.label,
      site: d.site,
      xy: [d.x, d.y],
      area: profiles[d.b][0],
      floors: buildings[d.b][4],
      year: buildings[d.b][6],
      flats: units.filter((u) => u.startsWith("Flat ")).length,
      shops: units.filter((u) => u.startsWith("Shop ")).length,
    };
  }
  for (const [key, n] of Object.entries(namedDoors)) keep(key, byId.get("D-0649-" + n));
  for (const [key, code] of Object.entries(namedServices)) keep(key, bySite.get(code));
  const claims = ["garden", "elm"];
  const alias = "7 Customs Lane";
  assert.deepEqual(
    doors
      .filter((d) => d.aliases?.includes(alias))
      .map((d) => d.id)
      .sort(),
    claims.map((k) => anchors[k].id).sort()
  );
  assert.ok(doors[anchors.office.index].refs?.includes("PR-009"));
  const home = doors[anchors.home.index];
  assert.ok(home.refs?.includes("HH-0000006"));
  const people = readFileSync(new URL("../../data/country/people.csv", import.meta.url), "utf8").split(
    /\r?\n/
  );
  assert.ok(
    people.some(
      (r) => r.startsWith("P-016,HH-0000006,Delmira,Tellen,") && r.includes(",Bank teller,BK-002,")
    ),
    "Check the Navaro household and workplace before retelling the walk"
  );
  const walk = capitalWalk();
  assert.equal(walk.status, "accessible", "Review walk assumptions");
  assert.deepEqual([walk.from, walk.to], [anchors.home.id, anchors.bank.id]);
  assert.deepEqual([walk.xy[0], walk.xy.at(-1)], [anchors.home.xy, anchors.bank.xy]);
  const shelter = {
    phases: site.phases,
    outline: site.outline,
    path: site.path,
    pads: site.pads.map(([, kind, status, ring]) => [kind, status, ring]),
  };
  const parks = polygons.filter(([kind]) => kind === "park").map(([, , ring]) => ring);
  return {
    guide: { id, bounds, areas, anchors, alias, claims, walk, shelter },
    fabric: { parks, profiles, lots: buildings.map((b) => b[2]), trees: cityTrees(place, overview) },
  };
}
