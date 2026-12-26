const assert = require("node:assert/strict");
const {test} = require("node:test");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");

const page = vm.createContext({});
for (const name of ["miniature/vendor/three/three.min", "marindi/stall", "marindi/kit"]) {
  vm.runInContext(readFileSync(require.resolve("../" + name + ".js"), "utf8"), page);
}
const {THREE, MarindiKit, MarindiStall} = page;
const stall = MarindiStall(MarindiKit(THREE));
stall.updateMatrixWorld(true);
const meshes = [];
stall.traverse(node => { if (node.isMesh) meshes.push(node); });

test("Corgan Produce fits stall 12 and keeps the signs visible from the aisle", () => {
  const {min, max} = new THREE.Box3().setFromObject(stall, true);
  assert.ok(min.x >= -3.35 && min.y >= -.001 && min.z >= -3.3, min.toArray());
  assert.ok(max.x <= 3.35 && max.y <= 3.8 && max.z <= 2, max.toArray());
  const eye = new THREE.Vector3(.18, 1.55, 4.8);
  for (const text of ["12", "Corgan Produce", "Osnor beans"]) {
    const sign = meshes.find(mesh => mesh.userData.text === text);
    assert.ok(sign, text);
    // Include the upper strokes, which can disappear behind the basket rim.
    for (const fraction of [0, .3]) {
      const point = sign.localToWorld(new THREE.Vector3(0, fraction * sign.geometry.parameters.height, 0));
      const ray = new THREE.Raycaster(eye, point.sub(eye).normalize());
      assert.ok(ray.intersectObjects(meshes, false)[0]?.object === sign, text);
    }
  }
});

test("Elvessa is visible from the aisle and can rest both hands on the counter", () => {
  const eye = new THREE.Vector3(.18, 1.55, 4.8);
  for (const x of [-.19, 0, .19]) {
    for (const y of [1, 1.4, 1.68]) {
      const direction = new THREE.Vector3(x, y, 0).sub(eye);
      const ray = new THREE.Raycaster(eye, direction.clone().normalize(), 0, direction.length());
      assert.equal(ray.intersectObjects(meshes, false).length, 0);
    }
    const down = new THREE.Raycaster(new THREE.Vector3(x, 1.5, .44), new THREE.Vector3(0, -1, 0));
    const surface = down.intersectObjects(meshes, false)[0];
    assert.ok(Math.abs(surface.point.y - .87) < .005);
  }
});

test("fixed display geometry is batched for the flythrough", () => {
  assert.ok(meshes.length <= 8, meshes.length);
  const triangles = meshes.reduce((sum, {geometry}) =>
    sum + (geometry.index ?? geometry.attributes.position).count / 3, 0);
  assert.ok(triangles < 120000, triangles);
});
