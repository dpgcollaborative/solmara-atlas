import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import fs from "node:fs";
import { gunzipSync } from "node:zlib";

const data = new URL("../../data/", import.meta.url);
const partnerDigest = "8a4383a892de5120a2a8dbb08e789bf608c2d816121f97ac9e46fd6c45183fd7";

function read(path, expected) {
  const text = fs.readFileSync(new URL(path, data), "utf8");
  if (expected) {
    assert.equal(createHash("sha256").update(text).digest("hex"), expected, `Invalid checksum for ${path}`);
  }
  return text;
}

function packageReader(root, digest) {
  const lines = read(`${root}/SHA256SUMS`, digest).trimEnd().split(/\r?\n/);
  const hashes = new Map(lines.map((line) => line.split("  ").reverse()));
  return (path) => {
    assert.ok(hashes.has(path), `Missing checksum for ${root}/${path}`);
    return read(`${root}/${path}`, hashes.get(path));
  };
}

function entrances(inputs, days) {
  const atlas = JSON.parse(read("atlas.json"));
  const services = JSON.parse(read("services.json"));
  assert.equal(atlas.current, "2026.8-G2");
  assert.equal(services.current, "2026.8-P2");
  assert.equal(atlas.manifest_sha256, inputs.G2);
  assert.equal(services.geography_manifest_sha256, inputs.G2);
  assert.equal(services.manifest_sha256, inputs.P2);
  const geography = packageReader(atlas.root, inputs.G2);
  const directory = packageReader(services.root, inputs.P2)("directory/combined.csv").split(/\r?\n/);

  // Read A4's compressed Marindi export as data, without executing the JS wrapper.
  const source = geography("addresses/places/ST-0516.js");
  const encoded = source.match(/^window\.inflatePlace\("ST-0516","([A-Za-z0-9+/=]+)"\);\s*$/);
  assert.ok(encoded, "Expected the Marindi address export");
  const { doors } = JSON.parse(gunzipSync(Buffer.from(encoded[1], "base64")));
  const sites = {};
  for (const id of new Set(days.map((day) => day.site))) {
    const home = id === days[0].site;
    const matches = doors.filter((d) => (home ? d.refs?.includes(id) : d.site === id));
    assert.equal(matches.length, 1, `Expected one Marindi entrance for ${id}`);
    const { id: door, label: name, x, y } = matches[0];
    if (!home) {
      const row = directory.find((line) => line.startsWith(`${id},ST-0516,`));
      assert.ok(
        row?.includes(`,${door},`) && row.includes(`,${name},`) && row.includes(",entrance,"),
        `P2 does not confirm the A4 entrance for ${id}`
      );
    }
    sites[id] = { id, name, door, xy: [x, y] };
  }
  return sites;
}

export function readNela() {
  const partner = packageReader("partner-demos", partnerDigest);
  const { inputs, checkpoints } = JSON.parse(partner("manifest.json"));
  const { matched, unavailable, unmatched, refused } = JSON.parse(partner("checks.json"));
  const days = JSON.parse(partner("checkpoints.json")).map(({ date, dhis2, opencrvs, openspp }) => {
    const { births, events } = dhis2;
    const { notification, receipt, registered } = opencrvs;
    const { members, drafts, awards, payments } = openspp;
    // On 16 March the hospital remains in focus. No new visit or receipt is recorded.
    const site =
      events.find((event) => event.date === date)?.site ??
      openspp.site ??
      opencrvs.office ??
      opencrvs.site ??
      openspp.group;
    return {
      date,
      births,
      events,
      notification,
      receipt,
      registered,
      members,
      drafts,
      awards,
      payments,
      site,
    };
  });
  assert.deepEqual(
    days.map((day) => day.date),
    checkpoints
  );
  return { days, checks: { matched, unavailable, unmatched, refused }, sites: entrances(inputs, days) };
}
