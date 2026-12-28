const assert = require("node:assert/strict");
const {test} = require("node:test");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");

const page = vm.createContext({});
for (const name of ["miniature/vendor/three/three.min", "marindi/kit", "marindi/truck"]) {
  vm.runInContext(readFileSync(require.resolve("../" + name + ".js"), "utf8"), page);
}
const {THREE, MarindiKit, MarindiTruck} = page;
const truck = MarindiTruck(MarindiKit(THREE));
truck.updateMatrixWorld(true);

test("the Osnor truck fits a parking bay and rests on four tyres", () => {
  const {min, max} = new THREE.Box3().setFromObject(truck, true);
  assert.ok(min.x >= -1.19 && max.x <= 1.19);
  assert.ok(min.z >= -2.65 && max.z <= 2.65 && max.z - min.z > 5);
  assert.ok(min.y >= -.001 && max.y > 2 && max.y < 3);
  for (const x of [-.857, .857]) {
    for (const z of [-1.56, 1.56]) {
      const up = new THREE.Raycaster(new THREE.Vector3(x, -.1, z), new THREE.Vector3(0, 1, 0));
      const contact = up.intersectObject(truck)[0];
      assert.ok(Math.abs(contact.point.y) < .001);
    }
  }
});

test("the cab roof stays closed in overhead views", () => {
  for (const [x,z] of [[-.65,.94],[.65,.94],[0,.39],[0,1.49]]) {
    const down = new THREE.Raycaster(new THREE.Vector3(x, 4, z), new THREE.Vector3(0, -1, 0));
    assert.ok(down.intersectObject(truck)[0].point.y > 2.2);
  }
});

test("the loaded flatbed faces +Z, carries its origin on both sides and stays batched", () => {
  const meshes = [];
  truck.traverse(node => { if (node.isMesh) meshes.push(node); });
  for (const side of [-1, 1]) {
    const sideView = new THREE.Raycaster(new THREE.Vector3(3*side, 1.17, .85), new THREE.Vector3(-side, 0, 0));
    assert.equal(sideView.intersectObject(truck)[0].object.userData.text, "OSNOR");
    for (const z of [-2, -1.19, -.38]) {
      const down = new THREE.Raycaster(new THREE.Vector3(.51*side, 4, z), new THREE.Vector3(0, -1, 0));
      assert.ok(down.intersectObject(truck)[0].point.y > 1.42);
    }
  }
  const triangles = meshes.reduce((sum, {geometry}) =>
    sum + (geometry.index ?? geometry.attributes.position).count / 3, 0);
  assert.ok(triangles <= 8000, triangles);
  assert.ok(meshes.length <= 3, meshes.length);
});
