const assert = require("node:assert/strict");
const {test} = require("node:test");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");

const page = vm.createContext({});
for (const name of ["miniature/vendor/three/three.min","marindi/kit","explorer/navigation",
                    "explorer/frontage","orchard/route","orchard/district","orchard/neighbours"]) {
  vm.runInContext(readFileSync(require.resolve("../"+name+".js"),"utf8"),page);
}
const {THREE:T, MarindiKit, orchardNeighbours, orchardRoute, orchardDistrict:data} = page;
const street = orchardRoute(data);
const build = buildings => orchardNeighbours(T,MarindiKit(T),{...data,buildings},street);
const neighbours = build(data.buildings);
neighbours.updateMatrixWorld(true);

test("the three individually modelled homes are left alone", () => {
  const special = build([street.four,street.six,street.jade]);
  assert.ok(new T.Box3().setFromObject(special).isEmpty());
});

test("only upper walls and roofs receive details, with bounded geometry and draw calls", () => {
  let triangles = 0, draws = 0;
  neighbours.traverse(o => {
    if (!o.isMesh) return;
    const {position,normal,color} = o.geometry.attributes;
    for (const attr of [position,normal,color]) assert.ok(attr.array.every(Number.isFinite));
    triangles += position.count/3;
    draws++;
    const p = new T.Vector3();
    for (let i=0;i<position.count;i++) {
      p.fromBufferAttribute(position,i).applyMatrix4(o.matrixWorld);
      const above = p.y-street.ground(p.x,p.z);
      assert.ok(above >= 2.25 && above < 12.5,above);
    }
  });
  assert.ok(triangles>0 && triangles<50000,triangles);
  assert.ok(draws<=6,draws);
});

test("the Iris Way west elevations show shade, a balcony and occupied roofs towards School Lane", () => {
  for (const label of ["28 Iris Way","30 Iris Way","32 Iris Way"]) {
    const b = data.buildings.find(o=>o.label===label);
    const group = build([b]);
    group.updateMatrixWorld(true);
    const [[x,z],[u,v]] = b.ring;
    const edge = new T.Vector3(u-x,0,v-z).normalize();
    const out = new T.Vector3(-edge.z,0,edge.x);
    const mid = new T.Vector3((x+u)/2,0,(z+v)/2);
    const base = Math.max(...b.ring.map(point=>street.ground(...point)))+.22;
    const buildings = page.orchardSurroundings({buildings:[b]},street);
    const town = page.explorerFrontages(T,{...data,buildings,
      roads:[],journeys:{walk:{points:street.route.points}}},street.ground);
    town.updateMatrixWorld(true);
    function down(scene,offset) {
      const start = mid.clone().addScaledVector(out,offset);
      start.y = base+15;
      return new T.Raycaster(start,new T.Vector3(0,-1,0)).intersectObject(scene)[0]?.point.y;
    }
    const deck = down(town,-.15);
    assert.ok(deck>base+3*b.floors,label);
    assert.ok(down(group,.55)>base+2.25,label+" overhang");
    if ((b.housing?.roof ?? b.roof)==="concrete") {
      const extent = new T.Box3().setFromObject(group,true);
      assert.ok(extent.max.y>deck+1.15,label+" roof");
      assert.ok(Math.abs(down(group,-.007)-deck-.38)<.09,label+" parapet");
    }
  }
});

test("flat roof fixtures follow the housing profile and leave pitched roofs clear", () => {
  for (const label of ["30 Iris Way","32 Iris Way","47 Lime Way","34 Kite Way"]) {
    const b = data.buildings.find(o=>o.label===label);
    function height(roof,housing) {
      const group = build([{...b,roof,housing}]);
      return new T.Box3().setFromObject(group,true).max.y-Math.max(...b.ring.map(p=>street.ground(...p)));
    }
    const without = height("concrete",undefined);
    assert.ok(without>7.7,label);
    assert.equal(height("metal",{roof:"concrete",form:"flat"}),without);
    const pitched = height("concrete",{roof:"metal",form:"hip"});
    assert.ok(pitched>5.7 && pitched<7,label);
  }
});
