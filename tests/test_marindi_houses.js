const assert = require("node:assert/strict");
const {test} = require("node:test");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");

const page = vm.createContext({});
for (const name of ["miniature/vendor/three/three.min", "marindi/kit", "marindi/houses"]) {
  vm.runInContext(readFileSync(require.resolve("../" + name + ".js"), "utf8"), page);
}
const {THREE, MarindiKit, MarindiHouse} = page;
const kit = MarindiKit(THREE);

test("residences and shophouses fit the street lots and face the square", () => {
  for (const shop of [undefined, "Spices"]) {
    let lastHeight = 0;
    for (const floors of [1, 2, 3]) {
      const house = MarindiHouse(kit, {seed: 51, floors, shop});
      const {min, max} = new THREE.Box3().setFromObject(house, true);
      assert.ok(min.x >= -5 && max.x <= 5 && max.x - min.x > 8);
      assert.ok(min.z >= -6.5 && max.z <= 6.5 && max.z - min.z > 11);
      assert.ok(Math.abs(min.y) < .001 && max.y > lastHeight + 2.8);
      lastHeight = max.y;
      const front = new THREE.Raycaster(new THREE.Vector3(0, 3.13, 9), new THREE.Vector3(0, 0, -1));
      const sign = house.children.find(c => c.userData.text);
      if (shop) {
        assert.equal(sign.userData.text, shop);
        assert.equal(front.intersectObject(house)[0].object, sign);
      } else {
        assert.equal(sign, undefined);
      }
      const roof = (x, z) => new THREE.Raycaster(new THREE.Vector3(x, 20, z), new THREE.Vector3(0, -1, 0))
        .intersectObject(house)[0].point.y;
      assert.ok(roof(0, 0) > roof(0, 5.7) + 1);
      assert.ok(roof(0, 0) > roof(4.2, 0) + 1);
    }
  }
});

test("the seeded streetscape varies across lots and stays inexpensive to repeat", () => {
  const palettes = new Set();
  const wall = new THREE.Raycaster(new THREE.Vector3(1.4, 1.8, -7), new THREE.Vector3(0, 0, 1));
  for (const shop of [undefined, "Textiles"]) for (let seed = 0; seed < 12; seed++) {
    const house = MarindiHouse(kit, {seed, floors: 3, shop});
    assert.equal(house.children.length, shop ? 2 : 1);
    const {position, color} = house.children.find(c => c.material.vertexColors).geometry.attributes;
    const triangles = position.count / 3 + (shop ? 2 : 0);
    assert.ok(triangles < 3000, triangles);
    assert.ok(position.array.every(Number.isFinite));
    const plaster = wall.intersectObject(house)[0];
    palettes.add(new THREE.Color().fromBufferAttribute(color, plaster.face.a).getHex());
    if (seed === 0) {
      const copy = MarindiHouse(kit, {seed, floors: 3, shop});
      const attrs = copy.children.find(c => c.material.vertexColors).geometry.attributes;
      assert.deepEqual(attrs.position.array, position.array);
      assert.deepEqual(attrs.color.array, color.array);
    }
  }
  assert.ok(palettes.size >= 4);
});
