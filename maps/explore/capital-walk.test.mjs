import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import { gunzipSync } from "node:zlib";
import { capitalWalk } from "./capital-walk.mjs";

const data = new URL("../../data/", import.meta.url);
const walk = capitalWalk();

function unpack(path, wrapper) {
  const match = fs.readFileSync(new URL(path, data), "utf8").match(wrapper);
  return JSON.parse(gunzipSync(Buffer.from(match[1], "base64")));
}

test("the walk goes through the Tellen and bank gates to the matching A4 doors", () => {
  const { doors } = unpack(
    "reference/addresses/places/ST-0649.js",
    /^window\.inflatePlace\("ST-0649","([A-Za-z0-9+/=]+)"\);\s*$/
  );
  const home = doors.find((door) => door.refs?.includes("HH-0000006"));
  const bank = doors.find((door) => door.site === "BK-002");
  assert.equal(home.label, "2 Market footway");
  assert.equal(walk.from, "D-0649-14504");
  assert.equal(walk.to, "D-0649-14862");
  assert.deepEqual([walk.from, walk.to], [home.id, bank.id]);
  assert.deepEqual(walk.xy.slice(0, 2).flat(), home.path);
  assert.deepEqual(walk.xy.slice(-2).reverse().flat(), bank.path);
});

test("dry walking time and 3D distance follow the 206 baseline links, including the bridge", () => {
  assert.equal(walk.status, "accessible");
  assert.equal(walk.seconds, 999.68);
  assert.equal(walk.metres, 1233.36);
  assert.equal(walk.xy.length, 207);

  const { nodes, edges } = unpack(
    "mobility-national/places/ST-0649.js",
    /^receive\("([A-Za-z0-9+/=]+)"\);\s*$/
  );
  const key = ([x, y]) => [Math.round(x * 100), Math.round(y * 100)].join();
  const position = new Map(walk.xy.map((point, i) => [key(point), i]));
  const indices = nodes.map((point) => position.get(key(point)));
  const links = new Map();
  for (const edge of edges) {
    const [a, b, kind, ref] = edge;
    const i = indices[a];
    const j = indices[b];
    if (edge[12] > 1 || Math.abs(i - j) !== 1) continue;
    const length = Math.hypot(...nodes[a].map((v, axis) => v - nodes[b][axis]));
    links.set(Math.min(i, j), { kind, ref, length });
  }
  assert.equal(links.size, walk.xy.length - 1);
  const parts = [...links.values()];
  assert.ok(parts.some(({ kind, ref }) => kind === "bridge" && ref === "NE-7e9933840a6d8b68"));
  assert.ok(Math.abs(parts.reduce((sum, p) => sum + p.length, 0) - walk.metres) < 0.005);
});

test("reject changed M2 data, solver or rules and a mismatched geography before routing", (t) => {
  const read = fs.readFileSync;
  let suffix;
  let field = "current";
  t.mock.method(fs, "readFileSync", (url, encoding) => {
    const text = read(url, encoding);
    if (!String(url).endsWith(suffix)) return text;
    if (suffix === "atlas.json") return JSON.stringify({ ...JSON.parse(text), [field]: "stale" });
    return text + " ";
  });
  const files = ["SHA256SUMS", "edition.json", "places/ST-0649.js", "rules.js", "cost.js", "view.js"];
  for (suffix of files) {
    assert.throws(capitalWalk, /checksum/, suffix);
  }
  suffix = "atlas.json";
  assert.throws(capitalWalk, /geography edition/);
  field = "manifest_sha256";
  assert.throws(capitalWalk, /geography manifest/);
});
