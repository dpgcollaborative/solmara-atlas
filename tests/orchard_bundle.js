const {test}=require("node:test");
const assert=require("node:assert/strict");
test("The export contains the map, A1 comparison, current street, sounds and licences",async()=>{
  const {bundle}=await import("../orchard/bundle.mjs");
  const source=bundle();
  assert.ok(!/<script[^>]+ src=|rel="stylesheet"|<(?:img|audio)[^>]+src="(?!data:)/i.test(source));
  assert.ok(source.includes("Permission is hereby granted"));
  assert.equal((source.match(/data:image\/webp;base64,/g)||[]).length,1);
  assert.equal((source.match(/data:audio\/mpeg;base64,/g)||[]).length,5);
  assert.ok(source.indexOf("globalThis.orchardDistrict =")<source.indexOf("function openOrchard()"));
  assert.ok(source.includes("2026.7-A2"));
  assert.ok(source.length<5000000);
});
