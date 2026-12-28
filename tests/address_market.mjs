import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {test} from "node:test";
import {runInNewContext} from "node:vm";

const window = {};
runInNewContext(readFileSync(new URL("../scripts/address_market.js", import.meta.url), "utf8"), {window});
const east = 301916.60347, north = 8857240.20146;

// Keep a vector trace in screen coordinates. No browser or map bundle required.
function draw(unit, zoom=5, x=495, y=315) {
  const marks = [], labels = [], stack = [];
  let state = {x:0, y:0, angle:0, scale:1, fillStyle:"before"};
  function point(u,v) {
    const {x,y,angle,scale} = state;
    const c = Math.cos(angle)*scale, s = Math.sin(angle)*scale;
    return [x+c*u-s*v,y+s*u+c*v];
  }
  const ctx = {
    canvas:{clientWidth:990,clientHeight:720},
    save(){stack.push({...state});}, restore(){state=stack.pop();},
    translate(u,v){[state.x,state.y]=point(u,v);},
    rotate(a){state.angle+=a;},
    scale(u,v){assert.equal(u,v);state.scale*=u;},
    set fillStyle(v){state.fillStyle=v;},
    fillRect(u,v,w,h){marks.push([state.fillStyle,...point(u,v),...point(u+w,v+h)]);},
    fillText(text,u,v){labels.push([text,...point(u,v)]);},
    arc(u,v,r){marks.push(["circle",...point(u,v),r*state.scale]);},
    moveTo(u,v){marks.push(["move",...point(u,v)]);},
    lineTo(u,v){marks.push(["line",...point(u,v)]);},
    beginPath(){}, closePath(){}, fill(){}, stroke(){}, strokeRect(){}, clip(){}, rect(){},
  };
  window.drawMarket(ctx, e=>x+(e-east)*zoom, n=>y+(north-n)*zoom, zoom,east,north,unit);
  assert.equal(stack.length,0);
  assert.deepEqual(state,{x:0,y:0,angle:0,scale:1,fillStyle:"before"});
  return {marks,labels};
}

test("Stall 12 uses the seller's position in marindi/scene.js, with north up",()=>{
  for (const zoom of [2.5,5,12,26]) {
    const {labels} = draw("Stall 12",zoom,420,325);
    assert.deepEqual(labels,[["12",420,325-10*zoom]]);
  }
});

test("another unit never inherits the illustrative position of Stall 12",()=>{
  const roof = draw("");
  assert.deepEqual(roof.labels,[]);
  assert.deepEqual(draw("Stall 1"),roof);
  assert.notDeepEqual(draw("Stall 12").marks,roof.marks);
  assert.deepEqual(draw("Stall 12",.7),draw("",.7));
});

test("market-day details stay inside the perimeter street when panning",()=>{
  const {marks} = draw("Stall 12");
  assert.ok(marks.length>0);
  for (const [,x,y] of marks) {
    assert.ok(Math.abs((x-495)/5)<39);
    assert.ok(Math.abs((y-315)/5-12)<55);
  }
  // Four folding tables keep the scene positions. The fifth clears Island Road.
  for (const [x,z] of [[-8.1,21.5],[-9.5,28],[9,26.5],[13,40],[19.9,14]]) {
    assert.ok(marks.some(([,u,v])=>Math.hypot(u-(495+5*x),v-(315+5*z))<.01));
  }
  assert.deepEqual(draw("Stall 12",5,-500,300).marks,[]);
});

test("the arcades leave room for both walks to the perimeter",()=>{
  const {marks}=draw("",5,0,0);
  const roofs=marks.filter(([color,x,y,a,b])=>color.startsWith("#") &&
    color.length===7 && Math.abs(a-x)>40 && Math.abs(b-y)>40);
  assert.ok(roofs.length>10);
  for (const [start,z,end] of [[0,20,34.16],[15,7.7,-3.12]]) {
    for (let x=start;x<=41;x+=.25) {
      const y=z+(end-z)*(x-start)/(41-start);
      for (const [,a,b,c,d] of roofs) {
        assert.ok(x<Math.min(a,c)/5-.75 || x>Math.max(a,c)/5+.75 ||
          y<Math.min(b,d)/5-.75 || y>Math.max(b,d)/5+.75, "blocked at "+[x,y]);
      }
    }
  }
});
