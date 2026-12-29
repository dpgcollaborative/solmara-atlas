import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { gunzipSync } from "node:zlib";
import { decodeHistorySites, historyYears } from "./history.mjs";

function tile(path, key) {
  const text = readFileSync(new URL(path, import.meta.url), "utf8");
  const [id, data, edition] = JSON.parse("[" + text.slice("solmaraTile(".length, -3) + "]");
  assert.equal(id, key);
  return { data, edition };
}
const decode = (encoded) => JSON.parse(gunzipSync(Buffer.from(encoded, "base64")));

test("district points match the geography and every G2 settlement snapshot", () => {
  const overview = decode(tile("../tiles/overview.js", "overview").data.overview);
  const timeline = decode(tile("../history/timeline.js", "history-timeline").data);
  const expected = new Map(overview.places.map((p) => [p.id, p.districtId.slice(3)]));
  const districts = new Set(expected.values());
  assert.equal(districts.size, 12);
  const buildings = historyYears.urban.map(() => 0);
  for (const district of districts) {
    const file = tile("../history/sites-" + district + ".js", "history-sites-" + district);
    assert.equal(file.edition, timeline.edition);
    const places = decodeHistorySites(decode(file.data));
    for (const [id, points] of Object.entries(places)) {
      assert.equal(expected.get(id), district, id);
      expected.delete(id);
      const sites = historyYears.urban.map(() => 0);
      for (let i = 0; i < points.length; i += 4) {
        const first = points[i + 2],
          standing = points[i + 3];
        assert.ok(0 <= first && first <= standing && standing <= 5);
        for (let j = first; j < sites.length; j++) sites[j]++;
        for (let j = standing; j < sites.length; j++) buildings[j]++;
      }
      assert.deepEqual(sites, timeline.urban[id], id);
    }
  }
  assert.equal(expected.size, 0);
  assert.deepEqual(buildings, [0, 84951, 192090, 237928, 252261]);
});

test("modelled predecessors and surviving plans use the G2 marker positions", () => {
  const file = tile("../history/sites-0401.js", "history-sites-0401");
  const points = decodeHistorySites(decode(file.data))["ST-0907"];
  function has(x, y, first, standing) {
    for (let i = 0; i < points.length; i += 4) {
      if (points[i] === x && points[i + 1] === y && points[i + 2] === first && points[i + 3] === standing)
        return true;
    }
    return false;
  }
  assert.ok(has(374909, 8907669, 0, 1)); // B-0907-100795, earlier site 1913, plan 1962
  assert.ok(has(374191, 8907284, 1, 1)); // B-0907-16613, first and built 1967
});
