const assert = require("node:assert/strict");
const {test} = require("node:test");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");

const page = vm.createContext({});
for (const name of ["miniature/vendor/three/three.min", "marindi/kit", "explorer/frontage", "explorer/navigation"]) {
  vm.runInContext(readFileSync(require.resolve("../" + name + ".js"), "utf8"), page);
}
const {THREE, explorerFrontages, explorerFootprintVisible} = page;
const home = {
  id: "home", kind: "housing", address: "4 Orchard Lane, Marindi", addressId: "four",
  ring: [[-440.91,-178.88],[-465.05,-177.46],[-464.52,-168.43],[-439.32,-169.9],[-439.11,-173.02]],
  entrance: [-441.32,-169.78]
};
const flat = () => 0;
const make = (buildings, roads = [], ground = flat) => {
  const scene = explorerFrontages(THREE, {buildings, roads, home: {addressId: "four"}}, ground);
  scene.updateMatrixWorld(true);
  return scene;
};
function cast(scene, from, direction = [0,-1,0]) {
  return new THREE.Raycaster(new THREE.Vector3(...from), new THREE.Vector3(...direction))
    .intersectObject(scene);
}
function house(x, z) {
  return {id: x + "/" + z, kind: "housing",
    ring: [[x-7,z-5],[x-7,z+5],[x+7,z+5],[x+7,z-5]]};
}

test("the market model owns all of the perimeter, including the offset southern road", () => {
  const hidden = [house(0,0), house(52,-40), house(0,78)];
  assert.ok(hidden.every(b => !explorerFootprintVisible(b)));
  assert.ok(explorerFootprintVisible(house(0,-65)));
  const scene = make([...hidden, house(0,-65)]);
  for (const [x,z] of [[0,0],[52,-40],[0,78]]) assert.deepEqual([...cast(scene,[x,20,z])], []);
  assert.ok(cast(scene, [0,20,-65]).length);
});

test("a visitor can see number 4 at the actual off-centre gate beneath a pitched roof", () => {
  const scene = make([home]);
  const number = scene.children.find(o => o.userData.text === "4");
  assert.ok(number);
  const {x,y,z} = number.position;
  assert.ok(Math.hypot(x-home.entrance[0],z-home.entrance[1]) < 1.4);
  assert.equal(cast(scene, [x,y,z+8], [0,0,-1])[0].object, number);
  const peak = cast(scene, [-452,20,-173.6])[0].point.y;
  const eave = cast(scene, [-452,20,-169.4])[0].point.y;
  assert.ok(peak > eave+1 && peak < 7);
  assert.ok(cast(scene, [-452,1.5,-160], [0,0,-1])[0].distance > 8);
});

test("a service sign faces its entrance on sloping terrain", () => {
  const bank = {...house(150,-100), name: "Marindi Community Bank", kind: "centre",
    siteId: "BK-001", entrance: [157,-100]};
  const scene = make([bank], [], (x,z) => x*.02 + z*.04);
  const sign = scene.children.find(o => o.userData.text === bank.name);
  assert.ok(sign);
  const {x,y,z} = sign.position;
  assert.equal(cast(scene, [x+12,y,z], [-1,0,0])[0].object, sign);
  const bounds = new THREE.Box3().setFromObject(scene, true);
  assert.ok(bounds.min.y < -1.34 && bounds.max.y > 2);
});

test("a sector entrance on the opposite wall from the street still opens onto its recorded side", () => {
  const lot = {...house(100,100), address:"12 Sector 08-04, Marindi", entrance:[98,95]};
  const scene = make([lot], [{name:"Road",width:6,points:[[80,111],[120,111]]}]);
  const hit = cast(scene,[98,1.3,90],[0,0,1])[0];
  assert.ok(hit.point.z>96 && hit.point.z<96.5,hit.point.z);
  const door = scene.userData.entrances.get(lot.id);
  assert.ok(Math.hypot(door.x-hit.point.x,door.z-hit.point.z)<.01);
  assert.ok(Math.cos(door.yaw)<-.99);
});

test("supplied roof and floor records determine the height and pitch of generated buildings", () => {
  const lots = ["metal","tile","thatch","concrete"].map((roof,i) => {
    const x = 100+20*i;
    return {...house(x,110),generated:true,roof,floors:i+1,entrance:[x,115],
      address:"8 Sector 08-04, Marindi"};
  });
  lots.push({id:"store",kind:"store",generated:true,address:null,entrance:[191,112],
    roof:"metal",floors:1,ring:[[189,109],[189,112],[193,112],[193,109]]});
  const scene = make(lots);
  const rises = [];
  for (const [i,lot] of lots.slice(0,4).entries()) {
    const x = 100+20*i;
    const eave = cast(scene,[x,25,114.9])[0].point.y;
    const peak = cast(scene,[x,25,110])[0].point.y;
    assert.ok(eave>3*lot.floors && eave<3.5*lot.floors+.5,lot.roof);
    rises.push(peak-eave);
  }
  assert.ok(rises[0]>1 && rises[1]>1 && rises[2]>rises[0] && rises[3]<.1,rises);
  assert.ok(scene.children.every(mesh => !mesh.userData.text));
  assert.ok(cast(scene,[191,10,110])[0].point.y>3);
});

