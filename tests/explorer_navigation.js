const assert = require("node:assert/strict");
const {test} = require("node:test");
require("../explorer/navigation.js");

const road = {id:"main",name:"Island Road",width:9,points:[[180,500],[180,105],[100,105]]};
const bridge = {x:180,z:260,name:road.name,id:"bridge"};
const home = {address:"4 Orchard Lane",addressId:"d",x:186,z:378,stop:[180,378]};
const house = {ring:[[186,370],[198,370],[198,385],[186,385]],id:"B",addresses:[
  {addressId:"d",address:home.address,entrance:[186,378]}, {addressId:"e",name:"Bakery",address:home.address,entrance:[198,378]}]};
function create() {
  const data = {home,buildings:[house],roads:[road],bridges:[bridge],journeys:{open:{closed:[]},closed:{closed:["bridge"]}}};
  return explorerNavigation(data,{water:(x,z)=>Math.abs(z-260)<14 && Math.abs(x-180)>6},()=>true);
}
test("a journey samples metre distances and continues across repeated nodes and turns",()=>{
  const path = explorerPath([[15,-7],[15,-7],[15,-12],[27,-12]]);
  assert.equal(path.length,17);
  assert.deepEqual(path.at(10),{x:20,z:-12,yaw:Math.PI/2});
  assert.equal(path.at(-9).z,-7);
  assert.equal(path.at(80).x,27);
  assert.equal(path.nearest(21,-10).along,11);
  assert.equal(path.nearest(12,-10).distance,3);
  assert.throws(()=>explorerPath([[0,0],[0,0]]),/length/);
});
test("find a modelled entrance rather than the route stop or a building centroid",()=>{
  const nav = create();
  assert.equal(nav.search("4   orchard")[0].id,"d");
  assert.equal(nav.search("BAKERY")[0].id,"e");
  assert.equal(nav.search("BAKERY")[0].x,198);
  const p = nav.arrival(nav.search("4 orchard")[0]);
  assert.ok(nav.can(p.x,p.z,"walk"));
  assert.ok(Math.abs(p.x-186)<9 && p.x<186);
  assert.equal(nav.search("no such address").length,0);
  assert.equal(nav.pick(190,376).id,"d");
});
test("movement respects footprint, river, market interior, street and square limits",()=>{
  const nav = create();
  assert.equal(nav.can(190,379,"walk"),false);
  assert.equal(nav.can(200,265,"walk"),false);
  assert.equal(nav.can(180,265,"drive"),true);
  assert.equal(nav.can(180,265,"walk",true),false);
  assert.equal(nav.can(180,265,"drive",true),false);
  assert.equal(nav.can(179,340,"drive"),true);
  assert.equal(nav.can(170,340,"drive"),false);
  assert.equal(nav.can(0,0,"drive"),false);
  assert.equal(nav.can(41,0,"drive"),true);
  assert.equal(nav.can(0,-6,"walk"),true);
  assert.equal(nav.can(0,-10,"walk"),false);
  assert.equal(nav.can(13.26,6.75,"walk"),false);
  assert.equal(nav.can(14.8,6.75,"walk"),true);
  assert.equal(nav.can(-501,0,"fly"),false);
  assert.equal(nav.can(190,379,"fly"),true);
  assert.ok(nav.road(168,400).distance===12);
});
test("free steering, running and braking use elapsed seconds and stop before obstructions",()=>{
  const nav = create();
  const p={mode:"walk",x:181,z:379,yaw:Math.PI/2,speed:0};
  for(let i=0;i<80;i++)nav.tick(p,{forward:1,fast:true},.05);
  assert.ok(p.x>184 && p.x<186);
  Object.assign(p,{mode:"drive",x:180,z:300,yaw:0,speed:0});
  for(let i=0;i<75;i++)nav.tick(p,{forward:1},.05,true);
  assert.ok(p.z<290 && p.z>274);
  for(let i=0;i<75;i++)nav.tick(p,{forward:1},.05,false);
  assert.ok(p.z<274);
  nav.tick(p,{turn:.5},.05);
  assert.ok(p.yaw>0);
  for(let i=0;i<65;i++)nav.tick(p,{brake:true},.05);
  assert.equal(p.speed,0);
});
