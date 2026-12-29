// Build the public site from the same checked-in tiles as the offline Atlas.
// Start with an empty directory. No repository crawls or copies of other pages.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { gunzipSync, gzipSync } from "node:zlib";
import { splitChart } from "./progressive.mjs";
import { cacheFiles } from "./cache-build.mjs";
import { townPrint } from "./town-print.mjs";
import { streetParts } from "./street-parts.mjs";
import { proposedCity } from "./urban.mjs";
import { assemble, climateFiles, historyFiles } from "./build.mjs";
import { isSettlementKey } from "./entry.mjs";

function readTileFile(key) {
  const text = readFileSync(new URL("../tiles/" + key + ".js", import.meta.url), "utf8");
  assert.ok(text.startsWith("solmaraTile(") && text.endsWith(");\n"), "Invalid map tile " + key);
  const [id, data, edition] = JSON.parse("[" + text.slice("solmaraTile(".length, -3) + "]");
  assert.equal(id, key);
  assert.match(edition, /^[0-9a-f]{16}$/);
  return { text, data, edition };
}

function* chartFiles(data, edition) {
  const { buildings, doors, capital, villages, dem, grid, overview, versions } = data;
  const { geography, services, addresses, housing, published, g2, p2 } = versions;
  // The island path and ferry distance are shared with an offline itinerary.
  // Keep the geography without publishing household data or the timetable.
  villages.pyr.path.xy = data.halvi.dry.out[1].xy;
  const { line, metres } = data.halvi.dry.out[2];
  villages.pyr.jetty.ferry = { line, metres };
  const { id, bounds, areas, anchors, alias, claims, study, registration } = capital;
  // The public viewer starts with the country chart and refines on demand.
  const vectors = JSON.parse(gunzipSync(Buffer.from(overview, "base64")));
  const streets = {};
  function streetFile(id, payload) {
    const encoded = gzipSync(JSON.stringify(payload)).toString("base64");
    return [
      "maps/street/" + id + ".js",
      'solmaraTile("street-' + id + '","' + encoded + '","street-v1-' + edition + '");\n',
    ];
  }
  const chart = {
    streets,
    versions: { geography, services, addresses, housing, published, g2, p2 },
    buildings,
    doors,
    capital: { id, bounds, areas, anchors, alias, claims, study, registration },
    villages,
  };
  const { places } = vectors;
  const settlements = new Set(places.map((p) => p.id));
  assert.equal(settlements.size, places.length);
  for (const key of ["addresses", ...settlements]) {
    assert.ok(key === "addresses" || isSettlementKey(key));
    const tile = readTileFile(key);
    assert.equal(tile.edition, edition, "Mixed map editions at " + key);
    yield ["maps/tiles/" + key + ".js", tile.text];
    // Small villages remain a single request. A city gets a road skeleton
    // and a sparse directory of inhabited 600 m squares.
    if (key === "addresses" || tile.text.length < 540000) continue;
    const raw = JSON.parse(gunzipSync(Buffer.from(tile.data, "base64")));
    if (!raw.fabric.plan && !raw.fabric.fronts) continue;
    if (key === capital.id) {
      const zones = [];
      const preview = townPrint(raw, zones);
      assert.deepEqual(preview, places.find((p) => p.id === key).print);
      chart.capital.zones = zones.map((z) => (z < 0 ? "." : z)).join("");
    }
    const { base, parts } = streetParts(proposedCity(raw));
    streets[key] = parts.map((p) => p.box);
    yield streetFile(key + "-base", base);
    for (const [i, p] of parts.entries()) yield streetFile(key + "-" + i, p);
  }
  for (const [name, text] of Object.entries(climateFiles())) yield ["maps/climate/" + name + ".js", text];
  for (const [name, text] of Object.entries(historyFiles())) yield ["maps/history/" + name + ".js", text];
  const { starter, detail } = splitChart(vectors, dem, grid);
  Object.assign(chart, starter);
  for (const [name, part] of Object.entries(detail)) {
    const payload = gzipSync(JSON.stringify(part)).toString("base64");
    yield [
      "maps/tiles/detail-" + name + ".js",
      'solmaraTile("detail-' + name + '","' + payload + '","public-v3-' + edition + '");\n',
    ];
  }
  yield [
    "maps/tiles/overview.js",
    'solmaraTile("overview",' + JSON.stringify(chart) + ',"public-v3-' + edition + '");\n',
  ];
}

export function* publicFiles(archive) {
  const { data, edition } = readTileFile("overview");
  const hashes = {};
  for (const [file, src] of chartFiles(data, edition)) {
    hashes[file] = createHash("sha256").update(src).digest("hex").slice(0, 16);
    yield [file, src];
  }
  let download = "";
  if (archive) {
    const file = "data/solmara-qgis.zip";
    const version = createHash("sha256").update(archive).digest("hex").slice(0, 16);
    const size = Math.ceil(archive.length / 1048576);
    download = `<p><a id="qgisDownload" class="cta" href="${file}?v=${version}" download>Download for QGIS · ${size} MiB</a></p>
      <p>Extract the ZIP and open <strong>Solmara Maps.qgz</strong>. Keep the data files beside it.</p>`;
    yield [file, archive];
  }
  const html = assemble('await readTile("overview")', "public", edition);
  yield* cacheFiles(html.replace("<!--qgis-->", download), edition, hashes);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [target, zip, ...extra] = process.argv.slice(2);
  if (!target || extra.length) throw Error("Usage: node maps/explore/public.mjs NEW_DIRECTORY [QGIS_ZIP]");
  const archive = zip ? readFileSync(zip) : undefined;
  mkdirSync(target);
  for (const folder of ["tiles", "street", "climate", "history"])
    mkdirSync(join(target, "maps", folder), { recursive: true });
  if (archive) mkdirSync(join(target, "data"));
  for (const [file, content] of publicFiles(archive))
    writeFileSync(join(target, file), content, { flag: "wx" });
}
