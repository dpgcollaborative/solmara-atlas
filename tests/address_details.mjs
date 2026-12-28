import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {test} from "node:test";
import {runInNewContext} from "node:vm";

const window={};
runInNewContext(readFileSync(new URL("../scripts/address_details.js",import.meta.url),"utf8"),{window});

const origin=[301916.60,8857240.20];
function rotate([x,y],angle,flip=1) {
  const c=Math.cos(angle),s=Math.sin(angle);
  return [origin[0]+x*c-y*s*flip,origin[1]+x*s+y*c*flip];
}

// Record the points in map metres, including the clip applied to each mark.
function render(kind,points,{zoom=12,entry,seed=.32,shelter=false,material="metal"}={}) {
  const X=x=>385+(x-origin[0])*zoom,Y=y=>248-(y-origin[1])*zoom;
  const stack=[],marks=[],clips=[];
  let path=[],state={point:(x,y)=>[x,y],fillStyle:"initial",strokeStyle:"initial",lineWidth:1};
  const initial={...state};
  function point(x,y) {
    const [u,v]=state.point(x,y);
    assert.ok(Number.isFinite(u) && Number.isFinite(v));
    return [(u-385)/zoom,(248-v)/zoom];
  }
  const ctx={
    save(){stack.push({...state});},restore(){state=stack.pop();},
    transform(a,b,c,d,e,f){
      const prev=state.point;
      state.point=(x,y)=>prev(a*x+c*y+e,b*x+d*y+f);
    },
    set fillStyle(v){state.fillStyle=v;},set strokeStyle(v){state.strokeStyle=v;},
    set lineWidth(v){state.lineWidth=v;},
    beginPath(){path=[];},closePath(){},
    moveTo(x,y){path.push(point(x,y));},lineTo(x,y){path.push(point(x,y));},
    arc(x,y,r){assert.ok(r>0);path.push(point(x-r,y),point(x+r,y),point(x,y-r),point(x,y+r));},
    clip(){state.clip=path;clips.push(path);},
    fill(){marks.push({paint:state.fillStyle,path,clip:state.clip});},
    stroke(){marks.push({paint:state.strokeStyle,path,clip:state.clip});},
    fillRect(x,y,w,h){
      marks.push({paint:state.fillStyle,clip:state.clip,
        path:[point(x,y),point(x+w,y),point(x+w,y+h),point(x,y+h)]});
    }
  };
  const ring=Object.freeze(points.flat());
  if(shelter) window.drawShelter(ctx,X,Y,zoom,ring,kind,seed);
  else window.roofDetails(ctx,X,Y,zoom,ring,material,kind,seed,entry);
  assert.deepEqual(state,initial);
  assert.equal(stack.length,0);
  return {marks,clips};
}

const wing=[[0,0],[12,0],[12,6],[5,6],[5,10],[0,10]];
const details=["awning","veranda","tank","solar","patched","vent","woven"];
test("roof details preserve the clipped L and vary by use at close range",()=>{
  const points=wing.map(p=>rotate(p,.74));
  const palettes=new Set();
  for(const kind of details) {
    const art=render(kind,points);
    assert.deepEqual(render(kind,points),art);
    assert.ok(art.marks.length>2,kind);
    assert.ok(art.marks.every(mark=>mark.clip));
    assert.deepEqual(art.clips[0],points.map(([x,y])=>[x-origin[0],y-origin[1]]));
    palettes.add(art.marks.map(m=>m.paint).join());
    assert.equal(render(kind,points,{zoom:.25}).marks.length,0);
  }
  assert.equal(palettes.size,details.length);
  assert.equal(render("plain",points).marks.length,0);
  assert.notDeepEqual(render("patched",points),render("patched",points,{seed:.87}));
});

test("frontage follows a door in the return wall, for either winding",()=>{
  const entry=rotate([5,8],0);
  for (const kind of ["awning","veranda"]) for (const points of [wing,wing.toReversed()]) {
    const {marks}=render(kind,points.map(p=>rotate(p,0)),{entry});
    assert.ok(marks.length);
    for(const [x,y] of marks.flatMap(m=>m.path)) {
      assert.ok(x>=3 && x<5 && y>=6 && y<=10,kind+" at "+[x,y]);
    }
  }
});

test("ridge fixtures stay on the main wing across rotations and vertex starts",()=>{
  for(const flip of [1,-1]) for(const angle of [0,.5,2.1]) for(let i=0;i<6;i++) {
    const points=wing.slice(i).concat(wing.slice(0,i)).map(p=>rotate(p,angle,flip));
    for(const kind of ["tank","solar","vent","patched"]) {
      const {marks}=render(kind,points);
      assert.ok(marks.length);
      for(const [u,v] of marks.flatMap(m=>m.path)) {
        const x=u*Math.cos(angle)+v*Math.sin(angle), y=(v*Math.cos(angle)-u*Math.sin(angle))*flip;
        assert.ok(x>=0 && x<=12 && y>=0 && y<=6,kind+" outside main plane");
        if(kind==="vent") assert.ok(Math.abs(y-3)<.8);
      }
    }
  }
});

test("temporary roofs and shared facilities retain their own shape and frontage",()=>{
  const colors=new Set();
  for (const [kind,w,h] of [["tent",4,4],["tarp",4,5],["core",4,6],["water",3,3],["wash",3,4]]) {
    const angle=.69;
    const points=[[0,0],[w,0],[w,h],[0,h]].map(p=>rotate(p,angle));
    const options={shelter:true};
    const art=render(kind,points,options);
    assert.deepEqual(render(kind,points,options),art);
    const small=render(kind,points,{...options,zoom:1.5});
    assert.ok(small.marks.length>0 && small.marks.length<art.marks.length,kind);
    colors.add(small.marks.map(m=>m.paint).join());
    assert.ok(art.marks.length>8);
    for (const {path,clip,paint} of art.marks) {
      if(!clip) {
        assert.match(paint,/^#[0-9a-f]{6}[0-4][0-9a-f]$/,"only a soft shadow outside bounds");
        continue;
      }
      for(const [u,v] of path) {
        const x=u*Math.cos(angle)+v*Math.sin(angle), y=v*Math.cos(angle)-u*Math.sin(angle);
        assert.ok(x>=-.001 && x<=w+.001 && y>=-.001 && y<=h+.001,kind+" at "+[x,y]);
      }
    }
  }
  assert.equal(colors.size,5);
});

test("ridge vents stop before the hip and the return-wing junction",()=>{
  const wideWing=[[0,0],[12,0],[12,7],[10,7],[10,10],[0,10]];
  for(const order of [wideWing,wideWing.toReversed()]) {
    const {marks}=render("vent",order.map(p=>rotate(p,0)),{seed:.8});
    assert.ok(marks.length);
    // shadeRoof locates the joint at half the second wing width and the
    // hipped end 44% of the main wing depth back from the right wall.
    for(const [x] of marks.flatMap(m=>m.path)) assert.ok(x>=5 && x<=12-.44*7);
  }
});