test("a metal roof covers an L-shaped home without extending over the cut-out", () => {
  const scene = make([{id:"elbow",kind:"housing",generated:true,roof:"metal",floors:1,
    ring:[[90,100],[100,100],[100,90],[94,90],[94,93],[90,93]],
    entrance:[100,95]}]);
  const roof = (x,z) => cast(scene,[x,25,z])[0]?.point.y;
  assert.ok(roof(97,96)>roof(99.9,96)+.7);
  assert.equal(roof(91,91),undefined);
});

test("power lines span a road verge and poles stay out of junctions and the carriageway", () => {
  const roads = [
    {id:"r", name:"West Lane", width:6, points:[[-310,150],[-150,150]]},
    {id:"s", name:"River Road", width:9, points:[[-230,130],[-230,170]]}
  ];
  const scene = make([], roads);
  const poles = scene.userData.poles.filter(p => Math.abs(p.z-150)<6).sort((a,b) => a.x-b.x);
  assert.ok(poles.length >= 3);
  for (const {x,z} of poles) {
    assert.ok(Math.abs(z-150)>3.1 && Math.abs(x+230)>4.6);
    assert.ok(cast(scene, [x,20,z])[0].point.y > 5);
  }
  const mid = (poles[0].x+poles[1].x)/2;
  assert.ok(cast(scene, [mid,20,poles[0].z]).some(hit => hit.point.y>4.5));
});

test("nearby lots share deterministic finite static geometry", () => {
  const lots = Array.from({length: 16}, (_,i) => house(90+i%4*17,90+Math.floor(i/4)*13));
  const a = make(lots), b = make(lots);
  assert.ok(a.children.length < lots.length);
  let triangles = 0;
  a.children.forEach((mesh, i) => {
    const g = mesh.geometry;
    for (const name of ["position","color","normal"]) {
      const {array} = g.attributes[name];
      assert.ok(array.every(Number.isFinite));
      assert.deepEqual(array, b.children[i].geometry.attributes[name].array);
    }
    triangles += (g.index?.count ?? g.attributes.position.count)/3;
  });
  assert.ok(triangles > lots.length*100 && triangles < lots.length*1500);
});

test("every district footprint has a roof and no re-entrant corner folds below its foundation", () => {
  vm.runInContext(readFileSync(require.resolve("../explorer/district.js"), "utf8"), page);
  const data = page.explorerDistrict(page.marindiDistrict);
  const scene = explorerFrontages(THREE, data, flat);
  scene.updateMatrixWorld(true);
  const visible = data.buildings.filter(explorerFootprintVisible);
  assert.deepEqual(Array.from(data.buildings.filter(b => !explorerFootprintVisible(b)), b => b.siteId), ["MK-001"]);
  const signs = scene.children.map(o => o.userData.text);
  for (const b of visible) {
    const door = scene.userData.entrances.get(b.id);
    assert.ok(door && Number.isFinite(door.yaw),b.id);
    assert.ok(Math.hypot(door.x-b.entrance[0],door.z-b.entrance[1])<5,b.id);
    if (b.name) assert.ok(signs.includes(b.name),b.name);
    if (b.address?.includes("Orchard Lane")) {
      const plate = scene.children.find(o => o.userData.text === b.address.split(" ")[0]);
      const [x,z] = b.entrance;
      assert.ok(Math.hypot(plate.position.x-x,plate.position.z-z)<1.4,b.address);
    }
    const [x,z] = [0,1].map(i => b.ring.reduce((s,p) => s+p[i],0)/b.ring.length);
    assert.ok(cast(scene,[x,35,z])[0]?.point.y >= 3,b.id);
  }
  const bounds = new THREE.Box3().setFromObject(scene,true);
  assert.ok(bounds.min.y > -.4,bounds.min.y);
  const nav = page.explorerNavigation(data,{water:()=>false},explorerFootprintVisible);
  nav.obstacles.push(...scene.userData.poles);
  const first = nav.doors.find(d => d.building.generated);
  if (data.addressVersion) {
    assert.ok(first);
    const door = scene.userData.entrances.get(first.building.id);
    const {x,z,yaw} = nav.arrival(first,door);
    const hit = cast(scene,[x,1.5,z],[Math.sin(yaw),0,-Math.cos(yaw)])[0];
    assert.ok(Math.hypot(hit.point.x-door.x,hit.point.z-door.z)<.1,first.title);
  }
  const count = scene.children.reduce((sum,{geometry:g}) => sum+(g.index?.count ?? g.attributes.position.count)/3,0);
  assert.ok(count<(data.addressVersion ? 900000 : 550000),count);
});
