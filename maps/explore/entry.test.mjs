import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, readdirSync, unlinkSync, rmdirSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { runInNewContext } from "node:vm";
import { storyState, linkFor } from "./core.mjs";
import { legacyTarget, demoLinks, workshopLink } from "./entry.mjs";
import { writeSite, coveragePage } from "./build.mjs";

test("the coverage companion carries the date without a country disclaimer", () => {
  const text = coveragePage(
    '<span class="stamp">Fictional country &nbsp; · &nbsp; 1 Jan 2026 &nbsp; · &nbsp; G2 + P2</span><p>Solmara is a fictional country. The January 2026 service registers</p><a href="journeys/index.html">Door journeys ↗</a><a href="cases/index.html">Cases</a>'
  );
  assert.doesNotMatch(text, /fictional/i);
  assert.match(text, /1 Jan 2026/);
});

test("the country opens first with both named stories directly addressable", () => {
  assert.equal(storyState("").mode, "explore");
  assert.equal(storyState("#halvi").mode, "halvi");
  assert.equal(storyState("#nela/4").step, 3);
  assert.equal(storyState("#demos").mode, "explore");
  const wet = storyState("#explore/1?layer=access");
  assert.equal(wet.weather, "rain");
  assert.equal(linkFor(wet), "#explore/1?layer=access");
  const dry = { ...wet, weather: "dry" };
  assert.deepEqual(storyState(linkFor(dry)), dry);
  assert.equal(storyState("#halvi/1?layer=access").weather, "dry");
});

test("old service links keep their full state in file and subdirectory installs", () => {
  for (const prefix of ["https://example.test/atlas/", "file:///site/Atlas%20demo/index.html"]) {
    for (const suffix of [
      "?utm_source=public&view=marindi#map",
      "?lang=ar&scenario=SCN-01",
      "#map",
      "#downloads",
    ]) {
      assert.equal(legacyTarget(prefix + suffix), new URL("stories.html" + suffix, prefix).href);
    }
    for (const suffix of [
      "",
      "?utm_campaign=study",
      "#nela/4",
      "#halvi/1?weather=rain",
      "#explore/1?layer=access",
    ]) {
      assert.equal(legacyTarget(prefix + suffix), null);
    }
  }
});

test("a portable map has no missing companions and the full atlas exposes its specialist studies", () => {
  const links = (scope) => demoLinks(scope).map((d) => d.href);
  const local = links("portable"),
    site = links("site"),
    full = links("full");
  assert.ok(local.length >= 3 && local.every((h) => h.startsWith("#")));
  for (const links of [local, site, full]) {
    for (const layer of ["older", "access"]) assert.ok(links.includes("#explore/1?layer=" + layer), layer);
  }
  for (const href of [
    "stories.html#map",
    "data/partner-demos/index.html",
    "journeys/index.html#orra",
    "world/index.html",
    "emergency/index.html",
    "data/agriculture/index.html",
  ]) {
    assert.ok(site.includes(href), href);
    assert.ok(full.includes(href), href);
  }
  for (const href of [
    "data/reference/index.html",
    "data/reconciled/journeys/index.html",
    "data/journey-costs/index.html#halvi",
  ]) {
    assert.ok(full.includes(href) && !site.includes(href), href);
  }
  assert.equal(new Set(full).size, full.length);
  assert.throws(() => demoLinks("stale"), /scope/);
});

test("the two menu links open distinct P2 views on the same geography", () => {
  const links = demoLinks("full");
  const coverage = links.find((l) => l.href === "maps/coverage.html");
  const study = links.find((l) => l.href.startsWith("data/reconciled/index.html"));
  assert.match(coverage.title, /P2/);
  assert.match(study.title, /P2/);
  assert.equal(study.href, "data/reconciled/index.html#mode=civil&area=XS-040204");
  assert.match(study.description, /Navaro/);
});

test("street chunks and address index stay out of the first map request", (t) => {
  const dir = mkdtempSync(join(tmpdir(), "maps-site-"));
  function clean(path) {
    for (const item of readdirSync(path, { withFileTypes: true })) {
      const file = join(path, item.name);
      if (item.isDirectory()) clean(file);
      else unlinkSync(file);
    }
    rmdirSync(path);
  }
  t.after(() => clean(dir));
  const target = join(dir, "fresh");
  const portal = '<a href="journeys/index.html">Door journeys ↗</a><a href="cases/index.html">Cases</a>';
  const data = {
    versions: { g2: "g", p2: "p" },
    grid: "grid",
    overview: "overview",
    addresses: "address-index",
    chunks: { "ST-0516": "street-detail", "ST-0739": "island-detail" },
  };
  writeSite(target, JSON.stringify(data), "site", portal);
  assert.equal(readFileSync(join(target, "maps/coverage.html"), "utf8"), coveragePage(portal));
  const html = readFileSync(join(target, "index.html"), "utf8");
  assert.doesNotMatch(html, /street-detail|address-index|island-detail|MAP_PAYLOAD|MAP_EDITION|MAP_SCOPE/);
  assert.match(html, /Solmara Maps/);
  const edition = html.match(/const tileEdition = "([a-f0-9]{16})";/)[1];
  const readTile = (id) => {
    const ref = {};
    runInNewContext(readFileSync(join(target, "maps/tiles", id + ".js"), "utf8"), {
      solmaraTile: (name, content, version) => {
        assert.equal(version, edition);
        ref.name = name;
        ref.content = content;
      },
    });
    assert.equal(ref.name, id);
    return ref.content;
  };
  assert.equal(readTile("overview").grid, "grid");
  assert.equal(readTile("overview").chunks, undefined);
  assert.equal(readTile("overview").addresses, undefined);
  assert.equal(readTile("addresses"), "address-index");
  assert.equal(readTile("ST-0516"), "street-detail");
  assert.equal(readTile("ST-0739"), "island-detail");
  assert.throws(() => writeSite(target, JSON.stringify(data), "site", portal), /exist/i);
  const invalid = join(dir, "invalid");
  assert.throws(
    () => writeSite(invalid, JSON.stringify({ ...data, chunks: { "../wrong": "bad" } }), "full"),
    /identifier/
  );
});

test("The service coverage map points to the packaged workshop, and never needs the door database", () => {
  const content = '<a href="journeys/index.html">Door journeys ↗</a><a href="cases/index.html">Cases</a>';
  assert.equal(coveragePage(content), '<a href="../journeys/index.html">Cases</a>');
  assert.throws(() => coveragePage(""), /links/);
  assert.throws(() => coveragePage(content + content), /links/);
});

test("The original miniature opens directly on the two routes with an explicit historical label", () => {
  const view = demoLinks("site").find((d) => d.href.startsWith("miniature/"));
  assert.equal(view.href, "miniature/index.html");
  assert.match(view.group, /2026\.5/);
  assert.match(view.description, /Harbour/);
});
test("The last story step can continue into the matching workshop wherever the companion is installed", () => {
  for (const story of ["nela", "halvi"]) {
    assert.equal(workshopLink("portable", story), null);
    for (const scope of ["site", "full"])
      assert.equal(workshopLink(scope, story), "journeys/index.html#" + story);
  }
  assert.equal(workshopLink("site", "explore"), null);
});
