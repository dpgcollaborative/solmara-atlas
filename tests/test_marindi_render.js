const assert=require("node:assert/strict");
const test=require("node:test");
test("the film samples the tour at constant intervals including its final pose",async()=>{
  const {frameTimes}=await import("../marindi/render.mjs");
  const frames=frameTimes(43,30);
  assert.equal(frames.length,1290);
  assert.equal(frames[0],0);
  assert.equal(frames.at(-1),43);
  for(let i=1;i<frames.length;i++)assert.ok(Math.abs(frames[i]-frames[i-1]-43/1289)<1e-10);
});
