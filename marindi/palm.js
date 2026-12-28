// A curved coconut palm, rooted at the origin. Older leaves sweep down
// around the fruit, younger leaves stand upright in the centre of the crown.
globalThis.MarindiPalm = function (kit, seed = 0) {
  const tree = new THREE.Group();
  const random = kit.random(seed);
  const {sin, cos, PI} = Math;
  const turn = 2 * PI * random() + seed * 2.4;
  const height = 5.85 + 1.65 * random();
  const lean = .44 + random() * .96;
  const crown = lean * .88;

  // Collect triangles by paint before the kit bakes everything into one mesh.
  const surfaces = new Map();
  function triangle(color, a, b, c) {
    if (!surfaces.has(color)) surfaces.set(color, []);
    surfaces.get(color).push(...a, ...b, ...c);
  }

  // Bend at the base, then straighten towards the sun. Small flared rings
  // mark the scars left as old fronds fell away.
  let previous;
  function ring(t, radius, color) {
    const x = lean * (1.76 * t - .88 * t * t);
    const row = [];
    for (let i = 0; i < 8; i++) {
      const a = i * PI / 4;
      row.push([x + radius * sin(a), height * t, radius * cos(a)]);
    }
    if (previous) {
      for (let i = 0; i < 8; i++) {
        const j = (i + 1) % 8;
        triangle(color, previous[i], previous[j], row[i]);
        triangle(color, row[i], previous[j], row[j]);
      }
    }
    previous = row;
  }
  ring(0, .35);
  ring(.048, .237, "#856044");
  for (let i = 1; i <= 10; i++) {
    const t = i * .095, r = .209 - .073 * t;
    ring(t, r, i % 2 ? "#ac8057" : "#b58a61");
    ring(t + .009, r + .02, "#795742");
  }
  ring(1.02, .206, "#80803a");

  const greens = ["#275d36", "#377e40", "#478835", "#71a83c", "#88b640"];
  const tips = ["#4c843a", "#679b36", "#78a842", "#9ac347", "#b2cb49"];
  for (let j = 0; j < 17; j++) {
    const age = j / 16;
    const a = j * 2.4 + random() * .16;
    const length = 1.05 + 1.82 * sin(.27 + 2.36 * age) + .28 * random();
    const rise = 2.12 - 3.64 * age + random() * .21;
    const arch = .45 + .62 * sin(PI * age);
    const curve = random() * .52 - .26;

    function point(t, across = 0, drop = 0) {
      const r = length * t, side = across + t * t * curve;
      return [crown + r * cos(a) - side * sin(a),
        height + t * rise + 4 * arch * t * (1 - t) - drop,
        r * sin(a) + side * cos(a)];
    }
    const width = t => .074 + .476 * sin(PI * t) ** .68;
    const edge = (t, sign) => point(t + .032, sign * width(t) * .18, width(t) * .044);
    for (let i = 0; i < 13; i++) {
      const t = i / 13;
      const base = point(t), next = point(t + 1 / 13);
      const tone = Math.min(4, Math.floor(3.35 * (1 - age) + t + .5 * random()));
      for (const sign of [-1, 1]) {
        // The narrow midrib continues through the gaps between the leaflets.
        const span = width(t + .035) * (.82 + .28 * random());
        const left = edge(t, sign), right = edge(t + 1 / 13, sign);
        const tip = point(t + .114 + .048 * random(), span * sign, span * (.39 + .32 * random()));
        triangle(greens[tone], base, left, next);
        triangle(greens[tone], next, left, right);
        triangle(tips[tone], left, tip, right);
      }
    }
  }

  for (const [color, vertices] of surfaces) {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(vertices, 3));
    geometry.computeVertexNormals();
    kit.mesh(tree, color, geometry);
  }
  for (let i = 0; i < 6; i++) {
    const a = i * PI / 3;
    kit.sphere(tree, i % 2 ? "#968736" : "#af962e", crown + .247 * cos(a),
      height - .12 - .24 * random(), .247 * sin(a), .129, .169, .132, 6);
  }
  tree.rotation.y = turn;
  return kit.finish(tree);
};
