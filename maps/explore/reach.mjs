import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";

const runs = [
  ["dry", "official"],
  ["rainy", "official"],
  ["rainy", "plus15"],
];
const limits = [15, 30, 60, 120];

// Seed the actual travel stops. The registered site and its A4 entrance can
// both differ from the journey endpoint. Two Navaro hospitals share a stop.
function destinations(features, stops) {
  const points = new Map(stops.map((s) => [s.properties.id, s]));
  const groups = new Map();
  for (const { properties: site } of features(
    "reconciled/directory/sites.csv",
    "-where",
    "service = 'hospitals'"
  )) {
    const id = site.stop_id;
    const proxy = site.position === "centre";
    assert.equal(id, proxy ? site.place_id : site.site_id);
    if (!groups.has(id)) {
      const { properties, geometry } = points.get(id);
      groups.set(id, { node: properties.node_id, xy: geometry.coordinates, proxy, sites: [] });
    }
    const group = groups.get(id);
    assert.equal(group.proxy, proxy);
    group.sites.push(site.site_id);
  }
  return [...groups.values()];
}

// G2 has 1,280 bidirectional edges. Relaxing the complete list until stable
// keeps all candidate destinations in play when the proxy penalty changes.
function nearest(edges, stops, season, scenario) {
  const cost = season + "_mixed_min";
  for (const { properties: p } of edges) {
    const t = p[cost];
    assert.ok(t === null || (Number.isFinite(t) && t >= 0), "Invalid mixed minutes on " + p.id);
  }
  const times = new Map();
  function offer(node, minutes) {
    if (minutes >= (times.get(node) ?? Infinity)) return false;
    times.set(node, minutes);
    return true;
  }
  for (const { node, proxy } of stops) offer(node, proxy && scenario === "plus15" ? 15 : 0);
  let changed = true;
  while (changed) {
    changed = false;
    for (const { properties: p } of edges) {
      if (p[cost] == null) continue;
      const a = p.from_node;
      const b = p.to_node;
      if (offer(a, (times.get(b) ?? Infinity) + p[cost])) changed = true;
      if (offer(b, (times.get(a) ?? Infinity) + p[cost])) changed = true;
    }
  }
  return times;
}

function checkCounts(features, totals) {
  for (const { properties: row } of features(
    "reconciled/directory/access/places.csv",
    "-where",
    "service = 'hospitals'"
  )) {
    const run = runs.findIndex(([season, scenario]) => row.season === season && row.case === scenario);
    if (run < 0) continue;
    const key = row.place_id + "/" + run;
    const expected = [+row.residents, +row.unreachable, ...limits.map((t) => +row["within" + t])];
    assert.deepEqual(totals.get(key), expected, "P2 hospital access mismatch for " + key);
    totals.delete(key);
  }
  assert.equal(totals.size, 0, "Missing P2 hospital access totals");
}

function entrances(features, roads) {
  const file = new URL("../../data/reference/walks/effective.csv.gz", import.meta.url);
  const csv = gunzipSync(readFileSync(file)).toString("utf8").trimEnd();
  // This G2 table contains only unquoted codes and numbers. Use its walk to
  // the public edge, never its hospital columns from the earlier inventory.
  assert.ok(!csv.includes('"'), "Unexpected quoted G2 walk field");
  const lines = csv.split(/\r?\n/);
  const fields = lines[0].split(",");
  const column = (name) => {
    const index = fields.indexOf(name);
    assert.ok(index >= 0, "Missing G2 walk column " + name);
    return index;
  };
  const id = column("door_id");
  const place = column("place_id");
  const edge = column("edge_id");
  const residents = column("residents");
  const fraction = column("fraction");
  const walk = runs.map(([season]) => column(season + "_walk_min"));
  const doors = new Map();
  const totals = new Map();
  for (let i = 1; i < lines.length; i++) {
    const row = lines[i].split(",");
    const n = +row[residents];
    if (!n) continue;
    const f = +row[fraction];
    const road = roads.get(row[edge]);
    assert.ok(road && f >= 0 && f <= 1, "Invalid walk connection");
    const minutes = road.times.map(([a, b, cost], run) => {
      const key = row[place] + "/" + run;
      if (!totals.has(key)) totals.set(key, [0, 0, 0, 0, 0, 0]);
      const counts = totals.get(key);
      counts[0] += n;
      if (a == null || b == null || cost == null) {
        counts[1] += n;
        return null;
      }
      const t = +row[walk[run]] + Math.min(a + f * cost, b + (1 - f) * cost);
      for (let j = 0; j < limits.length; j++) if (t <= limits[j]) counts[j + 2] += n;
      return t;
    });
    doors.set(row[id], minutes);
  }
  assert.equal(doors.size, 251817, "Unexpected occupied G2 entrance count");
  checkCounts(features, totals);
  return doors;
}

export function hospitalReach(features) {
  const layer = (name) => features("reference/solmara.gpkg", name, "-t_srs", "EPSG:32744");
  const stops = destinations(features, layer("net_stops"));
  const edges = layer("net_edges");
  const best = runs.map(([season, scenario]) => nearest(edges, stops, season, scenario));
  const roads = new Map();
  for (const { properties: p, geometry } of edges) {
    // Both ferries participate in routing, but nobody joins mid-sailing.
    if (p.ferry_id) continue;
    const times = runs.map(([season], i) => [
      best[i].get(p.from_node) ?? null,
      best[i].get(p.to_node) ?? null,
      p[season + "_mixed_min"],
    ]);
    roads.set(p.id, { xy: geometry.coordinates, times });
  }
  return {
    roads: [...roads.values()],
    stops: stops.map(({ xy, proxy, sites }) => ({ xy, proxy, sites })),
    doors: entrances(features, roads),
  };
}
