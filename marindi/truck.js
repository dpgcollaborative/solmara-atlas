// Loaded farm truck. The front bumper faces +Z, the road is at y = 0.
globalThis.MarindiTruck = function (kit) {
  "use strict";
  const {mesh, box, cylinder, sphere, beam, sign} = kit;
  const truck = new THREE.Group();
  truck.name = "Osnor produce truck";
  const {PI, sin, cos} = Math, sides = [-1, 1];
  const mango = "#edaf4c", custard = "#ffcc67", cream = "#fff2cf";
  const jade = "#197b72", pine = "#15514c", chrome = "#b5bbae", rubber = "#242125";
  const glass = "#284451", wood = "#ad642e", teak = "#754227", straw = "#e3ab6b";
  const block = (...args) => box(truck, ...args);
  function disc(color, x, y, z, radius, length, axis, segments = 16) {
    cylinder(truck, color, x, y, z, radius, radius, length, segments).rotation[axis] = PI / 2;
  }
  // Loft matching rings of points for the cab panels and the skirts over the tyres.
  function shell(color, rings, cap = false) {
    const points = [];
    for (let k = 1; k < rings.length; k++) {
      const a = rings[k-1], b = rings[k];
      for (let i=0; i<a.length; i++) {
        const j = (i+1) % a.length;
        points.push(a[i], b[i], a[j], b[i], b[j], a[j]);
      }
    }
    if (cap) {
      const top = rings.at(-1);
      for (let i=1; i<top.length-1; i++) points.push(top[0], top[i+1], top[i]);
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(points.flat(), 3));
    geometry.computeVertexNormals();
    mesh(truck, color, geometry);
  }

  function chassis() {
    block(rubber, 0, .542, -.065, 1.17, .24, 4.65);
    for (const z of [-1.56, 1.56]) {
      disc(rubber, 0, .405, z, .093, 1.7, "z", 8);
      for (const side of sides) {
        disc(rubber, .851*side, .405, z, .405, .254, "z");
        disc(chrome, .979*side, .405, z, .268, .014, "z");
        disc(jade, .989*side, .405, z, .222, .021, "z");
        disc(cream, 1.005*side, .405, z, .128, .039, "z", 12);
        disc(mango, 1.027*side, .405, z, .062, .021, "z", 8);
        const arch = [];
        for (let i=0; i<=12; i++) {
          const a = PI*i/12;
          arch.push([[.676,.453],[1.023,.453],[1.023,.506],[.676,.506]]
            .map(([x,r]) => [x*side, .405 + r*sin(a), z + r*cos(a)]));
        }
        shell(z < 0 ? jade : custard, arch);
        block(rubber, .872*side, .298, z-.472, .264, .254, .034);
      }
    }
    for (const side of sides) {
      block(pine, .706*side, .62, -.465, .32, .38, .714);
      block(chrome, .829*side, .487, .632, .356, .075, .807);
      block(jade, .96*side, .526, .632, .075, .042, .782);
    }
    block(chrome, 0, .538, 2.498, 1.919, .154, .183);
    block(pine, 0, .503, -2.482, 1.922, .172, .13);
  }

  function cab() {
    function contour(y, w, back, front, r = .11) {
      return [[-w+r,y,back],[w-r,y,back],[w,y,back+r],[w,y,front-r],
        [w-r,y,front],[-w+r,y,front],[-w,y,front-r],[-w,y,back+r]];
    }
    const waist = contour(.94,.886,.199,2.4,.175);
    const belt = contour(1.34,.864,.202,2.337,.18);
    const hood = contour(1.422,.812,.233,2.25,.182);
    shell(mango, [contour(.526,.684,.195,2.39), contour(.878,.688,.195,2.412), waist, belt]);
    shell(custard, [belt, hood, contour(1.461,.765,.258,1.73)]);
    block(mango, 0, .749, .637, 1.694, .44, .87);
    block(custard, 0, 1.438, 1.598, 1.502, .049, .372);
    block(cream, 0, 1.448, 1.991, .048, .025, .48).rotation.x = .069;
    const windowBase = contour(1.46,.828,.212,1.808);
    const windowTop = contour(2.069,.753,.255,1.586);
    shell(jade, [contour(1.326,.879,.194,1.832), windowBase]);
    shell(glass, [windowBase, windowTop]);
    for (let i=0; i<windowBase.length; i++) beam(truck, cream, windowBase[i], windowTop[i], .058);
    beam(truck, cream, [0,1.45,1.808], [0,2.076,1.585], .042);
    const rim = contour(2.082,.87,.151,1.738);
    shell(jade, [contour(2.033,.79,.22,1.61), rim]);
    shell(cream, [rim, contour(2.167,.823,.21,1.661), contour(2.225,.663,.354,1.506)], true);
    for (const s of sides) {
      beam(truck, cream, [.831*s,1.46,1.33], [.762*s,2.064,1.187], .036);
      beam(truck, chrome, [.79*s,1.514,1.614], [1.052*s,1.68,1.741], .032);
      block(pine, 1.057*s, 1.723, 1.733, .155, .229, .074).rotation.y = s*.23;
      block(chrome, .899*s, 1.27, .471, .036, .035, .173);
      block(cream, .898*s, 1.14, .851, .025, .229, .68);
      sign(truck, "OSNOR", .914*s, 1.14, .851, .672, .224,
        {bg: cream, ink: pine, font: "bold 84px Georgia", border: jade}).rotation.y = s*PI/2;
      block(jade, .649*s, .941, 2.364, .33, .495, .132);
      disc(chrome, .639*s, .996, 2.445, .161, .086, "x");
      disc("#fff4d2", .639*s, .996, 2.496, .131, .023, "x");
      disc("#ec5d18", .636*s, .788, 2.446, .058, .042, "x", 8);
      block(chrome, .454*s, .57, 2.554, .089, .284, .093);
    }
    block(cream, 0, .942, 2.398, .95, .571, .127);
    block(pine, 0, .931, 2.467, .857, .469, .027);
    for (let i=0; i<6; i++) block(chrome, 0, .744+.071*i, 2.489, .845, .028, .023);
    disc(jade, 0, .977, 2.522, .116, .03, "x", 10);
    disc(custard, 0, .977, 2.539, .062, .021, "x", 8);
  }

  function bed() {
    block(teak, 0, .921, -1.181, 1.956, .126, 2.667);
    for (const s of sides) {
      block(jade, .963*s, .914, -1.18, .066, .142, 2.704);
      for (const z of [-2.46, -1.2, .091]) {
        block(pine, .958*s, 1.222, z, .069, .614, .083);
      }
      for (const y of [1.06,1.235,1.41]) {
        block(wood, .899*s, y, -1.181, .055, .144, 2.651);
        block(straw, .899*s, y+.063, -1.181, .063, .019, 2.654);
        block(wood, 0, y, -1.18+s*1.294, 1.76, .144, .053);
      }
      block(rubber, .651*s, .763, -2.45, .406, .186, .151);
      block("#cd3219", .722*s, .758, -2.532, .194, .123, .027);
      block(mango, .564*s, .758, -2.532, .103, .123, .027);
    }
    const random = kit.random(325);
    const fruit = ["#d04a1f","#ffbd22","#89a236","#eb7626"];
    for (let i=0; i<3; i++) for (const s of sides) {
      const x = .429*s, z = -2.002+i*.814;
      const y = 1.375 + (i===2 || (s===1 && i===1) ? .36 : 0);
      block(teak, x, (.967+y)/2, z, .736, y-.967, .688);
      for (const edge of sides) {
        for (let h=1.092; h<y; h+=.18) {
          block(straw, x+.376*edge, h, z, .039, .156, .704);
          block(straw, x, h, z+.354*edge, .784, .156, .038);
        }
        for (const corner of sides) block(wood, x+.329*edge, (1+y)/2, z+.358*corner, .058, y-.89, .054);
      }
      for (let j=0; j<12; j++) {
        const px = x + (j%4-1.5)*.177;
        const pz = z + (Math.floor(j/4)-1)*.201;
        sphere(truck, fruit[(i+(s>0?1:0))%4], px, y+.06*random(), pz, .104, .094, .112, 6);
      }
    }
  }

  chassis();
  cab();
  bed();
  return kit.finish(truck);
};
