const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {test} = require("node:test");
const vm = require("node:vm");

const scene = vm.createContext({console});
function load(file) {
  vm.runInContext(readFileSync(join(__dirname, "..", file), "utf8"), scene, {filename: file});
}
load("miniature/vendor/three/three.min.js");
load("marindi/hall.js");
load("marindi/kit.js");
const {THREE} = scene;
const hall = scene.MarindiHall(scene.MarindiKit(THREE));
hall.updateMatrixWorld(true);

test("the named entrance faces the square, with a raised roof over the aisle", () => {
  const sign = hall.children.find(s => s.userData.text === "MARINDI MARKET HALL");
  assert.ok(sign && sign.position.y > 6 && sign.position.z > 17 && sign.geometry.parameters.width > 7);
  const bounds = new THREE.Box3().setFromObject(hall);
  assert.ok(bounds.min.x >= -13.1 && bounds.max.x <= 13.1);
  assert.ok(bounds.min.z >= -18.1 && bounds.max.z <= 18.1);
  function roof(x) {
    const ray = new THREE.Raycaster(new THREE.Vector3(x, 20, 1), new THREE.Vector3(0, -1, 0));
    return ray.intersectObject(hall)[0].point.y;
  }
  assert.ok(roof(0) > 10);
  for (const side of [-1, 1]) {
    assert.ok(roof(side * 4) > roof(side * 8) + 2);
    assert.ok(roof(side * 12) > 4);
  }
});

test("the skylights admit morning sun to the aisle under the central roof", () => {
  const sun = new THREE.Vector3(.65, 1, .5).normalize();
  // Sample between the frame and the central glazing bar.
  for (const z of [-7, -1.2, 4.6, 10.4]) {
    const ray = new THREE.Raycaster(new THREE.Vector3(-1.9, .04, z), sun);
    const hits = ray.intersectObject(hall);
    assert.ok(hits.some(hit => hit.point.y > 8 && hit.object.material.transparent));
    assert.ok(hits.every(hit => !hit.object.castShadow));
  }
});

test("the flight and stall volumes stay clear of all the hall geometry", () => {
  const point = (x, y, z) => new THREE.Vector3(x, y, z);
  const flight = new THREE.Box3(point(-3, .045, -8), point(3, 5.5, 18));
  const stall = new THREE.Box3(point(-3.5, .045, -13.5), point(3.5, 3.8, -8));
  const tri = new THREE.Triangle();
  let triangles = 0;
  hall.traverse(object => {
    if (!object.isMesh) return;
    const {index, attributes: {position}} = object.geometry;
    const n = index ? index.count : position.count;
    const vertex = (target, i) => target.fromBufferAttribute(position, index ? index.getX(i) : i)
      .applyMatrix4(object.matrixWorld);
    for (let i = 0; i < n; i += 3) {
      vertex(tri.a, i);
      vertex(tri.b, i + 1);
      vertex(tri.c, i + 2);
      if (flight.intersectsTriangle(tri) || stall.intersectsTriangle(tri)) {
        assert.fail("Obstruction at " + tri.getMidpoint(point()).toArray());
      }
      triangles++;
    }
  });
  assert.ok(triangles > 0 && triangles < 100000, triangles + " triangles");
});
