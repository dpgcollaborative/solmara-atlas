const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs"),vm=require("node:vm");
const T=vm.runInThisContext(fs.readFileSync(require.resolve("../miniature/vendor/three/three.min.js"),"utf8")+"\nTHREE");
for(const name of ["marindi/kit","explorer/navigation","orchard/district","orchard/route","orchard/life","orchard/walk"])
  require("../"+name+".js");
const s=orchardRoute(orchardDistrict),view=orchardWalk(s);
const cast=orchardLife(T,MarindiKit(T),orchardDistrict,s.ground);
const mix=(listener,emitters)=>{require("../orchard/sound.js");return orchardMix(listener,emitters)};
function voices(motor){
  return {motor,family:{x:-10,z:-2},neighbours:{x:10,z:-2}};
}
const listener={x:0,z:0,yaw:0};
const moving={x:-6,z:0,speed:5.1,vx:5.1,vz:0};
test("the scooter crosses the stereo field and falls in pitch as it recedes",()=>{
  const bike=b=>mix(listener,voices({...moving,...b})).motor;
  const left=bike({}),right=bike({x:6}),slow=bike({speed:1.85,vx:1.85});
  assert.ok(left.pan<-.6 && right.pan>.6);
  assert.ok(left.rate>right.rate && left.rate<1.035 && right.rate>.965);
  assert.ok(slow.rate<right.rate-.08);
  assert.ok(bike({x:-2}).gain>left.gain && left.gain>bike({x:-35}).gain);
  assert.equal(bike({x:-125}).gain,0);
  assert.ok(left.cutoff>bike({x:-42}).cutoff);
  for(const param of Object.values(bike({x:0})))assert.ok(Number.isFinite(param));
});
test("turning changes the side of each murmur, with no intelligible close-up channel",()=>{
  const front=mix(listener,voices(moving));
  const back=mix({...listener,yaw:Math.PI},voices(moving));
  for(const key of ["family","neighbours"]){
    assert.ok(front[key].pan*back[key].pan<-.3);
    const near=mix({...listener,...voices(moving)[key]},voices(moving))[key];
    assert.ok(near.gain>front[key].gain && near.gain<=1);
    assert.ok(near.cutoff<=1150 && near.cutoff>front[key].cutoff);
    assert.equal(mix({...listener,z:50},voices(moving))[key].gain,0);
  }
  assert.ok(front.family.pan<0 && front.neighbours.pan>0);
});
test("the family walks away from the opening view, leaving the neighbours on the right",()=>{
  const at=t=>{cast.update(t,false);return mix(view.opening,cast.sources())};
  const first=at(0),later=at(30);
  assert.ok(first.family.gain>.15 && first.neighbours.gain>.03);
  assert.ok(later.family.gain<first.family.gain*.26);
  assert.equal(later.neighbours.gain,first.neighbours.gain);
  assert.ok(later.neighbours.pan>0);
});
test("the actual film follows the audible delivery and leaves it behind at number 6",async()=>{
  const {shotAt}=await import("../orchard/render.mjs");
  const sound=t=>{
    const f=shotAt(t);
    cast.update(f.t,f.rain);
    return mix(f.pose,cast.sources());
  };
  assert.ok(sound(0).family.gain>sound(0).motor.gain);
  for(let t=10.5;t<14;t+=.1)assert.ok(sound(t).motor.gain>.25,t);
  assert.ok(sound(15).motor.gain<.01);
  assert.ok(sound(19).family.gain>.1);
});
