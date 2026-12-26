const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {test} = require("node:test");
const vm = require("node:vm");

const page = vm.createContext({console});
for (const file of ["miniature/vendor/three/three.min.js", "marindi/kit.js", "marindi/palm.js"]) {
  vm.runInContext(readFileSync(join(__dirname, "..", file), "utf8"), page, {filename: file});
}
const {THREE, MarindiPalm} = page;
const kit = page.MarindiKit(THREE);

test("palms keep their roots at ground level and fit the square", () => {
  for (let seed = 0; seed < 12; seed++) {
    const tree = MarindiPalm(kit, seed);
    const meshes = [];
    tree.traverse(obj => { if (obj.isMesh) meshes.push(obj); });
    assert.equal(meshes.length, 1);
    const {position, normal} = meshes[0].geometry.attributes;
    assert.ok(position.count / 3 <= 2000, `${position.count / 3} triangles`);
    assert.ok(normal.array.every(Number.isFinite));
    const {min, max} = new THREE.Box3().setFromObject(tree, true);
    assert.equal(min.y, 0);
    assert.ok(max.y >= 7 && max.y <= 10, `height ${max.y}`);
    assert.ok(max.x - min.x > 4 && max.z - min.z > 4);
  }
});

test("a palm's shape is repeatable and varies across seeds", () => {
  const shape = seed => MarindiPalm(kit, seed).children.find(obj => obj.isMesh).geometry.attributes.position.array;
  assert.deepEqual(shape(47), shape(47));
  assert.notDeepEqual(shape(47), shape(48));
});
