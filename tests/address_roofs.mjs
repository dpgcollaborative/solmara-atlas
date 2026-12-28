// Inspect the actual drawing commands before canvas clipping can hide bad joins.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {runInNewContext} from "node:vm";

const source=await readFile(new URL("../scripts/address_view.html",import.meta.url),"utf8");
const lookup=source.match(/<script id="lookup">([\s\S]+?)<\/script>/)[1];
const section=(start,end)=>source.slice(source.indexOf("function "+start+"("),source.indexOf("function "+end+"("));
const zoom=2, X=x=>zoom*x, Y=y=>-zoom*y;
let paths,faces,lines,point;
const ctx={
  save(){},restore(){},clip(){},closePath(){},
  transform(a,b,c,d,e,f){point=(x,y)=>[(x*a+y*c+e)/zoom,-(x*b+y*d+f)/zoom];},
  translate(x,y){const prev=point;point=(u,v)=>prev(u+x,v+y);},
  rotate(a){const c=Math.cos(a),s=Math.sin(a),prev=point;point=(x,y)=>prev(c*x-s*y,s*x+c*y);},
  beginPath(){paths=[];},
  moveTo(x,y){paths.push([point(x,y)]);},
  lineTo(x,y){paths.at(-1).push(point(x,y));},
  fill(){faces.push(...paths);},
  stroke(){lines.push(...paths);}
};
const api=runInNewContext([lookup,section("trace","area"),
  section("borderGarden","parcel"),
  "({shadeRoof,inside,clearance,gardenPlan})"].join("\n"),{zoom,X,Y,ctx});
function draw(ring,seed) {
  faces=[];lines=[];point=(x,y)=>[x/zoom,-y/zoom];
  api.shadeRoof(ring.flat(),"metal",seed);
}
function area(poly) {
  return Math.abs(poly.reduce((sum,[x,y],i)=>{
    const [u,v]=poly[(i+1)%poly.length];
    return sum+x*v-y*u;
  },0)/2);
}
function checkWing(w,h,a,b,direction,angle,seed) {
  const c=Math.cos(angle),s=Math.sin(angle);
  const poly=[[0,0],[w,0],[w,b],[a,b],[a,h],[0,h]].map(([x,y])=>
    [300000+x*c-y*s*direction,8850000+x*s+y*c*direction].map(n=>Math.round(n*100)/100));
  for(let i=0;i<6;i++) {
    const ring=poly.slice(i).concat(poly.slice(0,i));
    draw(ring,seed);
    const [x,y]=poly[3];
    assert.ok(lines.flat().some(([u,v])=>Math.hypot(u-x,v-y)<.04),"valley meets the inside corner");
    assert.ok(Math.abs(faces.reduce((sum,face)=>sum+area(face),0)-area(poly))<.6,"facets cover the two wings");
    for (const [u,v] of lines.flat()) assert.ok(api.clearance(u,v,ring.flat(),true)<.04,"ridge stays on roof");
  }
}
for(const direction of [1,-1]) for(const angle of [0,.38,1.1,2.4,4.7]) {
  checkWing(14,11,8,7,direction,angle,.71);
  checkWing(9,15,7,10,direction,angle,.20);
  checkWing(13,13,9,11,direction,angle,.89);
}
const styles=new Set();
for(let i=0;i<20;i++) {
  draw([[2,2],[5,11],[17,7],[14,-2]],i/20);
  styles.add(faces.length);
}
assert.ok(styles.has(2) && styles.has(4),"gable and hip roofs");

const yard=[0,0,18,0,18,15,12,21,0,21],wall=[4,5,14,5,14,16,4,16],gate=[8,5,8,0];
const boundary=yard.concat(yard.slice(0,2));
const lot={building:["id",wall,yard,"housing"],entrances:[gate],structures:[wall]};
const sizes=new Set(),lengths=new Set();
for(let i=0;i<100;i++) {
  const input={...lot,seed:i/100};
  const plants=api.gardenPlan(input);
  assert.deepEqual(plants,api.gardenPlan(input));
  for(const {x,y,r,length} of plants) {
    assert.ok(api.inside(x,y,yard) && api.clearance(x,y,boundary)>=r,"whole planting clears the trimmed parcel");
    assert.ok(api.clearance(x,y,wall,true)>=r && api.clearance(x,y,gate)>=r+.5,"planting clears structures and paths");
    if(length) lengths.add(length);
    else sizes.add(r);
  }
}
assert.ok(lengths.size>5 && sizes.size>5,"varied crop beds and shrubs");
console.log("Roof joints, gables, garden variety and clearances passed");
