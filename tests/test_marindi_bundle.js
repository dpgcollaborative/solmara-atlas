const assert=require("node:assert/strict");
const test=require("node:test");
test("standalone Marindi preserves script order, attributions and offline operation",async()=>{
  const {bundle}=await import("../marindi/bundle.mjs");
  const html=bundle();
  for(const text of ["Apache License","three.js authors","Azgaar","MarindiBridge","MarindiBlocks","MarindiPerson"])
    assert.ok(html.includes(text),text);
  assert.ok(!/<script[^>]+src=|href="\.\.\//.test(html));
  assert.equal(html.match(/<script>/g).length,html.match(/<\/script>/g).length);
  assert.ok(html.indexOf("globalThis.MarindiScene")>html.indexOf("<canvas"));
  assert.ok(html.lastIndexOf("MarindiScene(canvas)")>html.indexOf("globalThis.MarindiScene"));
});
