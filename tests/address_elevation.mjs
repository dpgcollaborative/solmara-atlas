import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {test} from "node:test";
import {runInNewContext} from "node:vm";

const window={};
runInNewContext(readFileSync(new URL("../scripts/address_elevation.js",import.meta.url),"utf8"),{window});
const home={kind:"house",roof:"metal",form:"hip",wall:"timber",base:"piers",
  finish:"#d88961",detail:"veranda",floors:1,seed:.3};

function draw(profile) {
  const marks=[],stack=[];
  let path=[];
  function point(x,y) {
    assert.ok(x>=0 && x<=340 && y>=0 && y<=130,JSON.stringify({profile,x,y}));
    path.push([x,y]);
  }
  function mark(color,width=0) {
    assert.match(color,/^#[0-9a-f]{6}([0-9a-f]{2})?$/i);
    marks.push([color,width,path]);
  }
  const ctx={
    save(){stack.push({...this});},
    restore(){Object.assign(this,stack.pop());},
    fillStyle:"old",strokeStyle:"old",lineWidth:1,lineCap:"butt",lineJoin:"miter",
    beginPath(){path=[];},closePath(){},moveTo:point,lineTo:point,
    arc(x,y,r){assert.ok(r>0);point(x-r,y-r);point(x+r,y+r);},
    fill(){mark(this.fillStyle);},stroke(){mark(this.strokeStyle,this.lineWidth);},
    fillRect(x,y,w,h){path=[];point(x,y);point(x+w,y+h);mark(this.fillStyle);}
  };
  const initial={...ctx};
  window.elevation(ctx,Object.freeze(profile));
  assert.deepEqual(ctx,initial);
  assert.equal(stack.length,0);
  assert.ok(marks.length>30);
  return JSON.stringify(marks);
}

test("shelters and shared services need no inferred house data",()=>{
  const results=["tent","tarp","core","water","wash"].map(kind=>draw({kind,seed:.6}));
  assert.equal(new Set(results).size,results.length);
});
test("the tank sits above the slab and leaf courses overlap",()=>{
  const marks=JSON.parse(draw({...home,roof:"concrete",form:"flat",base:"slab",detail:"tank"}));
  const tank=marks.find(([fill])=>fill==="#468581")[2];
  assert.ok(tank.every(([x,y])=>x<250 && y<60));
  const leaf=JSON.parse(draw({...home,roof:"thatch",form:"hip",detail:"woven"}));
  assert.ok(leaf.filter(([c,w,p])=>w && p.length===2 && Math.abs(p[0][0]-p[1][0])>70).length>=4);
});
test("stable drawing distinguishes the underlying profile",()=>{
  assert.equal(draw(home),draw({...home}));
  for(const [key,values] of Object.entries({
    kind:["house","shop-house","apartments","farmhouse","terrace house","island house",
      "coastal house","courtyard house","office","service","market","workshop"],
    wall:["open","timber","sheet","woven","masonry"],roof:["metal","tile","thatch","concrete"],
    form:["flat","hip","gable"],base:["slab","piers","stone"],floors:[1,2,3,4,5,6,7,8,9],
    setting:["city","highland","island","farm"],
    detail:["plain","solar","awning","woven","veranda","tank","patched","vent"],
    seed:[0,.99],finish:["#fdfdfa","#3e734f"]
  })) {
    const results=values.map(value=>draw({...home,[key]:value}));
    assert.equal(new Set(results).size,results.length,key);
  }
});
test("fit from raised cottages up to nine-storey towers",()=>{
  for(const floors of [1,2,3,9]) for(const seed of [0,.999]) for(const form of ["gable","flat","hip"])
    for(const roof of ["metal","thatch"]) for(const detail of ["tank","solar","vent","patched"])
      draw({...home,kind:"apartments",floors,seed,form,detail,roof});
});
