import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { join } from "node:path";
import { isSettlementKey } from "./entry.mjs";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { pathToFileURL } from "node:url";
import { townPrint, readTownPrint } from "./town-print.mjs";
import { fieldSites } from "./field-sites.mjs";
import { streetWindow } from "./street-parts.mjs";
import { restoreHeights } from "./progressive.mjs";
import { decodeLines } from "./chart-lines.mjs";
import { roadKey, streetBends } from "./arterials.mjs";
import { readOverview, checkInputs, relief, features, landCover, peaks } from "./atlas.mjs";
import { hospitalReach } from "./reach.mjs";
import { timeBand } from "./thematic.mjs";
import { partitionBlocks } from "./regions.mjs";
import { readItineraries, bedAnchor } from "./itinerary.mjs";
import { readLocal } from "./local.mjs";
import { readCapital, readRegistration } from "./capital-data.mjs";
import { mobilityDigest } from "./capital-walk.mjs";
import { readUrban } from "./urban-source.mjs";
import { readNela } from "./nela.mjs";
import { normalize, entrance } from "./core.mjs";

const source = (name) => readFileSync(new URL(name, import.meta.url), "utf8");
const pack = (data) => gzipSync(Buffer.isBuffer(data) ? data : JSON.stringify(data)).toString("base64");

export async function collect({ streetInputs = false } = {}) {
  const { addStreetDesign } = await import("./street-source.mjs");
  const versions = checkInputs();
  // Settlement geometry also uses the offline journey engine through the village terrain helpers.
  const { publicStreets, centralBlock, settlementTiles } = await import("./settlement-data.mjs");
  const { readHalvi } = await import("./halvi.mjs");
  const { readVillages, villageTile } = await import("./village-data.mjs");
  const overview = readOverview();
  const { guide: capital, fabric } = readCapital(overview);
  fabric.plan = readUrban(overview, capital, versions, fabric.trees);
  capital.study = fabric.plan.stats;
  capital.registration = readRegistration(features, overview, capital.id);
  versions.m2 = mobilityDigest;
  const { roads, stops, doors: times } = hospitalReach(features);
  overview.reach = { roads, stops };
  const { grid, ...dem } = relief();
  const halvi = readHalvi(),
    nela = readNela();
  const villages = {
    ...readVillages(overview, features, halvi, { ...dem, grid }),
    ...readItineraries(overview),
  };
  const fabricFor = settlementTiles(overview, { ...dem, grid });
  const villageIds = new Map(Object.entries(villages).map(([k, v]) => [v.id, k]));
  const chunks = {},
    addresses = [],
    known = new Map(),
    wanted = new Set(overview.sites.map((s) => s.door).filter(Boolean));
  const places = new Map(overview.places.map((p) => [p.id, p]));
  const footprints = new Map();
  const displayRoads = publicStreets(overview.roads);
  const bends = streetBends(displayRoads);
  let buildings = 0,
    doors = 0;
  for (const local of readLocal()) {
    const { id, bounds } = local;
    if (!streetInputs) bends.add(local);
    const place = places.get(id);
    assert.ok(place && !place.bounds, "Missing or duplicate district " + id);
    place.bounds = bounds;
    buildings += local.buildings.length;
    // Each address retains only its travel bands. The coarser settlement
    // footprint needs no demographics, street names or household identifiers.
    const occupied = [];
    local.bands = local.doors.map((d) => {
      const minutes = times.get(d[4]);
      if (!minutes) return null;
      occupied.push(entrance(local, d));
      times.delete(d[4]);
      return minutes.map(timeBand);
    });
    footprints.set(id, occupied);
    if (id === capital.id) {
      assert.equal(
        place.residents,
        capital.areas.reduce((n, a) => n + a.people, 0)
      );
      assert.equal(
        place.households,
        capital.areas.reduce((n, a) => n + a.homes, 0)
      );
      assert.equal(fabric.profiles.length, local.buildings.length);
      for (const a of Object.values(capital.anchors)) {
        const d = local.doors[a.index];
        assert.equal(d[4], a.id);
        assert.deepEqual(entrance(local, d), a.xy);
        if (a.site) assert.equal(overview.sites.find((s) => s.id === a.site && s.place === id)?.door, a.id);
      }
      // Like eaves, lot vertices are centimetres from the same A4 origin.
      local.fabric = {
        ...fabric,
        lots: fabric.lots.map((ring) => ring.map((v, i) => Math.round(100 * (v - local.origin[i % 2])))),
      };
    }
    const key = villageIds.get(id);
    if (key === "fenyr" || key === "pyr") local.fabric = villageTile(local, overview, key);
    else if (id !== capital.id) local.fabric = fabricFor(local, key);
    if (local.fabric.style) place.street = centralBlock(local);
    if (key === "odrena") {
      const stop = villages.odrena.stops[0];
      stop.pins[0].xy = bedAnchor(local, stop.xy);
    }
    if (!streetInputs) {
      addStreetDesign(local, place);
      place.print = townPrint(local);
    }
    chunks[id] = pack(local);
    // Keep the address index separate from the district geometry on slow devices.
    const labels = local.doors.map((d) => {
      if (wanted.has(d[4])) known.set(d[4], entrance(local, d));
      doors++;
      return d[0];
    });
    addresses.push([id, normalize(place.name), labels]);
  }
  // Match the A4 address export. The 79 regional private spurs remain
  // inputs to routing and design checks. Street access is drawn once,
  // using the current door, gate and shared walk.
  overview.roads = displayRoads;
  if (!streetInputs) overview.streetBends = bends.result();
  overview.cover = landCover();
  overview.peaks = peaks();
  for (const [id, cells] of partitionBlocks(footprints)) places.get(id).blocks = cells;
  assert.equal(times.size, 0, "Missing A4 entrance for a hospital walk");
  assert.equal(places.size, Object.keys(chunks).length);
  for (const s of overview.sites) {
    assert.ok(places.has(s.place), s.id);
    if (s.door && known.has(s.door)) s.xy = known.get(s.door);
    else assert.ok(!s.door, "Unknown A4 door " + s.door);
  }
  assert.deepEqual(overview.sites.find((s) => s.id === "HF-002").xy, nela.sites["HF-002"].xy);
  const [x, y] = overview.sites.find((s) => s.id === "BK-006").xy;
  assert.ok(Math.hypot(x - halvi.anchors.bank[0], y - halvi.anchors.bank[1]) < 0.1);
  overview.meadows = streetInputs ? [] : fieldSites(overview, dem, grid);
  return JSON.stringify({
    versions,
    buildings,
    doors,
    halvi,
    nela,
    capital,
    villages,
    dem,
    grid: pack(Buffer.from(grid.buffer)),
    overview: pack(overview),
    addresses: pack(addresses),
    chunks,
  }).replaceAll("<", "\\u003c");
}

