import {test} from "node:test";
import assert from "node:assert/strict";
import "../data/field/explorer/district.js";
import "./plan.js";
import "./chart.js";

const plan=worldPlan(marindiDistrict),pose={x:156,z:-109,yaw:1.04,mode:"walk",height:1.7};
function canvas(w,h,doc){
  const marks=[],ctx={measureText:s=>({width:s.length*6})};
  for(const name of ["beginPath","closePath","moveTo","lineTo","arc","rect","clip","fillRect",
    "fill","stroke","save","restore","setTransform","translate","rotate","fillText","strokeRect",
    "strokeText","setLineDash","drawImage","scale","quadraticCurveTo"]){
    ctx[name]=(...args)=>{
      for(const value of args)if(typeof value==="number")assert.ok(Number.isFinite(value),name);
      marks.push([name,...args]);
    };
  }
  ctx.createRadialGradient=()=>({addColorStop(){}});
  return {clientWidth:w,clientHeight:h,getContext:()=>ctx,marks,ownerDocument:doc,
    labels:()=>marks.filter(([op])=>op==="fillText").map(([,s])=>s),
    getBoundingClientRect(){return {left:20,top:15,width:w*.75,height:h*.75};}};
}
function fixture(){
  const bases=[];
  const doc={createElement(type){
    assert.equal(type,"canvas");
    const layer=canvas(1,1);
    bases.push(layer);return layer;
  }};
  return {bases,make:(w,h)=>canvas(w,h,doc),draw:worldChart(plan)};
}
test("zoomed inspection stays centred on a selected point and preserves accurate picking",()=>{
  const {draw,make}=fixture(),c=make(426,426);
  const pick=draw(c,pose,null,true,null,{zoom:4,x:-200,z:178});
  const at=(u,v)=>pick(20+u*.75,15+v*.75);
  assert.deepEqual(at(213,213),{x:-200,z:178});
  assert.equal(at(373,53).x,-100);
  assert.equal(at(373,53).z,78);
});
test("a north-up crop follows the player and clicks remain isotropic across CSS and DPI scales",t=>{
  const ratio=globalThis.devicePixelRatio;
  t.after(()=>{globalThis.devicePixelRatio=ratio;});
  globalThis.devicePixelRatio=2;
  const {draw,make}=fixture();
  for(const [w,h] of [[172,140],[100,92]]){
    const c=make(w,h),pick=draw(c,pose);
    const x=20+w*.375,y=15+h*.375;
    assert.equal(c.width,w*2);
    assert.equal(c.height,h*2);
    assert.deepEqual(pick(x,y),{x:pose.x,z:pose.z});
    assert.deepEqual(pick({clientX:x,clientY:y}),pick(x,y));
    const dx=pick(x+1,y).x-pose.x,dz=pose.z-pick(x,y-1).z;
    assert.ok(dx>0 && Math.abs(dx-dz)<1e-8);
    assert.ok(c.marks.some(([op,a])=>op==="rotate"&&a===pose.yaw));
    assert.ok(c.labels().includes("N"));
    if(w===100)assert.deepEqual(c.labels(),["N"]);
    assert.ok(draw(c,{...pose,mode:"fly",height:300})(x+1,y).x>pick(x+1,y).x);
  }
});
test("the complete district stays centred and every registered door can be reached",()=>{
  const {draw,make}=fixture();
  for(const [w,h] of [[310,250],[400,320],[560,500]]){
    const c=make(w,h),pick=draw(c,pose,null,true);
    const x=20+w*.375,y=15+h*.375,m=pick(x+1,y).x;
    assert.deepEqual(pick(x,y),{x:0,z:0});
    assert.deepEqual(pick(20,15),{x:-500,z:-500});
    for(const door of plan.doors){
      const p=pick(x+door.x/m,y+door.z/m);
      assert.ok(Math.hypot(p.x-door.x,p.z-door.z)<1e-6);
    }
    for(const text of ["N","100 m","Marindi River","Market Hall"])assert.ok(c.labels().includes(text),text);
  }
});
test("only the overlay changes for route, destination, player motion and canvas swaps",()=>{
  const {draw,make,bases}=fixture();
  const mini=make(172,140),large=make(560,500);
  draw(mini,pose);
  const count=bases[0].marks.length;
  assert.ok(bases[0].marks.filter(([op])=>op==="closePath").length>=plan.data.buildings.length);
  const path={points:[[0,0],[53,12],[294,263]]};
  const pick=draw(large,{...pose,x:-97},path,true,{x:294,z:263});
  const m=pick(20+560*.375+1,15+500*.375).x;
  assert.ok(large.marks.some(([op,x,y])=>op==="lineTo" && Math.hypot(x-280-53/m/.75,y-250-12/m/.75)<1e-6));
  draw(mini,{...pose,z:408},path);
  assert.equal(bases.length,1);
  assert.equal(bases[0].marks.length,count);
  assert.equal(mini.marks.filter(([op])=>op==="drawImage").length,2);
  assert.equal(large.marks.filter(([op])=>op==="save").length,large.marks.filter(([op])=>op==="restore").length);
});
