const assert=require("node:assert/strict");
const {test}=require("node:test");
test("standalone offline exhibit includes dependencies, attribution and local Atlas link",async()=>{
  const {bundle}=await import("../scripts/bundle_miniature.mjs");
  const html=bundle();
  assert.ok(html.includes("globalThis.solmaraWater"));
  assert.ok(html.includes("globalThis.solmaraDetails"));
  assert.ok(html.includes("three.js authors"));
  assert.ok(html.includes("Azgaar"));
  assert.ok(html.includes('href="./web/index.html"'));
  assert.ok(html.includes("Apache License"));
  assert.doesNotMatch(html,/<script[^>]+src=|href="\.\.\//);
  assert.equal((html.match(/<script>/g)??[]).length,(html.match(/<\/script>/g)??[]).length);
  assert.ok(html.indexOf("globalThis.solmaraWater")>html.indexOf("<canvas"));
});
