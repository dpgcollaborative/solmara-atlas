const assert = require("node:assert/strict");
const {test} = require("node:test");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");

const page = vm.createContext({});
for (const name of ["miniature/vendor/three/three.min", "marindi/kit",
                    "orchard/district", "orchard/houses"]) {
  vm.runInContext(readFileSync(require.resolve("../" + name + ".js"), "utf8"), page);
}
const {THREE: T, MarindiKit, orchardHouses, orchardDistrict: data} = page;
const labels = ["4 Orchard Lane", "6 Orchard Lane", "38 Jade Way"];
const homes = labels.map(label => data.buildings.find(b => b.label === label));
const ground = () => .32;
const {group, blocks} = orchardHouses(T, MarindiKit(T), data, ground);
group.updateMatrixWorld(true);
function first(from, direction) {
  return new T.Raycaster(new T.Vector3(...from), new T.Vector3(...direction).normalize())
    .intersectObject(group)[0];
}
function blocked(x, z, pad) {
  return blocks.some(b => {
    const dx = x - b.x, dz = z - b.z, c = Math.cos(b.yaw), s = Math.sin(b.yaw);
    return Math.abs(dx*c - dz*s) < b.w/2 + pad && Math.abs(dx*s + dz*c) < b.d/2 + pad;
  });
}

test("all three homes admit a visitor along the recorded gate and door approach", () => {
  for (const {path,label} of homes) {
    for (const edge of [0,1]) {
      const [x,z] = path[edge], dx = path[edge+1][0]-x, dz = path[edge+1][1]-z;
      const length = Math.hypot(dx,dz);
      for (let d = edge ? 0 : .46; d <= length; d += .04) {
        assert.ok(!blocked(x+dx*d/length,z+dz*d/length,.4), label+" at "+d);
      }
      const hit = first([x+dx,ground()+1.45,z+dz],[-dx,0,-dz]);
      assert.ok(!hit || hit.distance > length - (edge ? .01 : .38), label);
    }
  }
  assert.ok(blocked(-444,-169,.25), "parked bicycle");
  assert.ok(blocked(-440,-159.1,.2), "Jade Way boundary");
  assert.ok(!blocked(-444,-167.6,.3), "pavement");
});

test("number plates face outwards beside their gates", () => {
  for (const {gate,label} of homes) {
    let sign;
    group.getObjectByName(label).traverse(o => {
      if (o.userData.text === label.split(" ")[0]) sign = o;
    });
    assert.ok(sign,label);
    const p = sign.getWorldPosition(new T.Vector3());
    assert.ok(Math.hypot(p.x-gate[0],p.z-gate[1]) < 1.65,label);
    const normal = sign.getWorldDirection(new T.Vector3());
    const from = p.clone().addScaledVector(normal,.45);
    assert.equal(first(from.toArray(),normal.negate().toArray())?.object === sign,true,label);
  }
});

test("the porch has a pitched canopy, a view inside, and a visible gate number from the lane", () => {
  const height = (x,z) => first([x,12,z],[0,-1,0]).point.y;
  assert.ok(height(-444,-172) > height(-444,-169.35)+.75);
  const window = first([-444,ground()+1.7,-167],[0,0,-1]);
  assert.ok(window.point.z < -169.85, window.point.z);
  let four;
  group.traverse(o => { if (o.userData.text === "4") four = o; });
  const point = four.getWorldPosition(new T.Vector3());
  const from = [-449,ground()+1.65,-164];
  assert.ok(first(from,point.sub(new T.Vector3(...from)).toArray()).object === four);
});

test("static surfaces are finite and batched for a street-level walk", () => {
  let triangles = 0, draws = 0;
  group.traverse(o => {
    if (!o.isMesh) return;
    const {attributes,index} = o.geometry;
    for (const a of Object.values(attributes)) assert.ok(a.array.every(Number.isFinite));
    triangles += (index?.count ?? attributes.position.count)/3;
    draws++;
  });
  assert.ok(triangles < 170000,triangles);
  assert.ok(draws <= 12,draws);
});

test("the side walls leave both Orchard Lane branches and Jade Way open", () => {
  for (const {name,points} of data.roads) {
    if (name !== "Orchard Lane" && name !== "Jade Way") continue;
    for (let i=1;i<points.length;i++) {
      const [x,z] = points[i-1], [u,v] = points[i];
      const n = Math.ceil(Math.hypot(u-x,v-z)/.1);
      for (let j=0;j<=n;j++) {
        const a = x+(u-x)*j/n, b = z+(v-z)*j/n;
        assert.ok(!blocked(a,b,.4), name+" at "+a+", "+b);
      }
    }
  }
});

