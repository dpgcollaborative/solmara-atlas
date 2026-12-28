// Y is up. Feet are at the origin and people face +Z. Bake the costume and
// details into each moving part separately so crowds stay inexpensive to draw.
globalThis.MarindiPerson = function (kit, {hero = false, seed = 0, walk = false, vendor = false} = {}) {
  const {sin, cos, PI} = Math;
  const {mesh, finish} = kit;
  const point = (x, y, z) => new THREE.Vector3(x, y, z);
  const up = point(0, 1, 0);
  const group = new THREE.Group();
  const random = kit.random(seed);
  const sides = [-1, 1];

  function part(parent, x = 0, y = 0, z = 0) {
    const node = new THREE.Group();
    node.position.set(x, y, z);
    parent.add(node);
    return node;
  }

  const oval = kit.sphere;

  // Sew elliptical cross sections together from hem to collar. Offset the
  // centre of a ring in depth to shape the drape, chin and cheekbones.
  function loft(parent, color, rows, sides = 16, pleats = 0) {
    const vertices = [], indices = [];
    for (const [y, rx, rz, z = 0] of rows) {
      const first = vertices.length / 3;
      for (let i = 0; i < sides; i++) {
        const a = i * 2 * PI / sides, r = 1 + pleats * cos(8 * a);
        vertices.push(rx * r * sin(a), y, z + rz * r * cos(a));
        if (!first) continue;
        const j = first + i, k = first + (i + 1) % sides;
        indices.push(j - sides, k - sides, j, j, k - sides, k);
      }
    }
    const shape = new THREE.BufferGeometry();
    shape.setAttribute("position", new THREE.Float32BufferAttribute(vertices, 3));
    shape.setIndex(indices);
    shape.computeVertexNormals();
    return mesh(parent, color, shape);
  }

  function cord(parent, color, radius, path, steps = 10) {
    const curve = new THREE.CatmullRomCurve3(path.map(p => point(...p)));
    return mesh(parent, color, new THREE.TubeGeometry(curve, steps, radius, 6));
  }

  function shopper() {
    const skin = ["#87432f", "#b56140", "#d88c59", "#733f31", "#aa5a39"][seed % 5];
    const hair = seed % 9 === 6 ? "#afa599" : "#34232b";
    const shirt = ["#ce6040", "#167779", "#e7a433", "#8584b5", "#e9c999", "#507b4f", "#b75367"][seed % 7];
    const cloth = ["#34485b", "#423352", "#49574c", "#935341"][seed % 4];
    const phase = random() * PI * 2 + seed * 2.4;
    const size = .922 + .18 * random();
    const style = Math.floor(random() * 7);
    const skirt = !walk && random() < .43;
    const lead = random() > .5 ? 1 : -1;
    const bag = !vendor && random() < .62;
    const sample = !walk && random() < (vendor ? .7 : .36);
    const pace = 1.1 + random() * .91;
    const reach = random();
    const body = part(group);
    const legs = part(group);
    group.scale.set(size * (.88 + .21 * random()), size, size);

    const hem = skirt || vendor ? [.866, .159, .118] : [.725, .228, .178];
    loft(body, shirt, [hem, [.95, .18, .13], [1.22, .21, .134],
      [1.31, .19, .094], [1.36, .061, .07]], 10);
    loft(body, skin, [[1.32, .058, .06], [1.45, .053, .057]], 8);
    if (vendor) {
      loft(body, cloth, [[.66, .227, .171], [.96, .189, .142], [1.207, .173, .158]], 10);
      loft(body, "#ffe3a2", [[.909, .2, .15], [.934, .197, .149]], 10);
      for (const s of sides) {
        kit.beam(body, cloth, [s * .114, 1.18, .119], [s * .106, 1.353, .052], .037, .025);
      }
    } else if (seed % 3 === 1) {
      loft(body, "#ffdda0", [[.981, .19, .134], [1.01, .194, .134]], 10);
      loft(body, cloth, [[1.016, .194, .135], [1.064, .2, .137]], 10);
    }
    finish(body);
    if (skirt) {
      loft(legs, cloth, [[.18, .26, .21], [.73, .221, .17], [.926, .194, .147]], 10);
      loft(legs, shirt, [[.22, .262, .211], [.255, .257, .207]], 10);
    }
    const head = part(body, 0, 1.49);
    oval(head, skin, 0, .007, .01, .112, .141, .111, 10);
    oval(head, hair, 0, .075, -.012, .126, .105, .13, 10);
    if (style === 0) {
      loft(head, "#eebd6e", [[.074, .225, .231], [.09, .123, .126], [.18, .101, .112], [.19, 0, 0]], 10);
      loft(head, cloth, [[.091, .124, .123], [.116, .117, .12]], 10);
    } else if (style === 1 || style === 2) {
      oval(head, hair, 0, style === 1 ? .132 : -.016, -.104, .09, .084, .093);
      if (style === 1) loft(head, shirt, [[.049, .128, .136], [.084, .129, .13]], 10);
    } else if (style === 3) {
      oval(head, shirt, 0, .094, -.014, .146, .118, .151, 9);
      loft(head, "#ffe3a2", [[.043, .137, .142], [.073, .152, .153]], 10).rotation.z = .14;
    } else if (style === 4) {
      oval(head, hair, 0, .001, -.101, .129, .192, .096);
    } else if (style === 5) {
      oval(head, cloth, 0, .096, -.003, .13, .096, .133);
      oval(head, cloth, 0, .061, .12, .11, .012, .094, 6);
    }
    oval(head, skin, 0, -.024, .113, .018, .021, .02, 6);
    for (const s of sides) {
      oval(head, "#ffefd2", s * .047, .002, .111, .018, .013, .006, 6);
      oval(head, "#34232b", s * .047, .002, .116, .011, .012, .006, 6);
      oval(head, skin, s * .109, -.01, .01, .019, .027, .019, 6);
    }
    cord(head, "#60252a", .004, [[-.03, -.049, .105], [0, -.057, .109], [.03, -.048, .105]], 5);
    finish(head);
    const limbs = sides.map(s => {
      const arm = part(body, s * .204, 1.26);
      const thigh = part(legs, s * .095, .79);
      if (!walk) thigh.rotation.y = s * .18;
      const gesturing = !walk && s === lead;
      const carrying = bag && s !== lead;
      arm.rotation.z = s * (carrying ? .27 : .12);
      loft(arm, shirt, [[-.212, .073, .082], [-.02, .09, .092], [.055, .052, .055], [.065, 0, 0]], 7);
      loft(arm, skin, [[-.294, .053, .053], [-.19, .057, .057]], 7);
      oval(arm, skin, 0, -.294, 0, .054, .052, .054, 6);
      const elbow = part(arm, 0, -.294);
      elbow.rotation.order = "YXZ";
      elbow.rotation.x = -.35;
      loft(elbow, skin, [[-.231, .034, .032], [-.052, .055, .053], [0, .053, .053]], 7);
      const hand = part(elbow, 0, -.255);
      oval(hand, skin, 0, 0, 0, .04, .068, .037, 6);
      if (gesturing) {
        hand.name = "gesturing hand";
        if (sample) oval(hand, seed % 2 ? "#ea4a27" : "#f6b936", 0, -.017, .077, .061, .064, .061, 7);
      }
      if (!walk) finish(elbow);
      finish(arm);
      let tote;
      if (carrying) {
        tote = part(hand);
        tote.name = "market bag";
        const woven = seed % 2;
        const color = woven ? "#d99945" : "#ffe7b0";
        loft(tote, color, [[-.4, .097, .127], [-.144, .123, .18], [-.14, 0, 0]], 8);
        loft(tote, woven ? "#a75026" : shirt, [[-.22, .12, .17], [-.174, .124, .18]], 8);
        cord(tote, "#874225", .014, [[0, -.15, -.145], [0, .013, 0], [0, -.15, .145]], 6);
        finish(tote);
      }
      loft(thigh, cloth, [[-.411, .075, .075], [-.09, .094, .10], [.022, .082, .091]], 8);
      if (walk) finish(thigh);
      const shin = part(thigh, 0, -.383);
      loft(shin, cloth, [[-.36, .057, .064], [-.021, .076, .075], [.032, .075, .078]], 8);
      oval(shin, "#49363a", 0, -.358, .044, .073, .051, .132, 8);
      if (walk) finish(shin);
      return {arm, elbow, tote, thigh, shin, s};
    });
    if (!walk) finish(legs);
    function update(t) {
      const beat = t * 5.55 + phase;
      const talk = t * pace + phase;
      const offer = (.5 + .5 * sin(talk)) ** 2;
      const bob = walk ? -.010 * cos(beat) ** 2 : 0;
      body.position.y = bob;
      body.rotation.y = walk ? .095 * cos(beat) : lead * (.13 * offer - .1 * reach);
      if (!walk) {
        // Shift weight about the hips while keeping both feet planted.
        body.rotation.z = lead * (.071 - .106 * reach + .028 * sin(talk));
        body.position.x = .795 * sin(body.rotation.z);
      }
      head.position.y = 1.49 + .005 * sin(2 * t + phase);
      head.rotation.y = (walk ? .1 : .35) * sin(t * .93 + phase);
      head.rotation.x = walk ? 0 : .16 * (1 - offer) + .065 * sin(talk * 2);
      head.rotation.z = walk ? 0 : lead * .091 * sin(talk * .6);
      for (const {arm, elbow, tote, thigh, shin, s} of limbs) {
        const stride = s * cos(beat);
        if (walk) {
          arm.rotation.x = .26 * stride;
        } else if (s === lead) {
          arm.rotation.x = vendor ? -.58 - .12 * reach - .26 * offer : -.15 - reach * .54 - .17 * offer;
          elbow.rotation.x = -(vendor ? 1.27 : .93) - .59 * offer - .12 * cos(2 * talk);
          elbow.rotation.y = -s * (.28 + .36 * reach - .26 * offer);
        } else {
          arm.rotation.x = .045 + .11 * cos(talk);
          elbow.rotation.x = tote ? -.36 : -.42 - 1.15 * reach - .23 * cos(talk);
          elbow.rotation.y = tote ? 0 : -s * .57;
        }
        // Keep the handle attached to the palm and let the bag hang vertically.
        if (tote) tote.quaternion.copy(body.quaternion).multiply(arm.quaternion).multiply(elbow.quaternion).invert();
        thigh.position.y = .79 + bob;
        thigh.rotation.x = walk ? -.29 * stride - .16 * Math.max(0, -s * sin(beat)) : 0;
        shin.rotation.x = walk ? .47 * Math.max(0, -s * sin(beat)) : 0;
      }
    }
    update(0);
    return {group, update};
  }

  if (!hero) return shopper();

  const skin = "#ad5839", lip = "#8b342c", hair = "#291b28", ink = "#2c1720";
  const blouse = "#ffb625", teal = "#087679", jade = "#42c5ad", gold = "#ffc552";
  const coral = "#e54738", cream = "#fff1bd";
  const body = part(group);
  const head = part(group, 0, 1.524, .029);
  const closedLids = part(group);
  const eyes = [];

  function face() {
    loft(head, skin, [
      [-.14, 0, 0, .034], [-.135, .033, .045, .031], [-.119, .061, .066, .025],
      [-.095, .084, .087, .012], [-.074, .099, .099, .006], [-.045, .114, .11],
      [-.025, .118, .11], [0, .117, .106], [.027, .118, .113, -.004],
      [.063, .119, .115, -.008], [.115, .102, .106, -.015], [.155, 0, 0]
    ], 36);
    oval(head, skin, 0, -.024, .104, .015, .034, .014, 12);
    oval(head, "#b96040", 0, -.042, .114, .023, .017, .017, 12);
    for (const s of sides) {
      oval(head, skin, s * .116, -.03, 0, .024, .035, .02, 10);
      oval(head, "#893e2d", s * .122, -.032, .014, .012, .02, .008);
      oval(head, gold, s * .122, -.055, .015, .009, .009, .009);
      mesh(head, gold, new THREE.TorusGeometry(.019, .0036, 6, 16), s * .122, -.075, .015);
      oval(head, jade, s * .122, -.095, .016, .007, .01, .006);
      oval(head, skin, s * .016, -.046, .111, .013, .01, .012);
      oval(head, "#703125", s * .013, -.051, .122, .006, .003, .003);
      const eye = part(group);
      eye.name = "eye";
      eye.position.set(s * .048, -.002, .096);
      eye.rotation.y = s * .36;
      const lid = part(closedLids, ...eye.position.toArray());
      lid.rotation.copy(eye.rotation);
      cord(lid, ink, .003, [[-s * .029, -.003, .005], [0, -.007, .005], [s * .03, -.001, .004]]);
      oval(eye, "#fff3de", 0, 0, 0, .031, .019, .012, 16);
      oval(eye, "#602e1c", -s * .002, 0, .009, .0155, .017, .0065, 14);
      oval(eye, "#21131b", -s * .002, .001, .012, .0116, .014, .005, 12);
      oval(eye, "#ffffff", -.006, .007, .016, .0045, .0045, .002);
      oval(eye, cream, .004, -.006, .017, .0018, .0018, .001, 6);
      cord(eye, ink, .0031, [[-s * .03, -.002, .004], [-s * .014, .015, .008],
        [s * .006, .018, .008], [s * .027, .009, .006], [s * .037, .012, .003]]);
      cord(head, hair, .005, [[s * .022, .031, .109], [s * .05, .041, .1],
        [s * .07, .04, .086], [s * .084, .031, .075]]);
      for (let i = 0; i < 3; i++) {
        const x = .055 + .009 * i;
        oval(head, "#88422b", s * x, -.038 + (i % 2) * .006, .111 * Math.sqrt(1 - (x / .116) ** 2), .002, .002, .002, 6);
      }
      finish(eye);
      eyes.push(eye);
    }

    // Smile follows the contour of the cheeks. Nest the lip, mouth and teeth
    // in shallow arcs so the expression still reads from a high approach.
    const smile = [[-.047, -.067, .092], [-.027, -.078, .1], [0, -.083, .104],
      [.027, -.079, .1], [.045, -.069, .093]];
    cord(head, lip, .006, smile, 16);
    oval(head, "#b84237", 0, -.088, .104, .03, .008, .007, 14);
    cord(head, "#571d27", .005, smile.map(([x, y, z]) => [x * .94, y + .003, z + .003]), 16);
    cord(head, "#fff4df", .0035, smile.map(([x, y, z]) => [x * .74, y + .006, z + .006]), 16);
  }

  function hairAndScarf() {
    oval(head, hair, 0, .067, -.034, .139, .144, .143, 18);
    oval(head, hair, -.014, .145, -.081, .123, .1, .123, 14);
    const curls = [hair, "#35202a", "#482733", "#381e29"];
    for (let i = 0; i < 54; i++) {
      const a = i * 2.4, r = .024 + .02 * random();
      const y = i / 53, d = Math.sqrt(1 - y * y);
      oval(head, curls[i % 4], -.015 + .114 * d * sin(a), .129 + .103 * y,
        -.072 + .115 * d * cos(a), r, r, r);
    }
    for (let i = 0; i < 22; i++) {
      const a = i * 2 * PI / 22;
      oval(head, curls[i % 4], .118 * sin(a), .014 + .082 * cos(a),
        -.016 + .116 * cos(a), .026, .033, .027);
    }
    const scarf = part(head, 0, .094, -.019);
    scarf.rotation.set(.078, 0, .065);
    loft(scarf, coral, [[-.031, .133, .143], [-.02, .143, .149],
      [.016, .144, .152], [.035, .137, .146]], 32);
    for (const y of [-.023, .024]) {
      loft(scarf, gold, [[y - .003, .1445, .152], [y + .003, .1445, .152]], 32);
    }
    for (let i = -6; i <= 6; i++) {
      const a = i * .235;
      const petal = oval(scarf, i % 2 ? cream : gold, .144 * sin(a), 0, .152 * cos(a),
        .006, .015, .003, 6);
      petal.rotation.set(0, a, i % 2 ? .6 : -.6, "YXZ");
    }
    oval(scarf, coral, -.089, .015, .119, .034, .032, .027, 10);
    oval(scarf, coral, -.117, .048, .11, .03, .065, .018, 10).rotation.z = .73;
    oval(scarf, "#ff6747", -.071, .052, .123, .021, .051, .014, 10).rotation.z = -.45;
    oval(scarf, gold, -.089, .016, .144, .01, .01, .006);
  }

  function outfit() {
    for (const s of sides) {
      oval(body, "#67362d", s * .109, .047, .035, .078, .047, .141, 10);
      loft(body, skin, [[.047, .052, .054], [.38, .076, .075]], 10).position.x = s * .109;
    }
    loft(body, "#174653", [[.177, .259, .21], [.24, .26, .21], [.77, .224, .172], [.91, .195, .16]], 32, .032);
    loft(body, teal, [[.249, .261, .211], [.274, .258, .21]], 32, .032);
    loft(body, skin, [[1.274, .087, .08], [1.357, .068, .069], [1.45, .061, .07, .006]]);
    loft(body, blouse, [[.77, .208, .163], [.96, .197, .175, .025], [1.084, .179, .151, .023],
      [1.174, .2, .15, .022], [1.266, .212, .123], [1.31, .196, .099],
      [1.342, .103, .091], [1.339, .065, .066]], 24);
    loft(body, teal, [[.5, .248, .197], [.8, .228, .19, .013], [.976, .202, .184, .032],
      [1.062, .192, .157, .043], [1.171, .148, .155, .041], [1.216, .143, .141, .028]], 24);
    loft(body, jade, [[1.037, .199, .17, .043], [1.058, .196, .166, .04]], 24);
    loft(body, "#0b515e", [[1.19, .151, .153, .037], [1.216, .148, .146, .029]], 24);
    for (const s of sides) {
      cord(body, teal, .019, [[s * .129, 1.18, .116], [s * .129, 1.267, .104],
        [s * .117, 1.32, .07], [s * .113, 1.337, -.003], [s * .117, 1.30, -.067]]);
      oval(body, gold, s * .127, 1.21, .131, .012, .012, .007);
    }
    // A stitched sprig of leaves on the apron bib.
    cord(body, cream, .0025, [[-.036, 1.078, .201], [.004, 1.114, .204], [.031, 1.171, .196]]);
    for (let i = 0; i < 3; i++) {
      for (const s of sides) {
        const x = -.019 + .018 * i + s * .018;
        oval(body, s > 0 ? gold : jade, x, 1.102 + i * .024, .202 - .004 * i,
          .008, .019, .005).rotation.z = s > 0 ? -1.35 : .26;
      }
    }
    cord(body, gold, .0035, [[-.086, 1.344, .067], [0, 1.27, .13], [.086, 1.344, .067]]);
    oval(body, gold, 0, 1.256, .139, .013, .018, .006);
    oval(body, teal, 0, 1.256, .144, .009, .013, .005);
    finish(body);
  }

  function arm(s) {
    // Each segment's local Y axis runs from the proximal to the distal
    // joint. Keep the elbow below the shoulder as the forearm swings up.
    const upper = part(group, s * .187, 1.276, .01);
    loft(upper, blouse, [[-.066, .02, .023], [-.047, .057, .055], [.02, .099, .101],
      [.134, .092, .093], [.172, .075, .075]], 16);
    loft(upper, coral, [[.156, .087, .087], [.181, .082, .082], [.182, .061, .061]], 16);
    loft(upper, cream, [[.164, .087, .087], [.17, .086, .086]], 16);
    loft(upper, skin, [[.173, .063, .063], [.286, .051, .051]], 14);
    oval(upper, skin, 0, .286, 0, .051, .053, .051, 12);
    finish(upper);
    const forearm = part(group);
    loft(forearm, skin, [[0, .049, .049], [.062, .054, .05], [.213, .036, .034],
      [.278, .031, .03]], 14);
    for (const [i, color] of [gold, coral, gold].entries()) {
      loft(forearm, color, [[.218 + .014 * i, .044, .044], [.226 + .014 * i, .043, .043]], 14);
    }
    finish(forearm);
    const hand = part(group);
    if (s === -1) hand.name = "waving hand";
    oval(hand, skin, 0, .04, 0, .047, .063, .03, 12);
    for (let i = 0; i < 4; i++) {
      const x = (1.5 - i) * .022 * s;
      const length = [.034, .044, .048, .044][i];
      const finger = oval(hand, skin, x, .076 + .72 * length, .004, .0115, length, .012, 10);
      finger.rotation.z = -x * 4;
      finger.rotation.x = .106;
    }
    oval(hand, skin, -s * .046, .044, .012, .016, .042, .017, 10).rotation.z = s * .77;
    finish(hand);
    const direction = point(0, 0, 0);
    return function animate(t, amount, breath) {
      const raise = s === -1 ? amount : 0;
      const wave = raise * sin(7.7 * t);
      upper.position.y = 1.276 + breath;
      direction.set(s * (.071 + .083 * raise), -.264 + .083 * raise, .082 + .066 * raise).normalize();
      upper.quaternion.setFromUnitVectors(up, direction);
      forearm.position.copy(upper.position).addScaledVector(direction, .286);
      const angle = -.265 + 1.57 * raise;
      direction.set(-s * .17 + wave * .20, sin(angle), cos(angle)).normalize();
      forearm.quaternion.setFromUnitVectors(up, direction);
      hand.position.copy(forearm.position).addScaledVector(direction, .276);
      hand.rotation.set(1.86 - 1.76 * raise, -.29 * s * (1 - raise), -.41 * wave, "ZXY");
    };
  }

  face();
  hairAndScarf();
  finish(head);
  finish(closedLids);
  head.add(...eyes, closedLids);
  outfit();
  const arms = sides.map(arm);
  function update(t, greet = false) {
    const amount = Number(greet);
    const breath = .005 * sin(t * 2.12);
    body.scale.y = 1 + breath / 1.276;
    head.position.y = 1.524 + breath + .004 * sin(4 * t) * amount;
    head.rotation.set(.105 - .157 * amount + .025 * sin(2 * t),
      (.16 - .126 * amount) * sin(t * 1.1), .04 + .041 * sin(t * 1.34));
    const blink = Math.min(1, Math.abs((t + 1.2) % 4.7 - 2.35) * 10);
    closedLids.visible = blink < .28;
    for (const eye of eyes) {
      eye.visible = !closedLids.visible;
      eye.scale.y = Math.max(.1, blink);
    }
    for (const animate of arms) animate(t, amount, breath);
  }
  update(0);
  return {group, update};
};
