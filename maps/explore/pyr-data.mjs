import assert from "node:assert/strict";
import { readAddressPlace } from "./local.mjs";

const id = "ST-0739";
const commune = "XS-030310";
const near = ([x, y], [a, b]) => Math.hypot(x - a, y - b) < 0.01;

function landing(chart, features, halvi, local, village) {
  const decks = local.lines.filter(([kind]) => kind === "jetty");
  assert.equal(decks.length, 1, "Pyr deck");
  const [, name, points] = decks[0];
  const xy = points.slice(0, 2),
    tip = points.slice(-2);
  assert.ok(Math.abs(Math.hypot(tip[0] - xy[0], tip[1] - xy[1]) - 32) < 0.01, "Pyr deck length");

  // Chart trails are smoothed. Follow the actual G2 edges from the village
  // until the shore. Nor has a trail with the same name.
  const trails = features(
    "reference/solmara.gpkg",
    "net_edges",
    "-where",
    "name = 'Ferry landing access'",
    "-t_srs",
    "EPSG:32744"
  ).map((f) => f.geometry.coordinates);
  const trail = [village.xy];
  while (!near(trail.at(-1), xy)) {
    const index = trails.findIndex((edge) => near(edge[0], trail.at(-1)));
    assert.ok(index >= 0, "Pyr landing trail");
    trail.push(...trails.splice(index, 1)[0].slice(1));
  }
  const crossing = chart.roads.find((r) => r.type === "ferry" && r.name === "Pyr Ferry").xy.toReversed();
  assert.ok(near(crossing[0], xy), "Pyr ferry shore");
  for (const season of ["dry", "rain"]) {
    const [, walk, boat] = halvi[season].out;
    assert.equal(walk.kind, "walk");
    assert.equal(boat.line, "FR-02");
    for (const [leg, route] of [
      [walk, trail],
      [boat, crossing],
    ]) {
      assert.ok(
        leg.xy.length === route.length && route.every((point, i) => near(point, leg.xy[i])),
        "Pyr ferry or trail changed in " + season
      );
    }
  }
  return { name, xy, tip };
}

export function readPyr(chart, features, halvi) {
  const members = chart.places.filter((p) => p.communeId === commune);
  const village = members.find((p) => p.id === id);
  assert.equal(members.length, 8, "Pyr settlements");
  assert.equal(village.name, "Pyr Village");
  const sum = (key) => members.reduce((total, p) => total + p[key], 0);
  const [{ properties: p }] = features(
    "reconciled/population/registration/areas.csv",
    "-where",
    "code = '" + commune + "'"
  );
  const island = {
    name: "Pyr",
    places: members.map((p) => p.id).sort(),
    people: sum("residents"),
    households: sum("households"),
    older: sum("older"),
    births: +p.births,
    registeredByOne: +p.registered_by_one,
    missedByOne: +p.missed_by_one,
  };
  assert.equal(island.people, +p.residents);
  assert.equal(island.births, island.registeredByOne + island.missedByOne);

  const local = readAddressPlace(id);
  function entrance(siteId) {
    const site = chart.sites.find((s) => s.id === siteId);
    const door = local.doors.find((d) => d.site === siteId);
    assert.ok(site?.place === id && site.source === "authored" && site.position === "entrance", siteId);
    assert.ok(door && door.id === site.door && near(site.xy, [door.x, door.y]), siteId);
    const { name, label, services, access } = site;
    return { id: siteId, door: door.id, xy: [door.x, door.y], name, label, services, access };
  }
  return {
    id,
    island,
    school: entrance("SC-005"),
    nursing: entrance("HF-012"),
    civil: entrance("PS-008"),
    identity: entrance("ID-004"),
    jetty: landing(chart, features, halvi, local, village),
  };
}
