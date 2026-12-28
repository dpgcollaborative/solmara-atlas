import assert from "node:assert/strict";
import query from "../../data/journey-costs/r1/query.cjs";
import { readAddressPlace } from "./local.mjs";

const id = "ST-0901";
const distance = ([x, y], [u, v]) => Math.hypot(u - x, v - y);
const length = (xy) => xy.slice(1).reduce((sum, p, i) => sum + distance(xy[i], p), 0);

function schoolWalk(local, centre, door) {
  // The school joins the first straight trail segment just short of its
  // northern junction. Stop at that contact, not at the junction.
  const trail = local.lines.find(
    ([kind, name, coords]) => kind === "trail" && name === "Fenyr trail" && distance(centre, coords) < 0.01
  );
  assert.equal(trail?.[2].length, 4, "Review the centre segment of Fenyr trail");
  const end = trail[2].slice(2);
  const approach = [];
  for (let i = door.tail; i != null; ) {
    const [x, y, next] = local.nodes[i];
    approach.push([x, y]);
    assert.ok(approach.length <= local.nodes.length, "Cycle in school walk");
    i = next;
  }
  const contact = approach.at(-1);
  const t = distance(centre, contact) / distance(centre, end);
  assert.ok(
    t <= 1 &&
      distance(
        contact,
        centre.map((v, i) => v + t * (end[i] - v))
      ) < 0.02,
    "School walk misses Fenyr trail"
  );
  assert.deepEqual(door.path, [door.x, door.y, door.gx, door.gy]);
  const xy = [...approach.reverse(), [door.gx, door.gy], [door.x, door.y]];
  assert.ok(Math.abs(length(xy) - door.distance) < 0.02, "School approach length changed");
  xy.unshift(centre);
  return { xy, metres: length(xy) };
}

// R1's first ride study starts at the settlement on Tuesday at 05:30.
// The nearest scheduled stop here has a usable bus in both seasons. No
// boarding, waiting or ride time is included in the walking minutes.
function pickup(centre) {
  const { engine, study, table } = query.make();
  assert.equal(table.edition, "2026.8-R1");
  const start = study.network.places[id];
  const options = { place: id, to: "LC-010302-04", profile: "walk", day: 2, departure: "05:30" };
  const time = engine.secs(options.departure);
  function walk(weather) {
    const o = engine.clean({ ...options, weather });
    const net = engine.schedule(o);
    const [stop, walk] =
      [...engine.walks(net, start, o.walkLimit * 60)]
        .filter(([node]) => net.calls.has(node))
        .sort((a, b) => a[1].t - b[1].t)[0] ?? [];
    const call = net.calls
      .get(stop)
      ?.find(
        (c) =>
          c.line.mode === "bus" &&
          c.runs.some((run) => run.depart >= time + walk.t + 240 && run.depart < 86400)
      );
    assert.equal(call?.line.id, "B04", "Review first pickup from Fenyr");
    const route = engine.regional(net, o, start, stop, time);
    const [leg] = route.legs;
    assert.equal(route.status, "unknown");
    assert.equal(route.legs.length, 1);
    assert.equal(leg.mode, "walk");
    assert.equal(leg.to, "Edva turn · B04/20");
    assert.ok(distance(leg.xy[0], centre) < 0.01 && Math.abs(leg.seconds - walk.t) < 0.01);
    return {
      xy: leg.xy,
      metres: leg.metres,
      label: leg.to,
      line: call.line.id,
      status: route.status,
      minutes: leg.seconds / 60,
    };
  }
  const { minutes: dry, ...route } = walk("dry");
  const { minutes: rain, ...wet } = walk("rain");
  assert.deepEqual(route, wet, "Rain changes the pickup route");
  const { profile, day, departure } = options;
  return { ...route, dry, rain, profile, day, departure, edition: table.edition };
}

export function readFenyr(chart, features) {
  const { name, xy, elevation, residents, households, district, province } = chart.places.find(
    (p) => p.id === id
  );
  const local = readAddressPlace(id);
  const rows = features("reconciled/directory/combined.csv", "-where", "place_id = 'ST-0901'");
  function service(key) {
    const site = chart.sites.find((s) => s.id === key && s.place === id);
    const { power, water, mobile, door_id, host_building_id } = rows.find(
      (r) => r.properties.site_id === key
    ).properties;
    assert.equal(site.door, door_id || null, site.name + " door differs from the directory");
    return { ...site, power, water, mobile, building: host_building_id || null };
  }
  const nursing = service("HF-055");
  assert.ok(
    nursing.position === "point" && !nursing.door && !nursing.building,
    "Review nursing station location"
  );
  const school = service("SC-010");
  const door = local.doors.find((d) => d.id === school.door && d.site === school.id);
  assert.ok(
    door && school.position === "entrance" && distance(school.xy, [door.x, door.y]) < 0.02,
    "Check school entrance"
  );
  assert.equal(local.buildings[door.b][0], school.building);

  // checkInputs verifies the directory and demand file against the selected P2 manifest.
  const file = "reconciled/population/schools/places.csv";
  const [{ properties: p }] = features(file, "-where", "place_id = 'ST-0901'");
  assert.equal(p.name, name);
  Object.assign(school, {
    xy: [door.x, door.y],
    gate: [door.gx, door.gy],
    age6_11: +p.age6_11,
    demand: +p.primary_demand,
    secondary: +p.secondary_offerings,
  });
  const landmarks = local.stops.map(([name, x, y]) => ({ name, xy: [x, y] }));
  return {
    id,
    name,
    xy,
    elevation,
    residents,
    households,
    district,
    province,
    school,
    nursing,
    landmarks,
    path: schoolWalk(local, xy, door),
    pickup: pickup(xy),
  };
}
