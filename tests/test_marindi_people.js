const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {test} = require("node:test");
const vm = require("node:vm");

const page = vm.createContext({console});
for (const file of ["miniature/vendor/three/three.min.js", "marindi/people.js", "marindi/kit.js"]) {
  vm.runInContext(readFileSync(join(__dirname, "..", file), "utf8"), page, {filename: file});
}
const {THREE, MarindiPerson} = page;
const kit = page.MarindiKit(THREE);

function pose(person, time, greet) {
  person.update(time, greet);
  person.group.updateMatrixWorld(true);
  const matrices = [];
  person.group.traverse(obj => {
    if (obj.isMesh) matrices.push(...obj.matrixWorld.elements);
  });
  assert.ok(matrices.length && matrices.every(Number.isFinite));
  return matrices;
}

function budget(person, triangles, calls) {
  let count = 0, draws = 0;
  person.group.traverse(obj => {
    if (!obj.isMesh) return;
    count += (obj.geometry.index ?? obj.geometry.attributes.position).count / 3;
    draws++;
  });
  assert.ok(count <= triangles, `${count} triangles`);
  assert.ok(draws <= calls, `${draws} draws`);
  const {min, max} = new THREE.Box3().setFromObject(person.group, true);
  assert.ok(Math.abs(min.y) < .02 && max.y > 1.5 && max.y < 1.9);
}

test("Elvessa rests her hand by the counter, raises it and waves on cue", () => {
  const elvessa = MarindiPerson(kit, {hero: true});
  const hand = elvessa.group.getObjectByName("waving hand");
  function wrist(time, amount) {
    pose(elvessa, time, amount);
    return hand.getWorldPosition(new THREE.Vector3());
  }
  const rest = wrist(0, false);
  budget(elvessa, 30000, 16);
  assert.ok(rest.y > .89 && rest.y < 1.05 && rest.z > .26);
  const middle = wrist(0, .5);
  const raised = wrist(0, true);
  assert.ok(middle.y > rest.y && middle.y < raised.y && raised.y > 1.32);
  assert.ok(raised.distanceTo(wrist(.21, true)) > .015);
  const frame = pose(elvessa, 3.2, .8);
  pose(elvessa, 40, 0);
  assert.deepEqual(pose(elvessa, 3.2, .8), frame);
});

test("both eyes close together during a short blink", () => {
  const person = MarindiPerson(kit, {hero: true});
  const eyes = person.group.getObjectsByProperty("name", "eye");
  assert.equal(eyes.length, 2);
  for (const [t, open] of [[1, true], [1.15, false], [1.3, true]]) {
    person.update(t, .7);
    for (const eye of eyes) assert.equal(eye.visible, open);
  }
});

test("shoppers can share a walkway with independently moving vendors", () => {
  for (let seed = 0; seed < 12; seed++) {
    const options = {seed, walk: !!(seed % 2)};
    const extra = MarindiPerson(kit, options);
    extra.group.position.z = 8;
    const first = pose(extra, 0);
    budget(extra, 2000, 9);
    assert.notDeepEqual(pose(extra, .3), first);
    assert.equal(extra.group.position.z, 8);
    const replay = MarindiPerson(kit, options);
    replay.group.position.z = 8;
    assert.deepEqual(pose(replay, 0), first);
  }
});

test("idle shoppers examine the goods and vendors offer them across the counter", () => {
  let baskets = 0;
  const heights = [];
  for (let seed = 1; seed <= 20; seed++) {
    const shopper = MarindiPerson(kit, {seed});
    const vendor = MarindiPerson(kit, {seed, vendor: true});
    assert.notDeepEqual(pose(shopper, 0), pose(vendor, 0));
    if (shopper.group.getObjectByName("market bag")) baskets++;
    assert.equal(vendor.group.getObjectByName("market bag"), undefined);
    for (const actor of [shopper, vendor]) {
      budget(actor, 2000, 9);
      heights.push(new THREE.Box3().setFromObject(actor.group, true).max.y);
      const hand = actor.group.getObjectByName("gesturing hand");
      const positions = [];
      for (let t = 0; t < 5; t += .25) {
        actor.update(t);
        positions.push(hand.getWorldPosition(new THREE.Vector3()));
      }
      assert.ok(positions.some(p => p.z > .23 && p.y > (actor === vendor ? 1.15 : .94)));
      assert.ok(positions.some(p => p.distanceTo(positions[0]) > .08));
    }
  }
  assert.ok(baskets > 4 && baskets < 20);
  assert.ok(Math.max(...heights) - Math.min(...heights) > .21);
});
