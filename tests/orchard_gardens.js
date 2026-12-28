const assert = require("node:assert/strict");
const {test} = require("node:test");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");

const T = vm.runInThisContext(readFileSync(require.resolve("../miniature/vendor/three/three.min.js"), "utf8") + "\nTHREE");
require("../marindi/kit.js");
require("../explorer/navigation.js");
require("../orchard/district.js");
require("../orchard/route.js");
require("../orchard/street.js");
require("../orchard/gardens.js");

const district = orchardDistrict;
const street = orchardRoute(district);
const surface = street.ground;
const {free:clear} = orchardStreet(T,MarindiKit(T),district,street);
const {group,trunks,update} = orchardGardens(T,MarindiKit(T),district,surface,clear);
group.updateMatrixWorld(true);

function ray(origin, target) {
  const place = ([x,h,z]) => new T.Vector3(x,surface(x,z)+h,z);
  const from = place(origin);
  const delta = place(target).sub(from);
  return new T.Raycaster(from,delta.clone().normalize(),0,delta.length()).intersectObject(group);
}

test("Orchard Lane has a low fruiting branch above the visitor and clear sight to number 4", () => {
  const mango = trunks.find(t => Math.hypot(t.x+448.4,t.z+168.72) < .35);
  assert.ok(mango && mango.radius >= .24);
  assert.ok(ray([mango.x-1,.4,mango.z],[mango.x+.8,.4,mango.z]).length);
  assert.ok(ray([-449,1.6,-164],[-444.5,4.2,-165]).length);
  const overhead = ray([-449,1.6,-164],[-444.38,3.39,-167.42]);
  assert.ok(overhead.some(hit => !hit.object.material.alphaTest && hit.point.y>surface(mango.x,mango.z)+2.65));
  for (const x of [-439,-438.36,-437.8]) {
    assert.equal(ray([-449,1.6,-164],[x,1.4,-168.74]).length,0);
  }
  assert.equal(ray([-449,1.6,-164],[-444,1.1,-168.25]).length,0);
  const approach = [-449.3,1.56,-165.42];
  assert.equal(ray(approach,[-443.71,1.84,-169.97]).length,0,"lamp above the bicycle");
  assert.equal(ray(approach,[-444.58,1.07,-168.9]).length,0,"bicycle basket");
});

test("planting follows the route on sloping terrain without blocking walking corridors", () => {
  assert.ok(trunks.length > 100);
  for (const [x,z] of [[-424,-145],[-455,-132],[-486,-142],[-474,-186]]) {
    assert.ok(trunks.some(t => Math.hypot(x-t.x,z-t.z)<15),[x,z]);
  }
  for(const tree of trunks) {
    assert.ok(tree.radius > 0 && tree.radius < .8);
    assert.ok(clear(tree.x,tree.z,tree.radius), JSON.stringify(tree));
  }
  const sparse = orchardGardens(T,MarindiKit(T),district,surface,()=>false);
  assert.ok(sparse.trunks.every(t => Math.abs(t.x+444)<20 && Math.abs(t.z+164)<14));
  const walk = orchardRoute(district);
  walk.trunks.push(...trunks);
  for(let i=0;i<walk.route.length;i+=.5) {
    const {x,z} = walk.route.at(i);
    assert.ok(walk.clear(x,z),i);
  }
});

test("the turn towards School Lane is shaded and palms rise above the Iris Way roofs", () => {
  for(const [x,z] of [[-438.15,-157],[-431,-155],[-430,-171.3]]) {
    assert.ok(trunks.some(t => Math.hypot(x-t.x,z-t.z)<.7),[x,z]);
  }
  assert.ok(trunks.filter(t=>Math.hypot(t.x+415,t.z+175)<4).length>=2);
  const leaves = group.children.filter(o=>o.material.alphaTest);
  assert.ok(leaves.some(o=>{
    const p = o.geometry.attributes.position;
    for(let i=0;i<p.count;i++) {
      if(Math.hypot(p.getX(i)+415,p.getZ(i)+175)<4 && p.getY(i)>surface(-415,-175)+11)return true;
    }
    return false;
  }));
});

test("the garden at number 6 shades the yard and leaves the gate in view", () => {
  assert.ok(trunks.some(t => Math.hypot(t.x+469,t.z+184)<2));
  assert.ok(ray([-471.12,.8,-182.7],[-471.12,.8,-186.5]).some(h=>h.object.material.alphaTest));
  for (const p of [[-473.97,1.43,-187.36],[-473.46,1.31,-186.19],[-472.61,1.5,-188.04]]) {
    assert.equal(ray([-476.68,1.56,-182.96],p).length,0,"view from the orchard path");
  }
});

test("gardens stay within the rendering budget and wind needs no geometry rebuild", () => {
  let triangles = 0;
  const geometry = [];
  group.traverse(mesh=>{
    if(!mesh.isMesh)return;
    const g = mesh.geometry;
    g.computeBoundingSphere();
    assert.ok(Number.isFinite(g.boundingSphere.radius));
    triangles += (g.index?.count ?? g.attributes.position.count)/3 * (mesh.isInstancedMesh ? mesh.count : 1);
    geometry.push(g);
  });
  assert.ok(geometry.length < 95,geometry.length);
  assert.ok(triangles < 400000,triangles);
  const leaves = group.children.find(o => o.material.alphaTest);
  const visible = {uniforms:{},vertexShader:T.ShaderLib.lambert.vertexShader};
  const shadow = {uniforms:{},vertexShader:T.ShaderLib.depth.vertexShader};
  leaves.material.onBeforeCompile(visible);
  leaves.customDepthMaterial.onBeforeCompile(shadow);
  assert.equal(visible.uniforms.sway,shadow.uniforms.sway);
  assert.ok(visible.vertexShader.includes("transformed.xz"));
  assert.ok(shadow.vertexShader.includes("transformed.xz"));
  update(1,false);
  const breeze = visible.uniforms.sway.value;
  update(2,true);
  assert.equal(shadow.uniforms.seconds.value,2);
  assert.ok(shadow.uniforms.sway.value > breeze);
  let i = 0;
  group.traverse(o=>{ if(o.isMesh)assert.equal(o.geometry,geometry[i++]); });
  assert.equal(i,geometry.length);
});
