const assert = require("node:assert/strict");
const {test} = require("node:test");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");

const page = vm.createContext({});
for (const name of ["miniature/vendor/three/three.min", "marindi/kit", "marindi/vehicles"]) {
  vm.runInContext(readFileSync(require.resolve("../" + name + ".js"), "utf8"), page);
}
const {THREE, MarindiKit, MarindiVehicle} = page;
const kit = MarindiKit(THREE);

for (const kind of ["car", "bus", "van"]) {
  test(kind + " has four contact points, a fading shadow and one solid batch", () => {
    const paint = kind === "car" ? "#e46a34" : "#119e81";
    const model = kind === "car" ? MarindiVehicle(kit) : MarindiVehicle(kit, {kind, paint});
    const {min, max} = new THREE.Box3().setFromObject(model, true);
    assert.ok(max.x - min.x <= 2.6 && max.z - min.z <= (kind === "bus" ? 10 : 5.2));
    assert.ok(Math.abs(min.x + max.x) < .02 && Math.abs(min.z + max.z) < .02);
    assert.ok(Math.abs(min.y) < .001);
    const meshes = [];
    model.traverse(node => { if (node.isMesh) meshes.push(node); });
    assert.equal(meshes.length, 2);
    const triangles = meshes.reduce((sum, {geometry}) =>
      sum + (geometry.index ?? geometry.attributes.position).count/3, 0);
    assert.ok(triangles < 1200, triangles);
    const shadow = meshes.find(m => m.material.transparent);
    assert.ok(shadow && !shadow.castShadow && !shadow.material.depthWrite);
    const alpha = shadow.geometry.attributes.color;
    assert.equal(alpha.itemSize, 4);
    const fades = new Set(Array.from({length:alpha.count}, (_, i) => alpha.getW(i)));
    assert.ok(fades.has(0) && fades.size > 2);
    const body = meshes.find(m => !m.material.transparent);
    const {position, color} = body.geometry.attributes;
    const contacts = new Set(), swatches = new Set();
    for (let i=0; i<position.count; i++) {
      if (position.getY(i) < .001) {
        const x = position.getX(i), z = position.getZ(i);
        assert.ok(Math.abs(x) > .5 && Math.abs(z) > 1);
        contacts.add(Math.sign(x) + "," + Math.sign(z));
      }
      swatches.add(new THREE.Color().fromBufferAttribute(color,i).getHexString());
    }
    assert.equal(contacts.size, 4);
    assert.ok(swatches.has(paint.slice(1)));
  });
}
