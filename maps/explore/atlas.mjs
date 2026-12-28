import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
import { readRegions } from "./regions.mjs";
import { mobilityDigest } from "./capital-walk.mjs";

const file = (name) => fileURLToPath(new URL("../../data/" + name, import.meta.url));
const json = (name) => JSON.parse(readFileSync(file(name), "utf8"));
const hash = (name) =>
  createHash("sha256")
    .update(readFileSync(file(name)))
    .digest("hex");

// Check the selected manifests and all read inputs before importing the solver.
function verify(root, expected, use) {
  const sums = root + "/SHA256SUMS";
  assert.equal(hash(sums), expected, sums + " differs from the release");
  const checked = new Set();
  for (const row of readFileSync(file(sums), "utf8").trim().split(/\r?\n/)) {
    const [sha, name] = row.split("  ");
    if (use(name)) {
      assert.equal(hash(root + "/" + name), sha, "Changed " + root + "/" + name);
      checked.add(name);
    }
  }
  return checked;
}

// P2 keeps the original published values alongside the four files that local
// geography superseded. Match by content, never by file timestamp.
export function publishedSources() {
  const sources = new Map();
  for (const [path, expected] of Object.entries(json("reconciled/published/published.json").files)) {
    const current = path.slice("data/".length);
    const preserved = hash(current) !== expected;
    const source = preserved ? "reconciled/published/" + path.split("/").at(-1) : current;
    assert.equal(hash(source), expected, "Missing P2 source " + path);
    const bytes = readFileSync(file(source));
    const blob = createHash("sha1")
      .update("blob " + bytes.length + "\0")
      .update(bytes)
      .digest("hex");
    sources.set(path, { preserved, blob });
  }
  return sources;
}

export function checkInputs(g = json("atlas.json"), s = json("services.json")) {
  assert.ok(g.current === "2026.8-G2" && g.root === "reference", "Review geography edition");
  assert.ok(s.current === "2026.8-P2" && s.root === "reconciled", "Review service edition");
  assert.equal(s.geography, g.current);
  assert.equal(s.geography_manifest_sha256, g.manifest_sha256);
  const partner = json("partner-demos/manifest.json");
  assert.equal(partner.inputs.G2, g.manifest_sha256);
  assert.equal(partner.inputs.P2, s.manifest_sha256);
  const geography = [
    "cartography/chart.gpkg",
    "basemaps/elevation_100m.tif",
    "addresses/index.js",
    "facility-travel.csv",
    "walks/effective.csv.gz",
    "solmara.gpkg",
    "reference.json",
  ];
  const services = [
    "index.html",
    "directory/combined.csv",
    "directory/sites.csv",
    "population/areas.csv",
    "population/schools/places.csv",
    "population/registration/areas.csv",
    "population/registration/places.csv",
    "directory/access/places.csv",
    "population/places.csv",
    "published/published.json",
    "reconciled.json",
  ];
  const files = verify(
    g.root,
    g.manifest_sha256,
    (n) => geography.includes(n) || n.startsWith("addresses/places/")
  );
  assert.ok(
    geography.every((n) => files.has(n)) && files.size === geography.length + 415,
    "Incomplete geography"
  );
  assert.equal(verify(s.root, s.manifest_sha256, (n) => services.includes(n)).size, services.length);
  const cost = "a1e5067817f642335b1a557d13b29121172eb2ceced50d9edf63a6e928b817a9";
  assert.ok(verify("journey-costs", cost, () => true).has("query.cjs"));
  const release = json(g.release),
    directory = json(s.release);
  assert.equal(release.edition, g.current);
  assert.equal(directory.edition, s.current);
  assert.equal(directory.geography, g.current);
  assert.equal(directory.as_of, release.as_of);
  const published = publishedSources().size;
  assert.equal(published, directory.comparison.published_files);
  return {
    geography: g.current,
    services: s.current,
    addresses: release.addresses,
    housing: release.housing,
    published,
    g2: g.manifest_sha256,
    p2: s.manifest_sha256,
    k1: cost,
  };
}

// GDAL reads the existing chart in metres. Only the service directory and
// the terrain need reprojection. Do not feed the display lines to a router.
function gdal(bin, args, input) {
  return execFileSync(bin, args, { input, maxBuffer: 80 * 1024 * 1024, encoding: "utf8" });
}
export function features(source, ...args) {
  return JSON.parse(
    gdal("ogr2ogr", ["-f", "GeoJSON", "/vsistdout/", file(source), "-lco", "COORDINATE_PRECISION=2", ...args])
  ).features;
}
function chart(layer) {
  return features("reference/cartography/chart.gpkg", layer).map(({ properties: p, geometry: g }) => {
    const xy = g.type === "Polygon" ? g.coordinates[0] : g.coordinates;
    switch (layer) {
      case "places":
        return { id: p.id, name: p.name, xy, elevation: p.elevation_m };
      case "roads":
        return { xy, type: p.class, name: p.name, approach: p.kind === "approach" || undefined };
      case "rivers":
        return { xy, area: p.area_km2, name: p.river_name, season: p.season };
      case "contours":
        return { xy, height: p.height_m };
      case "boundaries":
        return { xy, level: p.level };
      default:
        return { xy, name: p.name };
    }
  });
}

