// The central opening faces the square (+Z). The six bays are 5.8 m apart.
globalThis.MarindiHall = function(kit) {
  const hall = new THREE.Group();
  hall.name = "Marindi Market Hall";
  const {PI, sin, cos} = Math, sides = [-1, 1], random = kit.random(731);
  const iron = "#16494a", jade = "#32736a", brass = "#dc9a39", cream = "#ffe4ae";
  const stone = "#e5bd8a", teak = "#75432c", wood = "#b97642", rust = "#964431";
  const box = (...args) => kit.box(hall, ...args);
  const beam = (...args) => kit.beam(hall, ...args);
  const cylinder = (...args) => kit.cylinder(hall, ...args);
  const mesh = (...args) => kit.mesh(hall, ...args);
  function slope(color, x1, y1, x2, y2, z, thickness, depth) {
    const panel = box(color, (x1+x2)/2, (y1+y2)/2, z, Math.hypot(x2-x1, y2-y1), thickness, depth);
    panel.rotation.z = Math.atan2(y2-y1, x2-x1);
  }
  function disk(color, x, y, z, radius, depth) {
    cylinder(color, x, y, z, radius, radius, depth, 32).rotation.x = PI/2;
  }

  // Stagger the limestone joints across the threshold. Inlaid tiles run to stall 12.
  function tile(color, x, y, z, width, length, angle = 0) {
    const face = mesh(color, new THREE.PlaneGeometry(width, length), x, y, z);
    face.rotation.set(-PI/2, 0, angle);
  }
  box("#ab8465", 0, -.10, 0, 26, .2, 36);
  const paving = ["#d9b891", "#e7c7a2", "#dbbd9b", "#e1c3a0", "#ddba92"];
  for (let row = 0; row < 48; row++) {
    for (let x = -13 - .5*(row%2); x < 13; x++) {
      const left = Math.max(x, -13), right = Math.min(x+1, 13);
      tile(paving[Math.floor(random()*paving.length)], (left+right)/2, .008, .75*row-17.625,
        right-left-.018, .732);
    }
  }
  for (const s of sides) {
    tile(iron, 2.92*s, .014, 0, .54, 35.99);
    tile("#f2d594", 2.92*s, .018, 0, .42, 35.99);
    for (let i=0; i<60; i++) {
      tile(i%2 ? rust : jade, 2.92*s, .022, .6*i-17.7, .27, .27, PI/4);
    }
  }

  // Tiled pitches, open clerestories and an overlapping ridge vent. Leave gaps
  // on both sides of the raised central roof for sunlight to reach the aisle.
  const glass = [];
  function roof(side, x1, y1, x2, y2, depth, rows, skylights = false) {
    const dx = (x2-x1)*side/rows, dy = (y2-y1)/rows;
    const clay = ["#bc5336", "#ca603e", "#c85836", "#ba4d30"];
    const x = i => side*x1+i*dx, y = i => y1+i*dy;
    function tiles(start, end, front, back) {
      const z=(front+back)/2;
      slope(teak, x(start), y(start)-.08, x(end), y(end)-.08, z, .14, back-front);
      for (let i=start; i<end; i++) {
        slope(clay[i%4], x(i), y(i), x(i+1), y(i+1)+.04, z, .09, back-front);
      }
    }
    if (skylights) {
      // One glazed opening between each pair of trusses. The openings share
      // a single transparent mesh so they do not cast solid roof shadows.
      const start=7, end=12, half=1.45;
      tiles(0, start, -depth/2, depth/2);
      tiles(end, rows, -depth/2, depth/2);
      let edge=-depth/2;
      for (let bay=0; bay<6; bay++) {
        const z=5.8*bay-14.5;
        tiles(start, end, edge, z-half);
        edge=z+half;
        const corner=(row, offset) => [x(row), y(row), z+offset];
        const a=corner(start,-half), b=corner(start,half), c=corner(end,half), d=corner(end,-half);
        glass.push(...a, ...b, ...c, ...c, ...d, ...a);
        for (const i of [start, end]) box(cream, x(i), y(i), z, .13, .23, 2*half);
        for (const offset of [-half, 0, half]) {
          slope(cream, x(start), y(start), x(end), y(end), z+offset, .19, .095);
        }
      }
      tiles(start, end, edge, depth/2);
    } else {
      tiles(0, rows, -depth/2, depth/2);
    }
    for (let i=-12; i<=12; i++) {
      slope("#d46c45", side*x1, y1+.07, side*x2, y2+.07, 1.45*i, .044, .079);
    }
    box(cream, side*x2, y2-.115, 0, .13, .25, depth);
    box(jade, side*x2, y2-.275, 0, .1, .085, depth);
    for (const end of sides) {
      slope(cream, side*x1, y1, side*x2, y2, end*(depth/2), .24, .12);
    }
  }
  for (const s of sides) {
    roof(s, 4.65, 6.35, 12.94, 4.43, 35.85, 23);
    roof(s, 1.24, 10.96, 5.52, 8.63, 35.85, 13, true);
    roof(s, 0, 12.38, 1.9, 11.46, 35.85, 6);
    box(iron, 4.68*s, 8.58, 0, .22, .32, 35.36);
    box(iron, 4.68*s, 6.17, 0, .32, .33, 35.36);
    box(jade, 12.2*s, 4.32, 0, .32, .31, 35.36);
    box(jade, 1.24*s, 10.8, 0, .16, .26, 35.36);
    for (let i=0; i<24; i++) {
      const z = i*1.45-17.4;
      box(cream, 4.68*s, 7.45, z, .11, 2.15, .12);
      beam(jade, [4.68*s, 6.27, z], [4.68*s, 8.5, z+1.45], .085);
      box(iron, 1.24*s, 11.3, z, .12, 1, .12);
    }
  }
  const skylight = new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(glass, 3));
  mesh(new THREE.MeshBasicMaterial({
    color: "#bfe5e6", side: THREE.DoubleSide, transparent: true, opacity: .31, depthWrite: false
  }), skylight);
  box(rust, 0, 12.4, 0, .34, .23, 35.97);
  for (const s of sides) {
    cylinder(iron, 0, 12.87, s*17.4, .04, .14, 1);
    kit.sphere(hall, brass, 0, 13.17, s*17.4, .19, .23, .19);
  }

  function post(x, z, height) {
    box(stone, x, .42, z, .76, .84, .76);
    box(cream, x, .1, z, .87, .2, .87);
    box(cream, x, .91, z, .85, .17, .85);
    cylinder(iron, x, height/2, z, .175, .265, height, 8);
    cylinder(jade, x, 1.13, z, .25, .35, .29, 8);
    cylinder(jade, x, height-.36, z, .4, .185, .54, 8);
    box(iron, x, height-.10, z, .79, .2, .74);
    for (const y of [1.32, height-.66]) cylinder(brass, x, y, z, .255, .255, .09, 8);
  }

  // Paired curved brackets spring from the capitals on each side of the nave.
  function frame(z) {
    box(iron, 0, 7.72, z, 9.5, .21, .22);
    box(jade, 0, 8.31, z, 9.5, .15, .19);
    for (const s of sides) {
      post(s*4.68, z, 8.57);
      post(s*12.2, z, 4.32);
      slope(iron, s*12.38, 4.32, s*4.68, 6.06, z, .18, .24);
      slope(jade, s*12.2, 2.93, s*10.25, 4.78, z, .17, .18);
      slope(iron, s*4.68, 4.39, s*6.41, 5.72, z, .16, .16);
      slope(iron, s*5.15, 8.52, s*1.21, 10.67, z, .2, .22);
      slope(iron, s*1.26, 10.66, 0, 10.66, z, .2, .22);
      slope(jade, s*3.48, 9.44, s*1.38, 8.33, z, .13, .14);
      slope(iron, s*1.24, 11.6, 0, 12.2, z, .16, .18);
      box(jade, s*1.24, 10, z, .13, 3.34, .15);
      for (let i=0; i<8; i++) {
        const a = i*PI/16, b = a+PI/16;
        slope(jade, s*(2.18+2.5*cos(a)), 5.2+2.5*sin(a),
          s*(2.18+2.5*cos(b)), 5.2+2.5*sin(b), z, .18, .19);
        slope(brass, s*.585*i, i%2 ? 8.31 : 7.72, s*.585*(i+1), i%2 ? 7.72 : 8.31, z, .075, .085);
      }
    }
  }
  for (let bay=0; bay<=6; bay++) frame(5.8*bay-17.4);

  // A fanlight, brass-edged signboard and market clock face the square.
  for (let i=0; i<=20; i++) {
    const a=PI*i/20;
    const x=4.5*cos(a), y=7.73+3.19*sin(a);
    beam(jade, [0,7.73,17.63], [x,y,17.63], .085);
    if (i) slope(iron, 4.5*cos(a-PI/20), 7.73+3.19*sin(a-PI/20), x, y, 17.63, .18, .16);
  }
  box(brass, 0, 7.02, 17.66, 9.16, 1.38, .24);
  kit.sign(hall, "MARINDI MARKET HALL", 0, 7.02, 17.80, 9.02, 1.26,
    {bg:"#104748", ink:"#fff2cc", border:"#eab754"});
  disk(iron, 0, 9.19, 17.65, 1.31, .29);
  disk(brass, 0, 9.19, 17.81, 1.17, .08);
  disk(cream, 0, 9.19, 17.86, 1.05, .06);
  for (let i=0; i<12; i++) {
    const a=i*PI/6;
    box(iron, .85*sin(a), 9.19+.85*cos(a), 17.90, .066, i%3 ? .17 : .26, .04).rotation.z=-a;
  }
  slope(iron, 0, 9.19, -.57, 9.27, 17.94, .108, .05);
  slope(iron, 0, 9.19, .40, 9.88, 17.94, .066, .05);
  disk(brass, 0, 9.19, 17.99, .107, .065);

  const flags = ["#c5412a", "#ebaa28", "#249486", cream, "#dc6441", "#367798"];
  const pennant = new THREE.BufferGeometry().setAttribute("position",
    new THREE.Float32BufferAttribute([-.24,0,0, .24,0,0, 0,-.56,.075], 3));
  function bunting(z) {
    const point = x => [x, 6.24+.054*x*x, z];
    for (let i=-7; i<7; i++) {
      const x=(i+.5)*.665;
      beam(teak, point(x-.333), point(x+.333), .023);
      const flag = mesh(flags[(i+7)%flags.length], pennant, ...point(x));
      flag.rotation.set(.31*random(), 0, .105*x);
    }
  }
  for (let i=0; i<6; i++) {
    const z=5.8*i-14.5;
    bunting(z-.98);
    for (const s of sides) {
      const x=2.2*s;
      box(iron, x, 6.94, z, .04, 1.56, .04);
      box(iron, x, 7.73, z, .1, .12, 5.8);
      cylinder(brass, x, 6.31, z, .09, .43, .32);
      cylinder("#fff4b6", x, 5.92, z, .28, .18, .47, 8);
      cylinder(iron, x, 5.65, z, .21, .075, .095, 8);
      cylinder(iron, x, 6.15, z, .44, .44, .055);
    }
  }

  // The rear colonnade shelters a row of louvred timber shutters.
  box(stone, 0, 1.17, -17.51, 9.45, 2.34, .51);
  box(cream, 0, 2.35, -17.51, 9.45, .2, .62);
  for (const x of [-3, 0, 3]) {
    disk(cream, x, 4.37, -17.55, 1.45, .28);
    disk(iron, x, 4.37, -17.36, 1.24, .12);
    box(iron, x, 3.37, -17.36, 2.48, 2.12, .13);
    for (let i=0; i<11; i++) {
      box(jade, x, 2.55+.17*i, -17.22, 2.32, .127, .14).rotation.x=.32;
    }
    for (let i=1; i<=7; i++) {
      slope(brass, x, 4.37, x+1.23*cos(i*PI/8), 4.37+1.23*sin(i*PI/8), -17.25, .044, .08);
    }
    box(cream, x, 4.37, -17.19, 2.65, .115, .12);
    box(iron, x, 3.39, -17.11, .13, 1.92, .16);
    for (const s of sides) box(cream, x+1.38*s, 3.41, -17.49, .24, 2.05, .51);
  }

  // Scalloped canvas awnings shade the counters on both sides of the aisle.
  const cloth = ["#ae4530", "#307a76", "#d89429", "#526996", "#bc6039", "#58934f"];
  const crops = [
    ["#d33723", "#ee5835"], ["#f3a927", "#ffd855"], ["#587b2b", "#97ae3c"],
    ["#ed7323", "#fe9840"], ["#643659", "#8d4772"], ["#95ad43", "#b9d35b"]
  ];
  const fruit = new THREE.IcosahedronGeometry(1, 0);
  const scallop = new THREE.CircleGeometry(.21, 8, PI, PI);
  function stall(s, z, number) {
    const color=cloth[number%6];
    for (const edge of sides) {
      const end=z+edge*2;
      box(teak, s*4.85, 1.32, end, .105, 2.64, .1);
      box(teak, s*8, 1.67, end, .14, 3.34, .14);
      slope(teak, s*4.36, 2.47, s*8, 3.24, end, .11, .13);
    }
    for (let i=0; i<11; i++) {
      const stripe=i%2 ? "#fff0c1" : color, center=z+(i-5)*.42;
      slope(stripe, s*4.31, 2.55, s*8.15, 3.36, center, .062, .42);
      box(stripe, s*4.3, 2.49, center, .063, .17, .42);
      mesh(stripe, scallop, s*4.3, 2.414, center).rotation.y=PI/2;
    }
    box(teak, s*5.45, .405, z, .92, .81, 4.03);
    for (let row=0; row<4; row++) box(wood, s*4.98, .11+row*.19, z, .07, .165, 4.02);
    box("#e3af67", s*5.45, .86, z, 1.1, .125, 4.12);
    for (let bin=0; bin<4; bin++) {
      const center=z+(bin-1.5)*.97, colors=crops[(number+bin)%6];
      box(teak, s*5.45, .966, center, .87, .1, .91);
      for (const edge of sides) {
        box(wood, s*(5.45+.421*edge), 1.016, center, .07, .19, .955);
        box(wood, s*5.45, 1.016, center+.44*edge, .81, .19, .065);
      }
      for (let layer=0; layer<2; layer++) {
        const half=1-.5*layer;
        for (let j=-half; j<=half; j++) for (let k=-half; k<=half; k++) {
          const crop=mesh(colors[Number(random()<.5)], fruit,
            s*5.45+.259*j, 1.13+.195*layer, center+.26*k);
          crop.scale.set(.143, .138+random()*.04, .148);
          crop.rotation.y=PI*random();
        }
      }
    }

    // Shelves, bottles, woven baskets and sacks behind the vendor.
    box(teak, s*8, .51, z, .92, 1.02, 4.08);
    box(wood, s*8, 1.07, z, 1, .12, 4.18);
    box(wood, s*8, 1.94, z, 1, .1, 4.18);
    for (let i=-5; i<=5; i++) {
      const center=z+i*.327;
      const glaze=[jade, rust, brass][(number+Math.abs(i))%3];
      cylinder(glaze, s*7.9, 2.18, center, .1, .14, .38, 6);
      cylinder(cream, s*7.9, 2.41, center, .068, .068, .095, 6);
    }
    for (const edge of sides) {
      const center=z+edge*1.28;
      cylinder("#db9d56", s*7.91, 1.38, center, .47, .31, .49, 9);
      cylinder("#f2c583", s*7.91, 1.64, center, .51, .51, .075, 9);
      const sack=s*9.15;
      cylinder("#c2a073", sack, .45, center, .38, .44, .9, 8);
      cylinder("#e8cca1", sack, .98, center, .22, .375, .17, 8);
      cylinder(teak, sack, 1.08, center, .255, .225, .055, 8);
    }
  }
  for (const s of sides) for (let i=0; i<6; i++) stall(s, 5.8*i-14.5, (s>0 ? 2 : 5)+i);
  return kit.finish(hall);
};
