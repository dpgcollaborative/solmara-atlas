import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { pathToFileURL } from "node:url";
import { readOverview, checkInputs, relief } from "./atlas.mjs";
import { readLocal } from "./local.mjs";
import { readNela } from "./nela.mjs";
import { normalize, entrance } from "./core.mjs";

const source = (name) => readFileSync(new URL(name, import.meta.url), "utf8");
const pack = (data) => gzipSync(Buffer.isBuffer(data) ? data : JSON.stringify(data)).toString("base64");

export async function collect() {
  const versions = checkInputs();
  const { readHalvi } = await import("./halvi.mjs");
  const overview = readOverview();
  const { grid, ...dem } = relief();
  const halvi = readHalvi(),
    nela = readNela();
  const chunks = {},
    addresses = [],
    known = new Map(),
    wanted = new Set(overview.sites.map((s) => s.door).filter(Boolean));
  const places = new Map(overview.places.map((p) => [p.id, p]));
  let buildings = 0,
    doors = 0;
  for (const local of readLocal()) {
    const { id, bounds } = local;
    const place = places.get(id);
    assert.ok(place && !place.bounds, "Missing or duplicate district " + id);
    place.bounds = bounds;
    buildings += local.buildings.length;
    chunks[id] = pack(local);
    // Keep the address index separate from the district geometry on slow devices.
    const labels = local.doors.map((d) => {
      if (wanted.has(d[4])) known.set(d[4], entrance(local, d));
      doors++;
      return d[0];
    });
    addresses.push([id, normalize(place.name), labels]);
  }
  assert.equal(places.size, Object.keys(chunks).length);
  for (const s of overview.sites) {
    assert.ok(places.has(s.place), s.id);
    if (s.door && known.has(s.door)) s.xy = known.get(s.door);
    else assert.ok(!s.door, "Unknown A4 door " + s.door);
  }
  assert.deepEqual(overview.sites.find((s) => s.id === "HF-002").xy, nela.sites["HF-002"].xy);
  const [x, y] = overview.sites.find((s) => s.id === "BK-006").xy;
  assert.ok(Math.hypot(x - halvi.anchors.bank[0], y - halvi.anchors.bank[1]) < 0.1);
  return JSON.stringify({
    versions,
    buildings,
    doors,
    halvi,
    nela,
    dem,
    grid: pack(Buffer.from(grid.buffer)),
    overview: pack(overview),
    addresses: pack(addresses),
    chunks,
  }).replaceAll("<", "\\u003c");
}

export function assemble(data) {
  const css = source("../../assets/vendor/leaflet.css").replace(/url\([^)]+\)/g, "none");
  const leaflet = source("../../assets/vendor/leaflet.js").split("//# sourceMappingURL")[0];
  const credits = ["LICENSE", "licenses/Leaflet-BSD-2-Clause.txt", "licenses/Azgaar-MIT.txt"]
    .map((f) => source("../../" + f))
    .join("\n\n")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;");
  const app = ["core.mjs", "draw.js", "ui.js"].map((f) => source(f).replace(/^export /gm, "")).join("\n");
  return source("shell.html")
    .replace("/*style*/", () => css + "\n" + source("screen.css"))
    .replace("<!--licenses-->", () => credits)
    .replace("/*leaflet*/", () => leaflet)
    .replace("/*data*/", () => data)
    .replace("/*viewer*/", () => app);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const file = process.argv[2];
  if (!file?.endsWith(".html")) throw Error("Supply a new output file ending in .html");
  writeFileSync(file, assemble(await collect()), { flag: "wx" });
  console.log("Created " + file);
}