export function climateFiles() {
  const tiles = {};
  for (const name of ["history", "projection", "coast", "storm"]) {
    tiles[name] = source("../climate/" + name + ".js");
    assert.ok(tiles[name].startsWith('solmaraTile("climate-' + name + '","'));
    assert.ok(tiles[name].trimEnd().endsWith('","climate-v1");'));
  }
  return tiles;
}

export function historyFiles() {
  const tiles = {};
  const keys = ["timeline"];
  for (let i = 1; i <= 4; i++) for (let j = 1; j <= 3; j++) keys.push("sites-0" + i + "0" + j);
  for (const name of keys) {
    const text = source("../history/" + name + ".js");
    assert.ok(
      text.startsWith('solmaraTile("history-' + name + '","') && text.trimEnd().endsWith('","history-v1");')
    );
    tiles[name] = text;
  }
  return tiles;
}

export function assemble(data, scope = "portable", edition = "embedded") {
  const css = source("../../assets/vendor/leaflet.css").replace(/url\([^)]+\)/g, "none");
  const leaflet = source("../../assets/vendor/leaflet.js").split("//# sourceMappingURL")[0];
  const credits = ["LICENSE", "licenses/Leaflet-BSD-2-Clause.txt", "licenses/Azgaar-MIT.txt"]
    .map((f) => source("../../" + f))
    .join("\n\n")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;");
  const app = [
    "climate.mjs",
    "history.mjs",
    "core.mjs",
    "capital.mjs",
    "urban.mjs",
    "village.mjs",
    "settlement.mjs",
    "rooftops.mjs",
    "urban-architecture.mjs",
    "thematic.mjs",
    "landscape.mjs",
    "street-loader.js",
    "refine.js",
    "draw.js",
    "landscape-draw.js",
    "thematic-draw.js",
    "thematic-panel.js",
    "climate.js",
    "history-ui.js",
    "capital-panel.js",
    "capital-draw.js",
    "village-landscape.js",
    "fields-draw.js",
    "quays-draw.js",
    "street-life-draw.js",
    "rooftops-draw.js",
    "slope-draw.js",
    "settlement-draw.js",
    "parks.mjs",
    "parks-draw.js",
    "capital-blocks.js",
    "urban-draw.js",
    "urban-panel.js",
    "village-draw.js",
    "village-profile.js",
    "village-panel.js",
    "postcards.js",
    "town-panel.js",
    ...(scope === "public" ? [] : ["capital-exercises.mjs", "demos.js"]),
    "ui.js",
  ]
    .map((f) =>
      source(f)
        .replace('import { climateState } from "./climate.mjs";', "")
        .replace('import { historyYear } from "./history.mjs";', "")
        .replace(/^export /gm, "")
    )
    .join("\n");
  // The public template omits the directory and all case descriptions.
  return source("shell.html")
    .replace(/^[ \t]*<!--(public|offline)-->\n([\s\S]*?)^[ \t]*<!--\/\1-->\n/gm, (_, name, body) =>
      (scope === "public") === (name === "public") ? body : ""
    )
    .replace(
      "<!--share-->",
      scope === "portable"
        ? "Send the HTML file along with a saved link when changing devices."
        : "For offline presentations, share the complete extracted folder. Open index.html and append the saved fragment on the other device."
    )
    .replace(
      "/*style*/",
      () =>
        css +
        "\n" +
        source("screen.css") +
        source("climate.css") +
        source("timeline.css") +
        "\n" +
        source("capital.css") +
        "\n" +
        source("village.css") +
        "\n" +
        source("village-profile.css") +
        (scope === "public" ? "\n" + source("public.css") : "")
    )
    .replace("<!--licenses-->", () => credits)
    .replace("/*leaflet*/", () => leaflet)
    .replace("/*entry*/", () =>
      scope === "public" ? isSettlementKey.toString() : source("entry.mjs").replace(/^export /gm, "")
    )
    .replace("MAP_SCOPE", () => JSON.stringify(scope))
    .replace("MAP_EDITION", () => JSON.stringify(edition))
    .replace("CLIMATE_PAYLOAD", () =>
      scope === "portable"
        ? JSON.stringify(
            Object.fromEntries(
              Object.values(climateFiles()).map((text) =>
                JSON.parse("[" + text.trim().slice(12, -2) + "]").slice(0, 2)
              )
            )
          )
        : "null"
    )
    .replace("HISTORY_PAYLOAD", () =>
      scope === "portable"
        ? JSON.stringify(
            Object.fromEntries(
              Object.values(historyFiles()).map((text) =>
                JSON.parse("[" + text.trim().slice(12, -2) + "]").slice(0, 2)
              )
            )
          )
        : "null"
    )
    .replace("MAP_PAYLOAD", () => data)
    .replace("/*viewer*/", () =>
      [
        roadKey.toString(),
        streetWindow.toString(),
        readTownPrint.toString(),
        decodeLines.toString(),
        restoreHeights.toString(),
        app,
      ].join("\n")
    );
}

