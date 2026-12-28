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
test("the moving plane has a smooth mechanical loop that fades for maps and ground travel",()=>{
  const moving=worldPropeller({mode:"fly",speed:42,flight:{pitch:.1}});
  for(const p of [{mode:"walk",speed:4},{mode:"fly",speed:20},{mode:"fly",speed:-30,flight:{}},
                  {mode:"drive",speed:12},{mode:"fly",speed:0,flight:{}}])
    assert.equal(worldPropeller(p).gain,0);
  const sprint=worldPropeller({mode:"fly",speed:100,flight:{pitch:.35}});
  assert.ok(moving.rate<sprint.rate&&moving.gain<sprint.gain&&sprint.gain<.22);
  for(const rate of [44100,48000]){
    const pcm=worldRotorLoop(rate);
    assert.equal(pcm.length,rate*2);
    assert.ok(pcm.every(x=>Number.isFinite(x)&&Math.abs(x)<1)&&pcm.some(x=>x>.3));
    assert.ok(Math.abs(pcm[0]-pcm.at(-1))<.035);
  }
});

test("car engine follows the gearbox, eases on the brake and cuts out when the car stops",()=>{
  const moving=(speed,braking=false)=>worldMotor({mode:"drive",speed,driving:{braking}});
  const quiet=moving(0),start=moving(1),rev=moving(6),shift=moving(8);
  assert.equal(quiet.gain,0);
  for(const mode of ["walk","bike","fly"])assert.equal(worldMotor({mode,speed:13}).gain,0);
  assert.ok(rev.rate>start.rate && shift.rate<rev.rate);
  assert.ok(rev.gain>start.gain && rev.gain>moving(6,true).gain);
  assert.ok(moving(-4).gain>0 && moving(-4).rate>moving(-1).rate);
  for(let n=-50;n<245;n++){
    const {gain,rate}=moving(n/10);
    assert.ok(gain>=0 && gain<=.19 && rate>=.48 && rate<=2.3);
    assert.ok(Math.abs(rate-moving((n+1)/10).rate)<.09);
  }
  for(const sampleRate of [44100,48000]){
    const pcm=worldMotorLoop(sampleRate);
    assert.equal(pcm.length,sampleRate*2);
    assert.ok(pcm.every(x=>Number.isFinite(x)&&Math.abs(x)<1)&&pcm.some(x=>x>.3));
    assert.ok(Math.abs(pcm[0]-pcm.at(-1))<.035);
  }
});
