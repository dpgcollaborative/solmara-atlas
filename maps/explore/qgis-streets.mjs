// Stream the same two street layouts as Maps in EPSG:32744 metres.
import assert from "node:assert/strict";
import { once } from "node:events";
import { tile } from "./qgis-tile.mjs";
import { pathToFileURL } from "node:url";
import { gunzipSync } from "node:zlib";
import { isSettlementKey } from "./entry.mjs";
import { parkPlanting } from "./parks.mjs";
import { entrancesByBuilding } from "./settlement.mjs";
import { proposedCity } from "./urban.mjs";

function unpack(payload) {
  return JSON.parse(gunzipSync(Buffer.from(payload, "base64")));
}

export function* streetTiles() {
  const { data, edition } = tile("overview");
  const ids = unpack(data.overview).places.map((p) => p.id);
  assert.equal(new Set(ids).size, ids.length);
  for (const id of ids.sort()) {
    assert.ok(isSettlementKey(id));
    const local = tile(id);
    assert.equal(local.edition, edition, "Mixed map editions at " + id);
    const raw = unpack(local.data);
    assert.equal(raw.id, id);
    yield raw;
  }
}

function polygon(points) {
  const [x, y] = points[0];
  if (x !== points.at(-1)[0] || y !== points.at(-1)[1]) points.push(points[0]);
  return { type: "Polygon", coordinates: [points] };
}

// Park paths are cubic Béziers in absolute metres, unlike the local rings.
function planted(curves) {
  const points = [];
  let [x, y] = curves.at(-1).slice(-2);
  for (const [a, b, c, d, e, f] of curves) {
    if (x === e && y === f && a === x && b === y && c === x && d === y) continue;
    for (let i = 1; i <= 16; i++) {
      const t = i / 16,
        u = 1 - t;
      points.push([
        u ** 3 * x + 3 * u * u * t * a + 3 * u * t * t * c + t ** 3 * e,
        u ** 3 * y + 3 * u * u * t * b + 3 * u * t * t * d + t ** 3 * f,
      ]);
    }
    x = e;
    y = f;
  }
  return polygon(points);
}

export function* streetFeatures(raw) {
  const city = proposedCity(raw);
  const {
    id,
    name: place_name,
    origin: [east, north],
    fabric,
  } = city;
  const place = { place_id: id, place_name };
  function metres(flat) {
    const points = [];
    for (let i = 0; i < flat.length; i += 2) points.push([east + flat[i] / 100, north + flat[i + 1] / 100]);
    return points;
  }
  // Building indices stay fixed across the two layouts. A building may
  // have no door or two doors. Preserve both records in the point layer.
  const buildingKey = (i) => id + ":building:" + i;
  const entrances = entrancesByBuilding(raw.doors);
  for (const [layout, view] of [
    ["registered", raw],
    ["proposed", city],
  ]) {
    for (const [i, [ring, use_type, floors, roof, colour, shape]] of view.buildings.entries()) {
      const door = entrances.get(i)?.v;
      const before = raw.buildings[i][0],
        after = city.buildings[i][0];
      const moved = Number(before.length !== after.length || before.some((v, j) => v !== after[j]));
      yield [
        layout + "_buildings",
        {
          ...place,
          map_id: buildingKey(i),
          door_id: door?.[4] ?? "",
          address: door?.[0] ?? "",
          use_type,
          building_type: fabric.profiles[i][1],
          floors,
          roof,
          colour,
          shape,
          moved,
        },
        polygon(metres(ring)),
      ];
    }
    for (const [i, [address, b, [x, y], site, door_id]] of view.doors.entries()) {
      const [x0, y0] = raw.doors[i][2],
        [u, v] = city.doors[i][2];
      const moved = Number(x0 !== u || y0 !== v);
      yield [
        layout + "_doors",
        { ...place, map_id: buildingKey(b), door_id, address, site_id: site ?? "", moved },
        { type: "Point", coordinates: [east + x / 100, north + y / 100] },
      ];
    }
  }
  for (const [i, [kind, name, line]] of city.lines.entries()) {
    // Two clipped West Coast Road fragments collapse to a point at tile precision.
    if (line.every((value, j) => value === line[j % 2])) continue;
    const layout = i < raw.lines.length ? "registered" : "proposed";
    yield [
      "streets",
      { ...place, map_id: id + ":street:" + i, kind, name, layout },
      { type: "LineString", coordinates: metres(line) },
    ];
  }
  for (const [i, [kind, ring]] of (fabric.design?.gardens ?? fabric.gardens).entries())
    yield ["gardens", { ...place, map_id: id + ":garden:" + i, kind }, polygon(metres(ring))];
  for (const [i, [x, y, radius_m, kind = ""]] of fabric.trees.entries())
    yield [
      "trees",
      { ...place, map_id: id + ":tree:" + i, radius_m, kind },
      { type: "Point", coordinates: [x, y] },
    ];
  for (const [i, { lawn, beds }] of parkPlanting(city).entries()) {
    const map_id = id + ":park:" + i;
    yield ["parks", { ...place, map_id, kind: "lawn" }, planted(lawn)];
    for (const [j, bed] of beds.entries())
      yield ["parks", { ...place, map_id: map_id + ":bed:" + j, kind: "bed" }, planted(bed)];
  }
  for (const [i, ring] of (fabric.design?.lawns ?? []).entries())
    yield ["parks", { ...place, map_id: id + ":grass:" + i, kind: "grass" }, polygon(metres(ring))];
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  for (const raw of streetTiles())
    for (const feature of streetFeatures(raw))
      if (!process.stdout.write(JSON.stringify(feature) + "\n")) await once(process.stdout, "drain");
}