export function readOverview() {
  const places = chart("places");
  const byID = new Map(places.map((p) => [p.id, p]));
  for (const { properties: p } of features("reconciled/population/places.csv")) {
    const target = byID.get(p.place_id);
    assert.equal(target.name, p.name);
    Object.assign(target, {
      zone: p.zone,
      type: p.place_type,
      districtId: p.district_code,
      communeId: p.commune_code,
      district: p.district_name,
      commune: p.commune_name,
      province: p.province_name,
      residents: +p.residents,
      households: +p.households,
      young: +p.age0_4,
      older: +p.age65_plus,
    });
  }
  for (const { properties: p } of features(
    "reconciled/directory/access/places.csv",
    "-where",
    "service = 'hospitals'"
  )) {
    const place = byID.get(p.place_id);
    assert.equal(+p.residents, place.residents);
    if (p.case === "official") place[p.season === "dry" ? "dry" : "rain"] = +p.within60;
    else if (p.season === "rainy" && p.case === "plus15") place.delay = +p.within60;
  }
  const sites = features(
    "reconciled/directory/combined.csv",
    "-oo",
    "X_POSSIBLE_NAMES=longitude",
    "-oo",
    "Y_POSSIBLE_NAMES=latitude",
    "-s_srs",
    "EPSG:4326",
    "-t_srs",
    "EPSG:32744"
  ).map(({ properties: p, geometry: g }) => ({
    id: p.site_id,
    name: p.name,
    service: p.service,
    kind: p.kind,
    place: p.place_id,
    position: p.position,
    xy: g.coordinates,
    door: p.door_id || null,
    operator: p.operator,
    label: p.label,
    access: p.access,
    services: p.services,
    source: p.source,
  }));
  const counts = { dry: 0, rain: 0, delay: 0 };
  for (const place of places)
    for (const key of Object.keys(counts)) {
      assert.ok(place[key] >= 0 && place[key] <= place.residents, place.id);
      counts[key] += place[key];
    }
  const layers = ["islands", "rivers", "lakes", "contours", "roads", "boundaries"];
  const fields = features(
    "reference/solmara.gpkg",
    "farm_plots",
    "-where",
    "display = 1",
    "-t_srs",
    "EPSG:32744"
  ).map(({ properties: p, geometry: g }) => ({ xy: g.coordinates[0], tone: p.tone }));
  const regions = readRegions(features, places);
  return { places, sites, counts, fields, regions, ...Object.fromEntries(layers.map((k) => [k, chart(k)])) };
}

function projectedRaster(source, step, method) {
  const left = 280000,
    top = 8910000,
    width = 132000 / step,
    height = 120000 / step;
  const vrt = gdal(
    "gdalwarp",
    [
      "-q",
      "-of",
      "VRT",
      "-t_srs",
      "EPSG:32744",
      "-r",
      method,
      "-te",
      left,
      top - height * step,
      left + width * step,
      top,
      "-tr",
      step,
      step,
      file(source),
      "/vsistdout/",
    ].map(String)
  );
  const rows = gdal("gdal_translate", ["-q", "-of", "XYZ", "-ot", "Int16", "/vsistdin/", "/vsistdout/"], vrt);
  const grid = new Int16Array(width * height);
  let i = 0;
  for (const match of rows.matchAll(/ (-?\d+)$/gm)) grid[i++] = Number(match[1]);
  assert.equal(i, grid.length, "Incomplete terrain");
  return { left, top, width, height, step, grid };
}

export function relief() {
  return projectedRaster("reference/basemaps/elevation_100m.tif", 100, "bilinear");
}

// Cover is a categorical source. Reproject the labels once without creating
// intermediate class codes, then generalise the individual masks for display.
export function landCover() {
  const source = "geography/landcover.tif";
  assert.equal(hash(source), "72e0b7d33b3f6ad2d39859a1423ebd34b18875b341818c1abb76efb58328f42d");
  const { grid, ...meta } = projectedRaster(source, 400, "near");
  assert.ok(
    grid.every((n) => n === -9999 || (n >= 0 && n <= 6)),
    "Unknown land cover class"
  );
  return { ...meta, grid: grid.map((n) => Math.max(0, n)).join("") };
}

export function peaks() {
  return features("reference/solmara.gpkg", "summits", "-t_srs", "EPSG:32744").map(
    ({ properties, geometry }) => [...geometry.coordinates.slice(0, 2), properties.elevation_m]
  );
}

// Preserve the north-up M2 grid at native resolution for short walks.
// The release check and the grid bounds prevent a silent switch of village.
export function localRelief(id) {
  if (id !== "ST-0901" && id !== "ST-0904") throw Error("Check local walk coverage for " + id);
  const relative = "terrain/" + id + ".tif";
  const layer = file("mobility-national/" + relative);
  assert.ok(verify("mobility-national", mobilityDigest, (n) => n === relative).has(relative));
  const meta = JSON.parse(gdal("gdalinfo", ["-json", layer]));
  const [width, height] = meta.size;
  const [left, step, a, top, b, south] = meta.geoTransform;
  assert.deepEqual([a, b, step, south], [0, 0, 2, -2]);
  assert.deepEqual([width, height], [501, 501]);
  const corner = id === "ST-0901" ? [357740.71, 8881256.34] : [384249.21, 8836181.01];
  assert.ok(Math.hypot(left - corner[0], top - corner[1]) < 0.01, "Unexpected terrain bounds for " + id);
  assert.match(meta.coordinateSystem.wkt, /32744/);
  const text = gdal("gdal_translate", ["-q", "-of", "XYZ", layer, "/vsistdout/"]);
  const grid = new Float32Array(width * height);
  let i = 0;
  for (const match of text.matchAll(/ ([-+\d.eE]+)$/gm)) grid[i++] = Number(match[1]);
  assert.equal(i, grid.length, "Incomplete walking surface");
  return { left, top, step, width, height, grid };
}
