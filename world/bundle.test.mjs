import test from "node:test";
import assert from "node:assert/strict";
import {bundle} from "./bundle.mjs";
import {readFileSync} from "node:fs";
import {source,pack,checkCurrent} from "./export.mjs";
test("playable offline with no external requests or private asset dependency",()=>{
  const shell=bundle();
  assert.ok(shell.includes("<style>")&&shell.includes("globalThis.worldPlan="));
  assert.doesNotMatch(shell,/<script[^>]+src=|href="screen.css"|src="[^"]+\.mp3"/);
  assert.equal((shell.match(/src="data:audio\/mpeg;base64,/g)||[]).length,2);
  assert.ok(shell.indexOf("globalThis.worldScene=")<shell.lastIndexOf("worldScene("));
  assert.ok(shell.includes("Apache License"));
  assert.ok(!shell.includes("globalThis.SolmaraAsset="));
});
test("rejects unknown asset kits",()=>{
  assert.throws(()=>bundle({kit:"../data/field"}),/catalog|pilots/);
});
test("the region is opt-in and bundles an independently checked local crop",()=>{
  assert.throws(()=>bundle({region:"missing-region.js"}),/ENOENT/);
  const raw=source(readFileSync(new URL("../data/reference/explorer/district.js",import.meta.url),"utf8"));
  const ref=checkCurrent();
  const region={half:1500,halo:125,district_sha256:ref.district,manifest_sha256:ref.sha,
    edition:ref.edition,addresses:ref.addresses,housing:ref.housing};
  const data={...raw,region};
  assert.throws(()=>bundle({region:data}),/coverage/);
  const {manifest}=pack(data);
  assert.deepEqual(manifest.bounds,[-1500,-1500,1500,1500]);
  assert.equal(manifest.tiles.filter(t=>t.core).length,576);
  assert.equal(manifest.reference.sha,region.manifest_sha256);
  const classic=bundle();
  assert.doesNotMatch(classic,/smoothstep\(r,1750,3100\)/);
});