test("the bicycle and pots have paving back to the wall at number four", () => {
  for (const [x,z] of [[-447.72,-168.15],[-444.52,-169.04],[-443.46,-169.11],[-441.45,-168.07]]) {
    const paving = first([x,ground()+.144,z],[0,-1,0]);
    assert.ok(paving && Math.abs(paving.point.y-ground()-.11)<.016,[x,z].join(", "));
  }
});

test("the timber doors are exposed at the recorded entrances, including the corner of number six", () => {
  for (const {entrance,gate,label} of homes) {
    const [x,z] = gate;
    const hit = first([x,ground()+1.65,z],[entrance[0]-x,0,entrance[1]-z]);
    assert.ok(Math.hypot(hit.point.x-entrance[0],hit.point.z-entrance[1])<.39,label);
    const paint = new T.Color().fromBufferAttribute(hit.object.geometry.attributes.color,hit.face.a);
    assert.ok([0x794834,0x532d22,0x915138].includes(paint.getHex()),label+" "+paint.getHexString());
  }
});

test("the full enamel number and the light inside the bicycle window are visible on approach", () => {
  const view = [-449.3,ground()+1.56,-165.42];
  let plate, lamp;
  group.traverse(o => {
    if (o.userData.text === "4") plate = o;
    if (o.isMesh && o.material.isMeshBasicMaterial && !o.userData.text) lamp = o;
  });
  for (const x of [-.08,.08]) for (const y of [-.1,.1]) {
    const target = plate.localToWorld(new T.Vector3(x,y,0));
    assert.ok(first(view,target.sub(new T.Vector3(...view)).toArray()).object === plate,"enamel plate");
  }
  const position = lamp.getWorldPosition(new T.Vector3());
  assert.ok(first(view,position.sub(new T.Vector3(...view)).toArray()).object === lamp,"pendant");
});

test("the woven basket fits between the bicycle handlebars", () => {
  const bounds = new T.Box3(), v = new T.Vector3(), color = new T.Color();
  group.getObjectByName(labels[0]).traverse(o => {
    const a = o.geometry?.attributes;
    if (!a?.color) return;
    for (let i=0;i<a.color.count;i++) {
      if ([0x88532e,0x4f351d].includes(color.fromBufferAttribute(a.color,i).getHex())) {
        bounds.expandByPoint(v.fromBufferAttribute(a.position,i).applyMatrix4(o.matrixWorld));
      }
    }
  });
  const size = bounds.getSize(v);
  assert.ok(size.x > .31 && size.x < .42 && size.z > .38 && size.z < .46, size.toArray().join(", "));
});

test("the published housing profiles set the principal ridge and finish without moving the gates", () => {
  // Probe in local metres from the registered threshold on each lot.
  function edition(profiles) {
    const buildings = homes.map((b,i)=>({...b,housing:profiles?.[i]}));
    const result = orchardHouses(T,MarindiKit(T),{buildings},ground);
    result.group.updateMatrixWorld(true);
    assert.deepEqual(result.blocks,blocks);
    return (i,x,z) => {
      const {ring,entrance} = buildings[i], j=i===2?0:2;
      const yaw = Math.atan2(ring[j][1]-ring[j+1][1],ring[j+1][0]-ring[j][0]);
      const origin = new T.Vector3(x,10,z).applyAxisAngle(new T.Vector3(0,1,0),yaw)
        .add(new T.Vector3(entrance[0],0,entrance[1]));
      const o = result.group.getObjectByName(labels[i]);
      const h = new T.Raycaster(origin,new T.Vector3(0,-1,0)).intersectObject(o)[0];
      return {y:h.point.y-ground(),color:new T.Color().fromBufferAttribute(
        h.object.geometry.attributes.color,h.face.a).getHex()};
    };
  }
  const original=edition();
  assert.ok(Math.abs(original(0,-7,-3.294).y-5.7)<.1);
  assert.ok(Math.abs(original(1,11,-4.817).y-5.5)<.15);
  assert.ok(Math.abs(original(2,-.674,-3.246).y-4.7)<.15);
  const profiles=[
    {roof:"metal",form:"gable",finish:"#95392e",height_m:5.7},
    {roof:"tile",form:"gable",finish:"#b0684d",height_m:5.5},
    {roof:"tile",form:"gable",finish:"#b15c43",height_m:4.7}
  ].map((p,i)=>homes[i].housing ?? p);
  const revised=edition(profiles);
  for (const [i,x,z] of [[0,-7,-3.294],[1,11,-4.8175],[2,-.674,-3.246]]) {
    const ridge=revised(i,x,z);
    assert.ok(Math.abs(ridge.y-profiles[i].height_m)<.005,labels[i]+" ridge "+ridge.y);
    assert.equal(ridge.color,new T.Color(profiles[i].finish).getHex(),labels[i]);
  }
});
