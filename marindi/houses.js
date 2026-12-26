// The front veranda faces +Z. Eaves, awnings and shop signs all fit the 10 × 13 m lot.
globalThis.MarindiHouse = function(kit, {seed = 0, floors = 2, shop} = {}) {
  const house = new THREE.Group();
  house.name = shop || "Marindi residence";
  // Street lots have consecutive numbers. Mix the high bits into the first
  // draw so neighbouring lots do not all start with the same paint colour.
  const lot = Math.imul(seed, 0x9e3779b1);
  const random = kit.random(lot ^ (lot >>> 16));
  const choose = list => list[Math.floor(random()*list.length)];
  const sides = [-1, 1], cream = "#fff1ce", pane = "#27414a", timber = "#683e31";
  const [limewash, paint, deep, fabric] = choose([
    ["#ffe0a2", "#2f887e", "#16514c", "#e26337"],
    ["#f5c5a5", "#32718a", "#213f55", "#db8332"],
    ["#b8ddcc", "#286e65", "#20423e", "#cc4b37"],
    ["#f8eaca", "#498399", "#254859", "#237f87"],
    ["#f2b88e", "#9d3e2e", "#673532", "#dd9e29"],
    ["#f8d68b", "#5a8261", "#264937", "#40816c"],
    ["#bfd9e2", "#38657b", "#233f53", "#eaad38"]
  ]);
  const clay = choose([
    ["#bf5537", "#c85e3f", "#963e27"], ["#a7432d", "#b34c32", "#853527"],
    ["#d77b4e", "#df8457", "#ad4933"], ["#8b4c3f", "#995748", "#6f362f"]
  ]);
  const storey = 3.36, height = floors*storey, front = 4;
  const posts = [-4.2, -1.4, 1.4, 4.2], bays = [-2.8, 0, 2.8];
  const curved = random() < .5, lattice = random() < .5;
  const box = (...args) => kit.box(house, ...args);
  const beam = (...args) => kit.beam(house, ...args);
  const plane = new THREE.PlaneGeometry();
  function panel(color, x, y, z, width, tall, angle = 0) {
    const face = kit.mesh(house, color, plane, x, y, z);
    face.scale.set(width, tall, 1);
    face.rotation.y = angle;
    return face;
  }
  function facets(color, points) {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(points.flat(), 3));
    kit.mesh(house, color, g);
  }

  box(limewash, 0, height/2, -.9, 8.6, height, 9.8);
  box("#c4a17d", 0, .13, 0, 8.85, .26, 11.96);
  box(cream, 0, .08, 6.14, 2.84, .16, .37);
  for (const s of sides) for (const end of sides) {
    box(cream, 4.21*s, height/2, -.9+end*4.77, .35, height, .432);
  }

  function hipRoof() {
    const vent=random()<.36;
    const rise=2.1+random()*(vent ? .18 : .83), y=height+.284, ridge=1.38+random()*.88;
    box(paint, 0, height+.05, 0, 9.38, .19, 12.22);
    box(cream, 0, height+.2, 0, 9.81, .17, 12.74);
    const corner = (x,z,t) => [x*4.86*(1-t), y+t*rise, z*(6.32*(1-t)+ridge*t)];
    // Graduate the courses to the hip lines instead of overhanging the corners.
    for (let i=0; i<14; i++) {
      const strip = [], lo=i/14, hi=(i+1)/14;
      for (const s of sides) {
        const a=corner(s,s,lo), b=corner(s,-s,lo), c=corner(s,-s,hi), d=corner(s,s,hi);
        strip.push(a,b,c, a,c,d, a,d,corner(-s,s,lo));
        if (hi<1) strip.push(corner(-s,s,lo),d,corner(-s,s,hi));
      }
      facets(clay[i%2], strip);
    }
    for (const s of sides) for (const t of sides) {
      beam(clay[2], corner(s,t,0), corner(s,t,1), .14);
    }
    box(clay[2], 0, y+rise, 0, .21, .19, 2*ridge+.19);
    if (vent) {
      // Louvered ridge lantern under a second, smaller pair of pitches.
      const top=y+rise;
      box(deep, 0, top-.056, 0, 1.26, .71, 2*ridge);
      for (let i=0; i<3; i++) box(cream, 0, top+.11*i, 0, 1.38, .049, 2*ridge+.09);
      box(cream, 0, top+.31, 0, 1.71, .103, 2*ridge+.34);
      for (const s of sides) {
        box(clay[1], .437*s, top+.484, 0, .932, .109, 2*ridge+.46).rotation.z=-s*.337;
        facets(clay[2], [[-.84,top+.35,s*ridge], [.84,top+.35,s*ridge], [0,top+.62,s*ridge]]);
      }
      box(clay[2], 0, top+.65, 0, .135, .12, 2*ridge+.48);
    }
  }
  hipRoof();

  // Windows along the lanes and rear courtyard. Flush panels keep distant
  // elevations light enough to repeat throughout the neighbourhood.
  function windowAt(x, y, z, angle) {
    const dx=Math.cos(angle), dz=-Math.sin(angle);
    const layer = (color, offset, lift, width, h, across=0) =>
      panel(color, x+across*dx-offset*dz, y+lift, z+across*dz+offset*dx, width, h, angle);
    layer(cream, .012, 0, 1.47, 1.87);
    layer(pane, .03, 0, 1.22, 1.65);
    layer(cream, .044, 0, .058, 1.66);
    layer(cream, .044, .24, 1.23, .065);
    for (const s of sides) layer(paint, .047, 0, .4, 1.68, s*.896);
    layer(deep, .065, -.898, 1.64, .102);
  }

  const fan = new THREE.CircleGeometry(1, 8, 0, Math.PI);
  function entrance(x, base, merchant) {
    const door=x===0, width=merchant ? 2.25 : 1.38;
    const h=door ? 2.33 : 1.68, top=base+2.55, y=top-h/2;
    panel(cream, x, y, front+.024, width+.24, h+.2);
    panel(door && !merchant ? deep : pane, x, y, front+.058, width, h);
    panel(cream, x, top-.45, front+.074, width, .067);
    panel(cream, x, y, front+.077, .07, h);
    if (curved && !merchant) {
      kit.mesh(house, cream, fan, x, top, front+.03).scale.set(.8, .47, 1);
      kit.mesh(house, pane, fan, x, top, front+.056).scale.set(.68, .36, 1);
      for (const s of sides) beam(cream, [x,top,front+.084], [x+s*.43,top+.292,front+.084], .045);
    } else {
      box(cream, x, top+.13, front+.072, width+.45, .16, .26);
    }
    if (!merchant) {
      for (const s of sides) {
        const sx=x+.985*s;
        panel(deep, sx, y, front+.052, .47, h);
        panel(paint, sx, y, front+.08, .389, h-.14);
        for (const lift of [-.32,.32]) panel(deep, sx, y+h*lift, front+.1, .41, .067);
      }
    } else if (!door) {
      box(timber, x, base+.87, front+.18, 2.36, .12, .43);
      for (let i=-3; i<=3; i++) {
        const bottle = choose([fabric, "#e29c3e", "#699469", "#ddb779"]);
        panel(bottle, x+.28*i, base+1.128, front+.2, .213, .416);
        panel(cream, x+.28*i, base+1.17, front+.217, .21, .088);
      }
    }
  }

  // Flowers and broad leaves sit outside the balcony rail.
  function planter(x, y, z) {
    box("#a95339", x, y, z, 1.53, .28, .37);
    box("#dd8653", x, y+.14, z, 1.62, .073, .43);
    const leaves = [], flowers = [];
    for (let i=-5; i<=5; i++) {
      const px=x+i*.127, h=.29+random()*.32, offset=random()*.33-.165;
      leaves.push([px-.11,y+.08,z+.03], [px+.103,y+.1,z], [px+offset,y+h,z+.21]);
      if (i%2) {
        const cy=y+h*.81;
        flowers.push([px-.103,cy,z+.245], [px,cy+.103,z+.21], [px+.109,cy-.022,z+.198]);
      }
    }
    facets(choose(["#477142", "#628c3c", "#34775c"]), leaves);
    facets(choose(["#e75357", "#ffd04a", "#ef6d4b"]), flowers);
  }
  function veranda(base, merchant) {
    box(cream, 0, base+storey-.13, .02, 8.95, .282, 11.99);
    box(deep, 0, base+storey-.28, 5.86, 8.89, .125, .18);
    for (const x of posts) {
      box(paint, x, base+1.67, 5.77, .2, 3.26, .2);
      box(cream, x, base+.47, 5.77, .34, .82, .34);
      box(cream, x, base+2.99, 5.77, .33, .24, .33);
      for (const s of sides) {
        if (s*x<4) beam(paint, [x,base+2.58,5.77], [x+s*.76,base+3.09,5.77], .113);
      }
    }
    if (!merchant) {
      for (const x of bays) {
        if (base===0 && x===0) continue;
        for (const h of [.31,1.08]) box(deep, x, base+h, 5.77, 2.73, .088, .128);
        for (let i=0; i<10; i++) {
          const left=x-1.305+i*.261, slant=lattice ? .26*(i%2 ? -1 : 1) : 0;
          const rail=panel(paint, left+.13, base+.7, 5.77, .078, .79);
          rail.rotation.z=slant;
        }
      }
      for (const s of sides) {
        box(deep, 4.2*s, base+1.08, 4.86, .126, .088, 1.82);
        for (const lift of [.68, .98, 1.28, 1.58]) {
          panel(paint, 4.2*s, base+.63, front+lift-.23, .082, .88, s*Math.PI/2);
        }
        if (base===0 || base===storey) planter(2.8*s, base+.85, 6);
      }
    }
  }

  for (let i=0; i<floors; i++) {
    const base=storey*i, merchant=!!shop && i===0;
    for (const x of bays) {
      entrance(x, base, merchant);
      windowAt(x, base+1.69, -5.8, Math.PI);
      for (const s of sides) windowAt(4.3*s, base+1.69, x-.9, s*Math.PI/2);
    }
    veranda(base, merchant);
  }

  if (shop) {
    for (const s of sides) planter(2.8*s, .46, 4.156);
    for (let i=-9; i<=9; i++) {
      const x=.46*i, stripe=i%2 ? fabric : cream;
      panel(stripe, x, 2.895, 5.213, .46, 2.287).rotation.x=-1.342;
      panel(stripe, x, 2.551, 6.328, .46, .205);
      facets(stripe, [[x-.23,2.45,6.328], [x+.23,2.45,6.328], [x,2.318,6.339]]);
    }
    const width=Math.min(6.7, Math.max(3.2, shop.length*.39+.86));
    box("#eab653", 0, 3.129, 6.215, width+.145, .86, .226);
    kit.sign(house, shop, 0, 3.129, 6.354, width, .768, {bg: deep, ink: cream, border: "#deb34f"});
  }
  return kit.finish(house);
};
