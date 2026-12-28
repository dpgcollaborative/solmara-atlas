import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const src = readFileSync(new URL("./postcards.js", import.meta.url), "utf8");
const cover = runInNewContext(src + "\ntownCover");

test("the four cards can appear together without sharing SVG paint servers", () => {
  const ids = new Set(),
    scenes = new Set();
  for (const mode of ["eastmere", "marindi", "odrena", "orvan"]) {
    const svg = cover(mode);
    assert.equal(cover(mode), svg);
    assert.match(svg, /^<svg class="villageArt" viewBox="0 0 364 112"/);
    assert.match(svg, /aria-hidden="true" focusable="false"/);
    assert.match(svg, /<\/svg>$/);
    assert.doesNotMatch(svg, /<(text|image|script|foreignObject)\b|href=|url\((?!#)/i);
    const local = [...svg.matchAll(/\bid="([^"]+)"/g)].map((m) => m[1]);
    for (const id of local) {
      assert.ok(!ids.has(id), id);
      ids.add(id);
    }
    for (const [, ref] of svg.matchAll(/url\(#([^)]+)\)/g)) assert.ok(local.includes(ref), ref);
    scenes.add([...svg.matchAll(/\bd="([^"]+)"/g)].map((m) => m[1]).join(" "));
  }
  assert.equal(scenes.size, 4);
});

test("unknown modes cannot inject markup into a card", () => {
  assert.throws(() => cover('"><script>'), /Unknown postcard/);
});
