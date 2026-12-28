import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import fs from "node:fs";
import { runInNewContext } from "node:vm";
import { gunzipSync } from "node:zlib";

const root = new URL("../../data/mobility-national/", import.meta.url);
export const mobilityDigest = "dfb0c21503c4706165e51fc5d9d6fd954fe9ffe7e586c1055bc0e5b74756cf43";

function checked(path, expected) {
  const text = fs.readFileSync(new URL(path, root), "utf8");
  assert.equal(createHash("sha256").update(text).digest("hex"), expected, `Invalid M2 checksum for ${path}`);
  return text;
}

const round = (n) => Math.round(n * 100) / 100;

export function capitalWalk() {
  const lines = checked("SHA256SUMS", mobilityDigest).trimEnd().split(/\r?\n/);
  const hashes = new Map(lines.map((line) => line.split("  ").reverse()));
  const read = (path) => checked(path, hashes.get(path));
  const release = JSON.parse(read("edition.json"));
  const atlas = JSON.parse(fs.readFileSync(new URL("../atlas.json", root), "utf8"));
  assert.equal(release.edition, "2026.8-M2");
  assert.equal(release.crs, "EPSG:32744");
  assert.equal(atlas.current, release.parent, "Review M2 geography edition");
  assert.equal(atlas.manifest_sha256, release.manifest_sha256, "Review M2 geography manifest");

  const encoded = read("places/ST-0649.js").match(/^receive\("([A-Za-z0-9+/=]+)"\);\s*$/);
  assert.ok(encoded, "Expected the Navaro pedestrian graph");
  const place = JSON.parse(gunzipSync(Buffer.from(encoded[1], "base64")));
  assert.equal(place.key, "ST-0649");
  const from = "D-0649-14504";
  const to = "D-0649-14862";
  const node = (id) => {
    const door = place.doors.find((row) => row[1] === id);
    assert.ok(door, `Missing Navaro door ${id}`);
    return door[0];
  };

  // Reuse the sealed M2 solver without its browser controls. Layout 0 uses
  // shared and baseline links (phases 0 and 1), including both private entries.
  const solver = read("view.js").split("// Browser controls")[0];
  const { Graph, rules } = runInNewContext(
    [read("rules.js"), read("cost.js"), solver, "({Graph, rules})"].join("\n")
  );
  const route = new Graph(place).plan(node(from), node(to), "walk", "dry", 0);
  assert.ok(Number.isFinite(route.time), "No dry walking route between the Navaro doors");
  const nodes = [route.a, ...route.parts.map((part) => part.b)];
  const xy = nodes.map((i) => place.nodes[i].slice(0, 2).map(round));
  const status = rules.statuses[route.status];
  return { from, to, xy, metres: round(route.length), seconds: round(route.time), status };
}
