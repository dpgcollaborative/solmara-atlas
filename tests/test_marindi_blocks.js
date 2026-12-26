const assert = require("node:assert/strict");
const {test} = require("node:test");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");

const page = vm.createContext({});
for (const name of ["miniature/vendor/three/three.min", "marindi/kit", "marindi/blocks"]) {
  vm.runInContext(readFileSync(require.resolve("../" + name + ".js"), "utf8"), page);
}
const {THREE, MarindiKit, MarindiBlocks} = page;
const kit = MarindiKit(THREE);
const lot = {x: 43, y: 7, z: -128, w: 8, h: 6.7, d: 14, yaw: Math.PI/2, wall: "#f7cfa7", roof: "#cc7043"};

test("the rotated lot retains the wall footprint, slope allowance, and pitched roof", () => {
  const town = MarindiBlocks(kit, [lot]);
  const {min, max} = new THREE.Box3().setFromObject(town, true);
  assert.ok(min.x >= lot.x - .62*lot.d && max.x <= lot.x + .62*lot.d);
  assert.ok(min.z >= lot.z - .55*lot.w && max.z <= lot.z + .55*lot.w);
  assert.ok(Math.abs(min.y - lot.y + 3.2) < .001);
  assert.ok(max.y > lot.y + lot.h + 1);
  const v = (x,y,z) => new THREE.Vector3(x,y,z);
  for (const [dx,dz,span] of [[1,0,lot.d], [-1,0,lot.d], [0,1,lot.w], [0,-1,lot.w]]) {
    const probe = y => new THREE.Raycaster(v(lot.x+dx*20, lot.y+y, lot.z+dz*20), v(-dx,0,-dz))
      .intersectObject(town);
    const wall = probe(-1)[0];
    assert.ok(Math.abs(wall.distance - (20 - span/2)) < .001);
    const plaster = new THREE.Color();
    wall.object.getColorAt(wall.instanceId, plaster);
    assert.equal(plaster.getHexString(), lot.wall.slice(1));
    // At the middle of the upper storey every elevation has its own joinery.
    assert.ok(probe(5.2)[0].distance < wall.distance - .025);
  }
  const roof = x => new THREE.Raycaster(v(lot.x, 40, lot.z+x), v(0,-1,0)).intersectObject(town)[0];
  assert.ok(roof(0).point.y > roof(.47*lot.w).point.y + 1);
  const tiles = new THREE.Color();
  roof(0).object.getColorAt(roof(0).instanceId, tiles);
  assert.equal(tiles.getHexString(), lot.roof.slice(1));
});

test("one to three storeys share the geometry budget across the district", () => {
  const lots = Array.from({length: 300}, (_, i) => ({
    ...lot, x: (i%20)*23, z: Math.floor(i/20)*23, yaw: i*.07, h: [3.6,6.7,9.8][i%3]
  }));
  const town = MarindiBlocks(kit, lots);
  let triangles=0, draws=0;
  town.traverse(m => {
    if (!m.isMesh) return;
    draws++;
    triangles += (m.geometry.index || m.geometry.attributes.position).count/3 * (m.count || 1);
    assert.ok(m.geometry.attributes.position.array.every(Number.isFinite));
  });
  assert.ok(draws > 0 && draws <= 14, draws);
  assert.ok(triangles/lots.length < 600, triangles/lots.length);
  assert.equal(MarindiBlocks(kit, []).children.length, 0);
});
