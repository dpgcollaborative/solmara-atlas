/* Stall 12 at Marindi Market Hall. Units are metres from the seller's feet. */
globalThis.MarindiStall = function (kit) {
  "use strict";
  const {box, cylinder, sphere, mesh, beam, sign} = kit;
  const {PI, sin, cos} = Math, tau = 2 * PI;
  const random = kit.random(1209);
  const jitter = range => (2 * random() - 1) * range;
  const pick = colors => colors[Math.floor(random() * colors.length)];
  const root = new THREE.Group();
  root.name = "Corgan Produce";
  const pine = "#125249", spruce = "#0e3938", teal = "#268375";
  const linen = "#ffedc1", brass = "#edb64f", rust = "#be4829";
  const timber = "#864323", bark = "#562917", oak = "#ca8440", honey = "#e8ac62";
  const boards = ["#9e5429", "#b36935", "#ae5d28", "#b96c2d", "#ac602d"];
  const greens = ["#8ebc3c", "#498633", "#387233", "#639c31", "#9dca4b"];
  function group(parent, x, y, z, tilt = 0, yaw = 0, roll = 0) {
    const node = new THREE.Group();
    node.position.set(x, y, z);
    node.rotation.set(tilt, yaw, roll, "YXZ");
    parent.add(node);
    return node;
  }
  function surface(parent, color, points) {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(points.flat(), 3));
    geometry.computeVertexNormals();
    return mesh(parent, color, geometry);
  }
  function ring(parent, color, x, y, z, radius, thickness, count = 24) {
    return mesh(parent, color, new THREE.TorusGeometry(radius, thickness, 5, count), x, y, z);
  }
  function stud(parent, x, y, z, radius = .012) {
    cylinder(parent, brass, x, y, z, radius, radius, .01, 8).rotation.x = PI / 2;
  }
  // Fold each leaf along its spine so the two faces catch the light separately.
  function leaf(parent, color, x, y, z, length, width, tilt, yaw = 0, roll = 0) {
    const a = [0, 0, 0], b = [0, length * .56, .28 * width], c = [0, length, width * .75];
    const l = [-width / 2, length * .46, 0], r = [width / 2, length * .46, 0];
    const blade = surface(parent, color, [a,r,b, b,r,c, a,b,l, l,b,c]);
    blade.position.set(x, y, z);
    blade.rotation.set(tilt, yaw, roll, "YXZ");
  }

  // Bent canvas between the high ridge and the brass-edged, scalloped valance.
  function canopy() {
    const front = 1.24, hem = 2.82;
    for (const x of [-2.9, 2.9]) {
      for (const z of [-2.04, .74]) {
        box(root, timber, x, 1.43, z, .15, 2.86, .15);
        box(root, oak, x - .046, 1.45, z + .076, .023, 2.82, .006);
        box(root, spruce, x, .14, z, .18, .28, .18);
        for (const y of [.29, 1.78, 2.46, 2.5, 2.65]) {
          box(root, y === 1.78 ? pine : honey, x, y, z, .17, .033, .17);
        }
        beam(root, oak, [x, 2.05, z], [x * .79, 2.76, z], .105);
        beam(root, timber, [x, 2.19, z], [x, 2.8, z === .74 ? -.02 : -1.28], .12);
        stud(root, x, 2.1, z + .079, .022);
      }
      beam(root, timber, [x, 2.72, -2.31], [x, 3.43, -.85], .095);
      beam(root, timber, [x, 3.43, -.85], [x, 2.68, front-.115], .095);
    }
    for (const [y,z] of [[2.74, .74], [2.73, front-.114], [3.51, -.85], [2.74, -2.04]]) {
      box(root, bark, 0, y, z, 6.28, .12, .095);
    }
    for (let i = 0; i < 17; i++) {
      const center = (i - 8) * .38, color = i % 2 ? linen : teal;
      const fabric = [], piping = [];
      function profile(t) {
        const x = center + .38 * (t - .5);
        const fold = sin(t * PI);
        const edge = hem - .16 - .105 * fold;
        return [[x, 2.82, -2.37], [x, 3.6, -.85], [x, 3.14 - .034 * fold, .22],
          [x, hem, front], [x, edge + .021, front + .03 * fold],
          [x, edge, front + .03 * fold]];
      }
      let previous = profile(0);
      for (let j = 1; j <= 10; j++) {
        const current = profile(j / 10);
        for (let k = 1; k < current.length; k++) {
          const strip = k === 5 ? piping : fabric;
          strip.push(previous[k-1], current[k-1], previous[k], previous[k], current[k-1], current[k]);
        }
        previous = current;
      }
      surface(root, color, fabric);
      surface(root, brass, piping);
    }
  }

  function plaque() {
    const panel = group(root, 0, 2.286, 1.16);
    for (const x of [-1.21, 1.21]) {
      box(panel, bark, x, .37, 0, .049, .28, .038);
      ring(panel, brass, x, .322, .024, .044, .011, 14);
    }
    // A clipped-corner timber panel with a gilt bevel and a painted inset.
    function layer(width, height, z, color) {
      const w = width / 2, h = height / 2, d = .07;
      const shape = new THREE.Shape();
      shape.moveTo(-w + d, -h);
      for (const [x,y] of [[w-d,-h],[w,-h+d],[w,h-d],[w-d,h],[-w+d,h],[-w,h-d],[-w,-h+d]]) {
        shape.lineTo(x, y);
      }
      shape.closePath();
      mesh(panel, color, new THREE.ExtrudeGeometry(shape, {
        depth: .018, bevelThickness: .009, bevelSize: .009, bevelSegments: 1
      }), 0, 0, z);
    }
    layer(3.21, .53, -.044, bark);
    layer(3.16, .486, -.013, brass);
    layer(3.11, .448, .014, spruce);
    sign(panel, "Corgan Produce", .19, 0, .048, 2.15, .371,
      {bg: "transparent", ink: linen, font: "bold 84px Georgia"});
    const medallion = group(panel, -1.19, 0, .053);
    cylinder(medallion, rust, 0, 0, 0, .248, .248, .061, 40).rotation.x = PI / 2;
    ring(medallion, brass, 0, 0, .03, .244, .015, 40);
    ring(medallion, linen, 0, 0, .032, .207, .004, 40);
    sign(medallion, "12", 0, .003, .04, .304, .262,
      {bg: "transparent", ink: linen, font: "bold 82px Georgia"});
    for (const x of [-1.476, 1.476]) {
      for (const y of [-.135, .135]) stud(panel, x, y, .045, .016);
    }
    for (const [x, direction] of [[-.897, 1], [1.277, -1]]) {
      for (const side of [-1, 1]) {
        leaf(panel, brass, x, 0, .051, .132, .055, 0, 0, side > 0 ? -.57 * direction : PI + .57 * direction);
      }
      stud(panel, x + direction * .073, 0, .06, .021);
    }
  }

  function counter() {
    box(root, bark, 0, .39, .695, 5.74, .77, .44);
    for (let i = -15; i <= 15; i++) {
      const x = i * .184;
      box(root, pick(boards), x, .409, .911, .18, .773, .054);
      for (const y of [.166, .655]) stud(root, x, y, .94, .008);
    }
    for (const y of [.08, .74]) {
      box(root, spruce, 0, y, .942, 5.74, .101, .081);
      box(root, oak, 0, y + .048, .987, 5.74, .016, .018);
    }
    for (const x of [-2.64, -1.51, 1.51, 2.64]) {
      box(root, pine, x, .395, .956, .132, .78, .09);
      for (const y of [.069, .743]) stud(root, x, y, 1.003, .022);
    }
    for (let i = 0; i < 4; i++) {
      box(root, i % 2 ? oak : honey, 0, .829, .455 + i * .163, 5.76, .082, .16);
    }
    box(root, timber, 0, .823, 1.039, 5.77, .071, .035);
    // Woven runner between the baskets, with a turned edge and knotted fringe.
    box(root, linen, 0, .871, .713, .782, .004, .68);
    box(root, linen, 0, .582, 1.056, .782, .581, .013);
    for (const side of [-1, 1]) {
      for (const [x, width, color] of [[.28,.012,teal],[.314,.034,pine],[.355,.009,rust]]) {
        box(root, color, side * x, .874, .713, width, .003, .68);
        box(root, color, side * x, .582, 1.064, width, .581, .004);
      }
    }
    for (const y of [.332, .367, .441]) box(root, teal, 0, y, 1.064, .782, .011, .005);
    for (let i = -5; i <= 5; i++) {
      box(root, i % 2 ? rust : pine, i * .065, .404, 1.065, .032, .032, .004).rotation.z = PI / 4;
    }
    for (let i = -19; i <= 19; i++) {
      cylinder(root, linen, i * .0196, .268, 1.056, .005, .008, .053 + jitter(.015), 5);
    }
    for (const x of [-1.97, 1.97]) {
      for (let i = 0; i < 4; i++) box(root, pick(boards), x, .14 + i * .228, -1.89, 1.8, .2, .103);
      box(root, oak, x, .989, -1.89, 1.84, .094, .636);
    }
  }

  // Interlace six courses of split cane around the uprights. The whole
  // basket (including the pile inside) tips towards the customer.
  function basket(x, tilt, yaw) {
    const base = group(root, x, .875 + .239 * sin(tilt), .762, tilt, yaw);
    base.scale.z = .78;
    cylinder(base, "#94512a", 0, .084, 0, .374, .292, .17, 32);
    cylinder(base, bark, 0, .17, 0, .361, .361, .01, 32);
    for (let i = 0; i < 24; i++) {
      const a = i * tau / 24;
      beam(base, honey, [.294*sin(a),0,.294*cos(a)], [.381*sin(a),.18,.381*cos(a)], .015);
    }
    for (let i = 0; i < 7; i++) {
      const radius = .309 + i * .013;
      const weave = ring(base, [oak, "#dd9140", "#f0b968"][i % 3], 0, .021 + i*.026, 0,
        radius, i === 6 ? .02 : .014, 48);
      weave.rotation.x = PI / 2;
      if (i === 6) break;
      const vertices = weave.geometry.attributes.position;
      for (let j = 0; j < vertices.count; j++) {
        const a = Math.atan2(vertices.getX(j), vertices.getY(j));
        const wave = cos(a * 12 + i * PI) * .012;
        vertices.setXYZ(j, vertices.getX(j) + wave*sin(a), vertices.getY(j) + wave*cos(a), vertices.getZ(j));
      }
    }
    if (tilt > .2) box(root, timber, x, .928, .651, .32, .114, .14);
    return base;
  }

  function beans() {
    const bowl = basket(-.795, .39, .16);
    const pods = ["#aacc45", "#70b038", "#539334", "#66ab2b", "#9bc939", "#468730"];
    for (let i = 0; i < 171; i++) {
      const a = i * 2.4, r = .291 * Math.sqrt(1 - i / 171);
      const pod = group(bowl, r * sin(a), .183 + .138 * (1 - (r / .293) ** 2) + jitter(.023),
        r * cos(a), jitter(.36), -a + jitter(.63), jitter(.21));
      const d = .096 + jitter(.023);
      const curve = new THREE.QuadraticBezierCurve3(
        new THREE.Vector3(-d, 0, 0), new THREE.Vector3(0, .046, .044), new THREE.Vector3(d, .004, .011)
      );
      mesh(pod, pick(pods), new THREE.TubeGeometry(curve, 5, .012 + jitter(.003), 5, false));
      beam(pod, "#c8db6a", [-d,0,0], [-d-.016,-.009,-.008], .007);
    }
    const card = group(root, -.797, .953, 1.161, -.16, .055, .045);
    for (const x of [-.151,.151]) {
      beam(card, bark, [x,-.043,-.005], [x,-.102,-.174], .027);
    }
    box(card, honey, 0, 0, 0, .534, .17, .024);
    sign(card, "Osnor beans", 0, 0, .014, .51, .145,
      {bg: spruce, ink: linen, font: "italic bold 78px Georgia"});
  }

  function tomatoes() {
    const bowl = basket(.762, .318, -.18);
    const reds = ["#f34720", "#ce3019", "#f46627", "#df2316", "#fd562b"];
    for (let i = 0; i < 37; i++) {
      const a = i * 2.4, r = .302 * Math.sqrt(1 - i / 37);
      const tomato = group(bowl, r*sin(a), .193 + .155 * (1 - (r/.31)**2) + jitter(.021),
        r*cos(a), .25 + jitter(.61), jitter(PI), jitter(.43));
      const d = .073 + jitter(.009);
      sphere(tomato, pick(reds), 0, 0, 0, d, d * .86, d * 1.12, 9);
      for (let j = 0; j < 5; j++) leaf(tomato, pick(greens), 0, d*.862, 0, .043, .021, 1.66, tau*j/5);
      cylinder(tomato, "#427931", 0, d, 0, .004, .009, .025, 5).rotation.z = .23;
    }
  }

  // Open slatted boxes with battens and nail heads. Raised stacks double as
  // risers for the deeper display along each side of the stall.
  function crate(x, y, z, width, yaw, tilt = 0) {
    const tray = group(root, x, y + .303 * sin(tilt), z, tilt, yaw);
    box(tray, timber, 0, .018, 0, width, .036, .58);
    for (const side of [-1, 1]) {
      for (const end of [-1, 1]) {
        box(tray, oak, side*(width/2-.039), .135, end*.25, .043, .27, .046);
      }
      for (const h of [.059, .174]) {
        box(tray, pick(boards), side*(width/2-.012), h, 0, .023, .094, .56);
        box(tray, h > .1 ? honey : oak, 0, h, side*.289, width, .094, .025);
        stud(tray, side*(width/2-.039), h, .302, .007);
      }
    }
    box(tray, bark, 0, .18, 0, width-.056, .038, .496);
    if (tilt) box(root, timber, x, y + .215*sin(tilt), z - .148, width*.6, .43*sin(tilt), .086);
    return tray;
  }

  function citrus(parent) {
    for (let i = 0; i < 32; i++) {
      const layer = i < 20 ? 0 : 1, n = i - 20*layer, cols = 5 - layer;
      const x = (n % cols - (cols-1)/2) * .131 + jitter(.018);
      const z = (Math.floor(n/cols) - (cols-2)/2) * .13 + jitter(.015);
      const r = .072 + jitter(.008);
      const color = x < -.061 ? pick(["#eac224","#b9ca29","#f4d535"]) :
        pick(["#fa9920","#fc731a","#e96513","#ffa722"]);
      sphere(parent, color, x, .231 + .102*layer, z, r, r*.967, r, 8);
      if (i % 3) leaf(parent, pick(greens), x, .215 + .101*layer + r, z, .074, .04, 1.43, jitter(PI));
    }
  }

  function squash(parent, x, z, size, color) {
    const fruit = group(parent, x, .2 + size*.642, z, jitter(.24), 0, jitter(.29));
    fruit.scale.setScalar(size);
    for (let i = 0; i < 9; i++) {
      const a = tau*i/9;
      sphere(fruit, color, .498*sin(a), 0, .498*cos(a), .34, .692, .528, 7).rotation.y = a;
    }
    cylinder(fruit, "#55642b", 0, .71, 0, .095, .146, .35, 7).rotation.z = -.29;
  }

  function roots(tray) {
    for (let i = 0; i < 19; i++) {
      const carrot = group(tray, (i%7 - 3) * .088 + jitter(.027),
        .241 + Math.floor(i/7)*.078, jitter(.039), -.997 + jitter(.12), jitter(.108), jitter(.126));
      cylinder(carrot, pick(["#ff8024","#fc5d14","#fd941d"]), 0, 0, 0, .057, .008, .425, 8);
      sphere(carrot, "#e96713", 0, .214, 0, .053, .031, .053, 6);
      for (let j = 0; j < 7; j++) leaf(carrot, pick(greens), 0, .207, 0,
        .228 + jitter(.096), .068, jitter(.76), j*.936);
    }
  }

  function aubergines(tray) {
    for (let i = 0; i < 16; i++) {
      const fruit = group(tray, (i%4-1.5)*.167 + jitter(.04), .28 + .095*(i%3),
        (Math.floor(i/4)-1.5)*.101, -.61 + jitter(.36), jitter(.67), jitter(.27));
      sphere(fruit, pick(["#522955","#4f1d44","#783f69","#442747"]), 0, 0, 0, .092, .169, .092, 9);
      cylinder(fruit, "#649334", 0, .144, 0, .03, .072, .057, 7);
      cylinder(fruit, "#497033", 0, .18, 0, .01, .026, .089, 6).rotation.z = .276;
    }
  }

  function scale() {
    const body = group(root, 1.412, .877, .72, 0, -.19);
    for (const x of [-.132,.132]) for (const z of [-.092,.092]) {
      cylinder(body, bark, x, .025, z, .024, .031, .05);
    }
    box(body, spruce, 0, .052, 0, .394, .052, .314);
    box(body, brass, 0, .081, 0, .374, .013, .298);
    cylinder(body, teal, 0, .22, 0, .111, .162, .271, 16);
    cylinder(body, brass, 0, .399, 0, .045, .045, .126);
    cylinder(body, "#859495", 0, .467, 0, .246, .092, .088, 28);
    cylinder(body, "#dce0d4", 0, .513, 0, .249, .246, .012, 28);
    ring(body, "#a9b5b6", 0, .52, 0, .246, .011, 28).rotation.x = PI / 2;
    const dial = group(body, 0, .244, .144, -.15);
    cylinder(dial, pine, 0, 0, 0, .163, .163, .092, 32).rotation.x = PI/2;
    cylinder(dial, linen, 0, 0, .046, .144, .144, .012, 40).rotation.x = PI/2;
    ring(dial, brass, 0, 0, .054, .146, .012, 40);
    for (let i = -20; i <= 20; i++) {
      const a = i*.125, major = i%5 === 0;
      const r = major ? .113 : .119;
      box(dial, spruce, r * sin(a), r * cos(a), .054, major ? .006 : .003,
        major ? .029 : .016, .003).rotation.z = -a;
    }
    sign(dial, "kg", 0, -.061, .057, .079, .044, {bg: "transparent", ink: spruce, font: "bold 80px Georgia"});
    box(dial, rust, -.023, .03, .064, .009, .157, .006).rotation.z = .654;
    stud(dial, 0, 0, .07, .018);
  }

  function fern(x, y, z, hanging) {
    const pot = group(root, x, y, z);
    cylinder(pot, "#b85431", 0, .113, 0, .186, .121, .226, 16);
    cylinder(pot, "#e07f4f", 0, .21, 0, .201, .201, .053, 16);
    cylinder(pot, bark, 0, .237, 0, .173, .173, .009, 16);
    cylinder(pot, linen, 0, .092, 0, .154, .149, .017, 16);
    if (hanging) {
      for (let i=0; i<3; i++) {
        const a = i*tau/3;
        beam(pot, honey, [.202*sin(a),.21,.202*cos(a)], [0,2.77-y,0], .014);
      }
    }
    for (let i=0; i<34; i++) {
      const a = i*2.4;
      leaf(pot, pick(greens), .113*sin(a), .239, .113*cos(a),
        .321 + jitter(.101), .134, .296 + i*.047, a);
    }
    for (let i=0; i<6; i++) {
      const a = i*tau/6;
      const end = hanging ? 6 + Math.floor(random()*8) : 3;
      const origin = group(pot, 0, .25, 0, 0, a);
      for (let j=0; j<end; j++) {
        const h = -.049*j;
        beam(origin, "#388332", [0,h,.195], [0,h-.049,.195], .009);
        leaf(origin, pick(greens), 0, h, .195, .137 - .005*j, .087 - .003*j, .47, 0, (j%2 ? 1 : -1)*2.46);
      }
    }
  }

  function garland(x, garlic) {
    const cord = group(root, x, 2.746, .746);
    cylinder(cord, honey, 0, -.489, 0, .009, .008, .978, 6);
    for (let i = 0; i < 21; i++) {
      const a = i * 2.4;
      const stem = group(cord, .036*sin(a), -.282 - i*.032, .036*cos(a), -.631 + jitter(.34), a);
      cylinder(stem, garlic ? honey : pine, 0, -.04, 0, .006, .011, .09, 6);
      if (garlic) {
        sphere(stem, linen, 0, -.104, 0, .053, .049, .053, 7);
        cylinder(stem, "#edc588", 0, -.065, 0, .012, .044, .049, 6);
      } else {
        const curve = new THREE.QuadraticBezierCurve3(
          new THREE.Vector3(0,-.074,0), new THREE.Vector3(.012,-.18,.063), new THREE.Vector3(.046,-.205,.012));
        mesh(stem, pick(["#c32311","#fb4816","#bb2517"]), new THREE.TubeGeometry(curve, 4, .024, 6));
        cylinder(stem, rust, .057, -.22, .006, .024, .002, .051, 6).rotation.z = .83;
      }
    }
  }

  canopy();
  plaque();
  counter();
  beans();
  tomatoes();
  scale();
  citrus(crate(-1.591, .87, .693, .756, .018, .271));
  roots(crate(-2.39, .87, .687, .714, .051, .351));
  aubergines(crate(2.115, .87, .676, .75, -.046, .331));
  fern(2.661, .87, .662, false);
  for (const side of [-1, 1]) {
    const x = 1.77 * side, yaw = -.15 * side;
    const trays = side < 0 ? 2 : 1;
    for (let i = 0; i < trays; i++) crate(x, .271*i, 1.472, .942, yaw);
    const top = crate(x, .271*trays, 1.47, .942, yaw, .267);
    squash(top, -.203, 0, .221, "#ed7624");
    squash(top, .192, -.057, .195, "#719d51");
    squash(top, .063, .125, .134, "#ffb12e");
    fern(2.547*side, 0, 1.422, false);
    fern(2.425*side, 1.89, .728, true);
    garland(1.81*side, side === 1);
    fern(1.396*side, 1.036, -1.883, false);
    const rear = crate(2.126*side, 1.036, -1.898, .782, .013);
    if (side > 0) citrus(rear);
    else roots(rear);
  }
  return kit.finish(root);
};
