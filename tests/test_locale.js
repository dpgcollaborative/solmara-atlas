const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
require("../assets/atlas-data.js");
require("../assets/locale.js");
const html = readFileSync(require.resolve("../stories.html"), "utf8");
const script = readFileSync(require.resolve("../assets/atlas.js"), "utf8");
const { atlas, context, gazetteer, travel } = globalThis.solmara;

test("English is the fallback, only Arabic runs right to left", () => {
  assert.equal(globalThis.atlasLocale("unknown").language, "en");
  assert.equal(globalThis.atlasLocale(null).language, "en");
  for (const code of ["en", "eo", "fr", "ar"]) {
    const { language, direction } = globalThis.atlasLocale(code);
    assert.equal(language, code);
    assert.equal(direction, code === "ar" ? "rtl" : "ltr");
  }
});

test("page, map, data categories and travel outcomes have four translations", () => {
  const keys = new Set([
    ...Array.from(html.matchAll(/data-i18n(?:-aria)?="([^"]+)"/g), m => m[1]),
    ...Array.from(script.matchAll(/\bt\("([^"]+)"\)/g), m => m[1]),
    ...context.developmentZones.map(zone => zone.id),
    ...gazetteer.features.map(f => f.properties.place_type),
    ...gazetteer.features.map(f => f.properties.mobile),
    ...travel.times.features.map(f => f.properties.status).filter(status => status !== "reachable"),
    "reliable-4g", "patchy-4g", "voice-only", "none",
  ]);
  for (const [code, title] of Object.entries({en: "Explore Solmara", eo: "Esploru Solmara", fr: "Explorer Solmara", ar: "استكشف سولمارا"})) {
    const { t } = globalThis.atlasLocale(code);
    assert.equal(t("title"), title);
    for (const key of keys) assert.ok(t(key)?.trim(), code + " " + key);
  }
  assert.ok(html.includes('href="miniature/index.html"'));
  for (const key of ["terrain3D", "language", "legend", "travel", "offline", "locations", "mapData"]) {
    assert.ok(keys.has(key), key);
  }
});

test("the fallback page matches the English labels and lists every language", () => {
  const { t } = globalThis.atlasLocale("en");
  for (const [, key, label] of html.matchAll(/data-i18n="([^"]+)">([^<]+)/g)) {
    assert.equal(t(key), label, key);
  }
  const selector = html.match(/<select id="atlas-language"[^>]*>([\s\S]*?)<\/select>/)[1];
  const languages = Array.from(selector.matchAll(/value="(.*?)"/g), m => m[1]);
  assert.deepEqual(languages.sort(), ["ar", "en", "eo", "fr"]);
});

test("service stories link to each table with localized download labels", () => {
  const downloads = new Map(Array.from(html.matchAll(
    /<a href="data\/country\/([\w-]+)\.csv" download data-i18n="(\w+)">/g
  ), m => [m[1], m[2]]));
  const tables = ["scenarios", "case-steps", "timeline", "people", "staff", "rules",
    "businesses", "business-roles", "premises"];
  for (const table of tables) {
    const key = downloads.get(table);
    assert.ok(key, table);
    const labels = ["en", "fr", "eo", "ar"].map(code => globalThis.atlasLocale(code).t(key));
    assert.equal(new Set(labels).size, 4, table);
    for (const label of labels) assert.match(label, /CSV ↓$/);
  }
});

test("the standalone atlas loads explorer dependencies before initialising the map", () => {
  const sources = Array.from(html.matchAll(/<script defer src="assets\/([^"?]+)/g), m => m[1]);
  assert.deepEqual(sources, [
    "vendor/leaflet.js", "atlas-data.js", "locale.js", "country-data.js", "land-data.js", "land.js", "travel-data.js", "health-data.js", "registration-data.js", "explore.js", "atlas.js",
  ]);
  assert.ok(html.includes('id="country-explorer"'));
  assert.ok(script.includes("maxZoom: 18"));
});

