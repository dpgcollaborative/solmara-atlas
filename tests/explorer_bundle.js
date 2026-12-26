const {test}=require("node:test");
const assert=require("node:assert/strict");
test("a single offline file contains code, licences and all three look-around images",async()=>{
  const {bundle}=await import("../explorer/bundle.mjs");
  const source=bundle();
  assert.doesNotMatch(source,/<script[^>]+ src=|rel="stylesheet"|<img[^>]+src="(?!data:)/i);
  assert.match(source,/Permission is hereby granted/);
  assert.equal((source.match(/data:image\/webp;base64,/g)||[]).length,3);
  assert.ok(source.indexOf("globalThis.marindiDistrict =")<source.indexOf("explorerStart()"));
});
