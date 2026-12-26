import test from "node:test";
import assert from "node:assert/strict";
import "./wheel.js";

test("bicycle freewheel ticks follow speed and go quiet at rest or on foot",()=>{
  const moving=worldRolling({mode:"bike",speed:5});
  const slow=worldRolling({mode:"bike",speed:1});
  assert.ok(moving.rate>slow.rate&&moving.gain>slow.gain&&slow.gain>0);
  assert.deepEqual(moving,worldRolling({mode:"bike",speed:-5}));
  assert.equal(worldRolling({mode:"bike",speed:0}).gain,0);
  assert.equal(worldRolling({mode:"walk",speed:4}).gain,0);
  assert.ok(worldRolling({mode:"bike",speed:20}).gain<.4);
  const buffer=worldTyre(48000);
  assert.equal(buffer.length,96000);
  assert.ok(buffer.every(n=>Math.abs(n)<1));
  assert.ok(buffer.some(n=>Math.abs(n)>.2));
});