test("every settlement marker has a corresponding explorer place", () => {
  const { places } = require("../data/country/map.json");
  const ids = new Set(places.map(p => p.place_id));
  for (const { properties } of atlas.settlements.features) {
    assert.ok(ids.has(properties.id), properties.name);
  }
});

test("the two seasonal downloads and displayed land layers remain distinct", () => {
  assert.match(html, /data\/country\/facility-travel\.csv/);
  assert.match(html, /data\/context\/travel-times\.csv/);
  require("../assets/land-data.js");
  assert.deepEqual(globalThis.solmaraLand.palette,require("../data/country/land-palette.json"));
  for (const [key,name] of [["builtUp","built-up"],["farmland","farmland"],["streets","streets"],["blocks","blocks"],["roofs","roofs"]]) {
    assert.deepEqual(globalThis.solmaraLand[key],JSON.parse(readFileSync(require.resolve("../data/country/"+name+".geojson"),"utf8")));
  }
});

test("intermittent internet and seasonal rivers are different concepts", () => {
  for (const code of ["en","fr","eo","ar"]) {
    const {t}=globalThis.atlasLocale(code);
    assert.notEqual(t("intermittent"),t("seasonalFlow"));
    assert.ok(t("seasonalFlow"));
  }
  assert.equal(globalThis.atlasLocale("en").t("intermittent"),"Comes and goes");
  assert.equal(globalThis.atlasLocale("en").t("seasonalFlow"),"Seasonal flow");
});

test("the current population viewer is linked above the four-language story map", () => {
  const intro = html.split('<div class="explorer">')[0];
  assert.ok(intro.includes('<a href="index.html" data-maps-home'));
  assert.ok(intro.includes('<a href="maps/coverage.html" hreflang="en" data-i18n="currentViewer">'));
  for (const [code, language] of Object.entries({en:/English/, fr:/anglais/, eo:/angla/, ar:/الإنجليزية/})) {
    const label = globalThis.atlasLocale(code).t("currentViewer");
    for (const word of [/G2/, /P2/, /415/, language]) assert.match(label, word);
  }
});

test("story destinations differ from town-centre comparisons in each language", () => {
  const {sites} = require("../data/country/map.json");
  assert.equal(sites.length, 70);
  assert.ok(!sites.some(s => s.id === "HF-187"));
  const eastmere = travel.times.features.find(f => f.properties.travelId === "ST-0012/hospital/dry/road");
  assert.equal(eastmere.properties.destinationId, "HF-187");
  assert.ok(html.includes('data-i18n="storyScope"'));
  for (const [code, civil, planned] of [
    ["en", /civil registration/i, /plan/i], ["fr", /état civil/i, /plan/i],
    ["eo", /civila registrado/i, /plan/i], ["ar", /السجل المدني/, /الخطة/],
  ]) {
    const {t} = globalThis.atlasLocale(code);
    for (const key of ["storyScope", "serviceNote"]) {
      assert.match(t(key), /2026\.5/);
      assert.match(t(key), /70/);
    }
    for (const key of ["office", "travel", "regionalNote"]) assert.match(t(key), civil);
    for (const term of [/14/, /22/, /33/, /Navaro/, /HF-187/]) assert.match(t("regionalNote"), term);
    assert.match(t("firstContact"), planned);
  }
});

test("the referral and registration lines are a sample from the story sites", () => {
  const links = require("../data/country/map.json").sites.filter(site => site.link);
  assert.equal(links.filter(site => site.category === "health").length, 12);
  assert.equal(links.filter(site => site.category === "government").length, 2);
  for (const [code, example] of Object.entries({en:/example/i, fr:/exemple/i, eo:/ekzempl/i, ar:/أمثلة/})) {
    const label = globalThis.atlasLocale(code).t("serviceLinks");
    assert.match(label, example);
    assert.match(label, /12/);
    assert.match(label, /\b2\b/);
  }
});
