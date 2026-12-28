// Build the public site from the same checked-in tiles as the offline Atlas.
// Start with an empty directory. No repository crawls or copies of other pages.
import assert from "node:assert/strict";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { gunzipSync, gzipSync } from "node:zlib";
import { encodeLines } from "./chart-lines.mjs";
import { assemble } from "./build.mjs";
import { isSettlementKey } from "./entry.mjs";

function readTileFile(key) {
  const text = readFileSync(new URL("../tiles/" + key + ".js", import.meta.url), "utf8");
  assert.ok(text.startsWith("solmaraTile(") && text.endsWith(");\n"), "Invalid map tile " + key);
  const [id, data, edition] = JSON.parse("[" + text.slice("solmaraTile(".length, -3) + "]");
  assert.equal(id, key);
  assert.match(edition, /^[0-9a-f]{16}$/);
  return { text, data, edition };
}

export function* publicFiles() {
  const { data, edition } = readTileFile("overview");
  const { buildings, doors, capital, villages, dem, grid, overview, versions } = data;
  const { geography, services, addresses, housing, published, g2, p2 } = versions;
  // The island path and ferry distance are shared with an offline itinerary.
  // Keep the geography without publishing household data or the timetable.
  villages.pyr.path.xy = data.halvi.dry.out[1].xy;
  const { line, metres } = data.halvi.dry.out[2];
  villages.pyr.jetty.ferry = { line, metres };
  const { id, bounds, areas, anchors, alias, claims, study, registration } = capital;
  // Keep the offline chart readable by the spatial tools. Compress only the
  // public transport format, losslessly, including the regional road graph.
  const vectors = JSON.parse(gunzipSync(Buffer.from(overview, "base64")));
  const chart = {
    versions: { geography, services, addresses, housing, published, g2, p2 },
    buildings,
    doors,
    capital: { id, bounds, areas, anchors, alias, claims, study, registration },
    villages,
    dem,
    grid,
    overview: gzipSync(JSON.stringify(encodeLines(vectors))).toString("base64"),
  };
  const { places } = vectors;
  const settlements = new Set(places.map((p) => p.id));
  assert.equal(settlements.size, places.length);
  for (const key of ["addresses", ...settlements]) {
    assert.ok(key === "addresses" || isSettlementKey(key));
    const tile = readTileFile(key);
    assert.equal(tile.edition, edition, "Mixed map editions at " + key);
    yield ["maps/tiles/" + key + ".js", tile.text];
  }
  yield [
    "maps/tiles/overview.js",
    'solmaraTile("overview",' + JSON.stringify(chart) + ',"public-' + edition + '");\n',
  ];
  yield ["index.html", assemble('await readTile("overview")', "public", edition)];
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [target, ...extra] = process.argv.slice(2);
  if (!target || extra.length) throw Error("Usage: node maps/explore/public.mjs NEW_DIRECTORY");
  mkdirSync(target);
  mkdirSync(join(target, "maps/tiles"), { recursive: true });
  for (const [file, content] of publicFiles()) writeFileSync(join(target, file), content, { flag: "wx" });
}
