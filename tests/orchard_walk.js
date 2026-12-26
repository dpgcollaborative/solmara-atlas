const {test}=require("node:test");
const assert=require("node:assert/strict");
require("../explorer/navigation.js");
require("../orchard/district.js");
require("../orchard/route.js");
require("../orchard/walk.js");
const s=orchardRoute(orchardDistrict),view=orchardWalk(s);
test("The view turns at both junctions without a jump and starts clear of the mango tree",()=>{
  assert.ok(s.clear(view.opening.x,view.opening.z,.3));
  assert.deepEqual(view.spot(0),view.opening);
  for(let i=0;i<6;i++)assert.ok(s.clear(view.spot(i).x,view.spot(i).z,.27));
  let prev=view.pose(0);
  for(let i=1;i<=2000;i++){
    const p=view.pose(i/10);
    assert.ok(Math.hypot(p.x-prev.x,p.z-prev.z)<.11);
    assert.ok(Math.abs(Math.atan2(Math.sin(p.yaw-prev.yaw),Math.cos(p.yaw-prev.yaw)))<.12,i/10+" m");
    assert.ok(s.clear(p.x,p.z,.27));
    prev=p;
  }
});
test("A long movement step cannot jump through a garden wall",()=>{
  const pose={x:-444,z:-164,yaw:0};
  const b={x:-444,z:-165,w:4,d:.12,yaw:0};
  s.blocks.push(b);
  view.move(pose,4,0);
  assert.ok(pose.z< -164 && pose.z> -165);
  s.blocks.pop();
});
test("The compact district frame leaves room to visit each door and stays walkable",()=>{
  for(const a of [s.four,s.six,s.jade])assert.ok(view.inside(...a.gate));
  assert.ok(!view.inside(0,0));
});
test("The portrait opening heading matches manual walking direction",()=>{
  const v=view.spot(0,true);
  const start={...v};
  assert.ok(v.yaw<view.opening.yaw);
  view.move(v,.5,0);
  assert.ok(Math.abs(Math.atan2(v.x-start.x,start.z-v.z)-v.yaw)<.00001);
  assert.equal(view.opening.yaw,1.482);
});
test("A straight step past the playable area reports that it was blocked",()=>{
  const p={x:-475.57,z:-210.21,yaw:0};
  assert.ok(view.inside(p.x,p.z));
  assert.equal(view.move(p,3,0),false);
  assert.ok(view.inside(p.x,p.z));
});
test("The portrait camera at number 4 includes the gate number and the door",()=>{
  const a=view.spot(1,true);
  for(const [w,h] of [[320,740],[390,844]]){
    const tan=Math.tan((a.fov+Math.min(25,(1.2-w/h)*31))*Math.PI/360);
    for(const [x,z] of [[-437.4,-168.95],s.four.entrance]){
      assert.ok(Math.abs(Math.tan(Math.atan2(x-a.x,a.z-z)-a.yaw))<tan*w/h);
    }
  }
});
test("the film stays in the model and switches to the rain take after 18 seconds",async()=>{
  const {shotAt,seconds}=await import("../orchard/render.mjs");
  assert.equal(seconds,24);
  assert.deepEqual(shotAt(0).pose,view.opening);
  for(let i=0;i<seconds*30;i++){
    const {pose:p,t,rain}=shotAt(i/30);
    assert.ok(Object.values(p).every(Number.isFinite));
    assert.ok(view.inside(p.x,p.z) && s.clear(p.x,p.z,.12),i);
    assert.ok(t>=0 && t<20);
    assert.equal(rain,i>=540);
  }
});