// This display-only copy keeps the sealed directory intact. The compact demo
// carries the workshop but not the national journey database beside that file.
export function coveragePage(sourceHtml) {
  const door = '<a href="journeys/index.html">Door journeys ↗</a>';
  const cases = 'href="cases/index.html"';
  if ([door, cases].some((token) => sourceHtml.split(token).length !== 2))
    throw Error("Check service coverage links before building");
  return sourceHtml
    .replace(door, "")
    .replace(cases, 'href="../journeys/index.html"')
    .replace("Fictional country &nbsp; · &nbsp; ", "")
    .replace("Solmara is a fictional country. The January", "The January");
}

// Publish into a fresh directory so an interrupted build cannot mix releases.
export function writeSite(target, packed, scope = "site", portal) {
  if (!["site", "full"].includes(scope)) throw Error("Invalid site scope");
  const { chunks, addresses, ...overview } = JSON.parse(packed);
  if (!Object.keys(chunks).every(isSettlementKey)) throw Error("Invalid settlement identifier");
  const edition = createHash("sha256").update(packed).digest("hex").slice(0, 16);
  const html = assemble('await readTile("overview")', scope, edition);
  const coverage = coveragePage(portal ?? source("../../data/reconciled/index.html"));
  mkdirSync(target);
  const tiles = join(target, "maps/tiles");
  mkdirSync(tiles, { recursive: true });
  mkdirSync(join(target, "maps/history"));
  for (const [name, text] of Object.entries(historyFiles()))
    writeFileSync(join(target, "maps/history", name + ".js"), text, { flag: "wx" });
  mkdirSync(join(target, "maps/climate"));
  for (const [name, text] of Object.entries(climateFiles()))
    writeFileSync(join(target, "maps/climate", name + ".js"), text, { flag: "wx" });
  writeFileSync(join(target, "maps/coverage.html"), coverage, { flag: "wx" });
  for (const [id, value] of Object.entries({ overview, addresses, ...chunks })) {
    const content = [id, value, edition].map((x) => JSON.stringify(x)).join(",");
    writeFileSync(join(tiles, id + ".js"), "solmaraTile(" + content + ");\n", { flag: "wx" });
  }
  writeFileSync(join(target, "index.html"), html, { flag: "wx" });
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [file, target, scope, ...rest] = process.argv.slice(2);
  if (file === "--street-inputs" && target && !scope && !rest.length) {
    writeSite(target, await collect({ streetInputs: true }));
    console.log("Created street inputs in " + join(target, "maps/tiles"));
  } else if (file === "--site" && target && (!scope || scope === "--full") && !rest.length) {
    writeSite(target, await collect(), scope === "--full" ? "full" : "site");
    console.log("Created " + join(target, "index.html"));
  } else if (file?.endsWith(".html") && !target) {
    writeFileSync(file, assemble(await collect()), { flag: "wx" });
    console.log("Created " + file);
  } else
    throw Error(
      "Supply a new .html file or --site <new directory> [--full] or --street-inputs <new directory>"
    );
}
