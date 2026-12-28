const assert = require("node:assert/strict");
const {test} = require("node:test");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");

const page = vm.createContext({});
for (const name of ["miniature/vendor/three/three.min", "marindi/kit", "marindi/bridge"]) {
  vm.runInContext(readFileSync(require.resolve("../" + name + ".js"), "utf8"), page);
}
const {THREE, MarindiKit, MarindiBridge} = page;
const kit = MarindiKit(THREE);

for (const options of [undefined, {length: 116, width: 17}]) {
  const {length = 92, width = 14} = options ?? {};
  test("the " + length + " m bridge connects both banks and leaves the channel open", () => {
    const bridge = MarindiBridge(kit, options);
    bridge.updateMatrixWorld(true);
    const {min, max} = new THREE.Box3().setFromObject(bridge, true);
    assert.ok(Math.abs(min.z + length/2) < .15 && Math.abs(max.z - length/2) < .15);
    assert.ok(Math.abs(min.x + width/2) < .75 && Math.abs(max.x - width/2) < .75);
    assert.ok(max.y > 10);
    const channel = new THREE.Raycaster(new THREE.Vector3(-width, 1, 0), new THREE.Vector3(1, 0, 0));
    assert.equal(channel.intersectObject(bridge).length, 0);
    const clearance = new THREE.Raycaster(new THREE.Vector3(0, 4.12, -length/2), new THREE.Vector3(0, 0, 1));
    assert.equal(clearance.intersectObject(bridge).length, 0);
    for (const side of [-1, 1]) {
      // Check immediately outside the joints, where a centred tilted slab can
      // leave a narrow dip between the sloping approach and the flat section.
      const joint = new THREE.Raycaster(new THREE.Vector3(.36, 5, side*(length/4+.003)),
        new THREE.Vector3(0, -1, 0));
      assert.ok(joint.intersectObject(bridge)[0].point.y > 3.998);
      let previous = 0;
      for (let i=0; i<=32; i++) {
        const z = side*(length/2-.02)*(1-i/32);
        const down = new THREE.Raycaster(new THREE.Vector3(.36, 5, z), new THREE.Vector3(0, -1, 0));
        const height = down.intersectObject(bridge)[0]?.point.y;
        if (i===0) assert.ok(Math.abs(height) < .04, height);
        assert.ok(height >= previous-.001 && height-previous < .43, height);
        previous = height;
      }
      assert.ok(Math.abs(previous-4) < .05);
    }
    let triangles = 0, meshes = 0;
    bridge.traverse(node => {
      if (!node.isMesh) return;
      meshes++;
      triangles += (node.geometry.index ?? node.geometry.attributes.position).count/3;
    });
    assert.ok(triangles < 12000 && meshes < 8, {triangles, meshes});
  });
}
