import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";

const source = new URL("../../data/reference/addresses/", import.meta.url);
const streets = new Set(["road", "lane", "path", "trail", "link", "jetty"]);

// The offline atlas wraps its data in script callbacks. Read only their JSON.
function payload(file, callback) {
  const text = readFileSync(new URL(file, source), "utf8").trimEnd();
  const marker = `window.${callback}(`;
  const start = text.indexOf(marker);
  if (start < 0 || !text.endsWith(");")) throw Error(`Invalid address file ${file}`);
  return JSON.parse(`[${text.slice(start + marker.length, -2)}]`);
}

export function readAddressPlace(id) {
  const [key, body] = payload(`places/${id}.js`, "inflatePlace");
  const data = JSON.parse(gunzipSync(Buffer.from(body, "base64")));
  if (key !== id || data.id !== id) throw Error(`Unexpected address chunk at ${id}`);
  return data;
}

// EPSG:32744 metres for the origin and bounds. Paths and rings store alternating
// east/north centimetres from that origin, retaining A4's published precision.
export function* readLocal() {
  const [index] = payload("index.js", "addressIndex");
  for (const { id, name, x, y, version, housing } of index) {
    if (version !== "2026.8-A4" || housing !== "2026.8-H3") throw Error(`Unexpected edition at ${id}`);
    const data = readAddressPlace(id);

    const origin = [x, y];
    const bounds = [x, y, x, y];
    function offset(value, i) {
      const axis = i % 2;
      bounds[axis] = Math.min(bounds[axis], value);
      bounds[axis + 2] = Math.max(bounds[axis + 2], value);
      return Math.round((value - origin[axis]) * 100);
    }

    const lines = data.lines
      .filter(([kind]) => streets.has(kind))
      .map(([kind, label, coords]) => [kind, label ?? "", coords.map(offset)]);
    const buildings = data.buildings.map(([, ring, , use, floors, material, , , profile]) => [
      ring.map(offset),
      use,
      floors,
      material,
      profile[4],
      profile[1],
    ]);
    // Doors lead through a gate, then share the rest of the walk with neighbours.
    // Follow tail to next until null, including index zero. Site can be null even
    // for a hosted service, so retain the door ID for directory joins.
    const nodes = data.nodes.map(([east, north, next]) => [offset(east, 0), offset(north, 1), next]);
    const doors = data.doors.map(({ label, b, path, site, id, tail }) => [
      label,
      b,
      path.map(offset),
      site ?? null,
      id,
      tail,
    ]);
    yield { id, name, origin, bounds, lines, buildings, doors, nodes };
  }
}
