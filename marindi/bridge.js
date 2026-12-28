// A through-arch road bridge. Its centre sits over the channel and both
// approaches meet the road at y = 0. Length includes the two approaches.
globalThis.MarindiBridge = function (kit, {length = 92, width = 14} = {}) {
  const {box, cylinder, sphere, beam} = kit;
  const bridge = new THREE.Group();
  bridge.name = "Marindi river bridge";
  const sides = [-1, 1], half = length/2, span = length/4, edge = width/2;
  const archX = edge-.43, curb = edge-2.03;
  const teal = "#166862", iron = "#123e44", jade = "#328f80", brass = "#edaa40";
  const stone = "#ca915a", cap = "#ffe1a3", sand = "#e7b577", cream = "#fff3c9";
  const slab = (...args) => box(bridge, ...args);
  const girder = (...args) => beam(bridge, ...args);
  const road = z => Math.min(4, 4*(half-Math.abs(z))/span);

  // The walks, parapets and road markings follow the same grade as the deck.
  function strip(color, x, w, y, h, start, end) {
    const rise = road(end)-road(start);
    const slope = Math.atan2(rise, end-start);
    // Align the top edge of each tilted slab with its neighbour.
    const centerY = (road(start)+road(end))/2 + y - h*Math.cos(slope)/2;
    const centerZ = (start+end)/2 + h*Math.sin(slope)/2;
    slab(color, x, centerY, centerZ, w, h, Math.hypot(end-start, rise)).rotation.x = -slope;
  }

  function deck() {
    for (const [a,b] of [[-half,-span],[-span,span],[span,half]]) {
      strip(stone, 0, width, -.09, .83, a, b);
      strip("#856956", 0, width-.15, 0, .13, a, b);
      const n = Math.round((b-a)/4.5);
      for (let i=0; i<n; i++) {
        const z = a + (b-a)*(i+.5)/n;
        strip(cream, 0, .203, .033, .04, z-1.31, z+1.31);
      }
      for (const s of sides) {
        strip(sand, s*(edge-1.02), 2.04, .23, .36, a, b);
        strip(cap, s*curb, .23, .261, .27, a, b);
        strip(cream, s*(curb-.35), .138, .031, .047, a, b);
        strip(iron, s*(edge-.056), .16, -.26, .446, a, b);
        strip(cream, s*(edge-.06), .224, -.159, .143, a, b);
        strip(teal, archX*s, .173, 1.403, .162, a, b);
        strip(jade, archX*s, .102, 1.096, .092, a, b);
        strip(teal, archX*s, .106, .777, .09, a, b);
        for (let j=0; j<2*n; j++) {
          const z = a + (b-a)*j/(2*n);
          slab(teal, archX*s, road(z)+.74, z, .137, 1.136, .137);
        }
      }
    }
    for (const s of sides) {
      // Solid approach walls taper down to the bank beneath the sloping deck.
      const wedge = new THREE.Shape();
      wedge.moveTo(0,0);
      wedge.lineTo(span,0);
      wedge.lineTo(0,4);
      wedge.closePath();
      const wall = kit.mesh(bridge, stone, new THREE.ExtrudeGeometry(wedge,
        {depth:width-.44, bevelEnabled:false}), s*(edge-.22), -.32, span*s);
      wall.rotation.y = -s*Math.PI/2;
      for (const side of sides) {
        const x = side*archX;
        slab(stone, x, .707, s*(half-.36), .686, 1.414, .66);
        slab(cap, x, 1.471, s*(half-.36), .754, .179, .745);
        slab(stone, x, 2.33, s*span, 1.814, 4.66, 2.42);
        slab(sand, x, .51, s*span, 2.05, 1.02, 2.741);
        for (const h of [1.032, 3.319, 4.405]) slab(cap, x, h, s*span, 2, .28, 2.692);
        slab(teal, x, 4.696, s*span, 1.601, .42, 2.16);
      }
    }
    for (let j=-6; j<=6; j++) slab(iron, 0, 3.043, j*span/7, width-.558, .317, .375);
  }

  function arches() {
    // A pair of braced, tapered ribs with vertical suspenders. Keep overhead
    // bracing away from the lower ends of the arch to clear the bus.
    const rib = (s, i, upper) => {
      const t = i/8;
      return [s*archX, 4.81 + 9.135*(1-t*t) + (upper ? 1.026 + .648*t*t : 0), span*t];
    };
    for (const s of sides) {
      for (let i=-8; i<8; i++) {
        const low = rib(s,i,false), high = rib(s,i,true);
        const nextLow = rib(s,i+1,false), nextHigh = rib(s,i+1,true);
        girder(teal, low, nextLow, .474, .48);
        girder(jade, high, nextHigh, .601, .566);
        girder(iron, low, high, .206);
        girder(teal, i<0 ? low : high, i<0 ? nextHigh : nextLow, .203);
        if (i > -8) {
          girder(iron, [low[0],4.21,low[2]], low, .16);
          slab(brass, low[0], low[1], low[2], .597, .455, .479);
          slab(jade, low[0], 4.79, low[2], .331, 1.151, .331);
        }
      }
      girder(iron, rib(s,8,false), rib(s,8,true), .206);
    }
    for (let j=-5; j<=5; j+=2) {
      girder(teal, rib(-1,j,true), rib(1,j,true), .396, .438);
      if (j === 5) continue;
      for (const s of sides) girder(iron, rib(s,j,true), rib(-s,j+2,true), .201);
    }
  }

  function lamps() {
    for (const side of sides) for (const end of sides) {
      for (const t of [1.125,1.773]) {
        const x = side*archX, z = t*span*end, y = road(z);
        slab(stone, x, y+.818, z, .871, 1.461, .871);
        slab(cap, x, y+1.536, z, 1.013, .243, 1.013);
        cylinder(bridge, iron, x, y+2.724, z, .136, .212, 2.348, 8);
        cylinder(bridge, brass, x, y+3.782, z, .425, .182, .358, 8);
        cylinder(bridge, cream, x, y+4.372, z, .49, .396, .873, 8);
        cylinder(bridge, teal, x, y+5, z, .091, .664, .473, 8);
        sphere(bridge, brass, x, y+5.298, z, .127,.182,.127, 6);
      }
    }
  }

  function vehicle(bus) {
    const body = new THREE.Group();
    const length = bus ? 9.42 : 4.475, width = bus ? 2.48 : 1.973;
    const paint = bus ? "#f8a621" : "#c13a27", glass = "#233e48";
    const half = length/2, sideX = width/2;
    const part = (...args) => box(body,...args);
    body.position.set((bus ? -1 : 1)*curb/2, 4, (bus ? -.19 : .348)*span);
    body.rotation.y = bus ? 0 : Math.PI;
    bridge.add(body);
    part("#303333", 0,.46,0,width-.43,.281,length-.358);
    part(paint, 0,.913,0,width,1.017,length);
    part(cream, 0,1.172,0,width+.039,.113,length+.038);
    if (bus) {
      part(cream, 0,2.073,0,width-.073,1.469,length-.075);
      part(glass, 0,2.069,0,width-.025,1.152,length-.125);
      part(teal, 0,2.887,0,width+.064,.191,length+.031);
      part(cream, 0,3.051,0,width-.196,.172,length-.312);
      for (const z of [-2.156,1.852]) part("#b5c3b9",0,3.193,z,1.636,.187,1.277);
      for (let i=-4; i<=4; i++) part(cream,0,2.08,i*1.133,width+.021,1.352,.111);
      for (const s of sides) {
        part(glass,0,2.065,s*(half-.023),width-.178,1.106,.084);
        part(cream,0,2.065,s*half,.082,1.142,.092);
      }
    } else {
      part(glass, 0,1.631,-.194,width-.324,.676,2.487);
      part(cream, 0,2.008,-.194,width-.298,.164,2.51);
      part(cream, 0,2.116,-.194,width-.449,.091,2.258);
      for (const z of [-1.4,-.23,.99]) part(paint,0,1.585,z,width-.274,.804,.102);
    }
    for (const s of sides) {
      part("#bdc2b9",0,.495,s*half,width,.209,.179);
      for (const side of sides) {
        part(s===1 ? cream : "#bf2916",side*(sideX-.291),.916,s*(half+.024),.372,.241,.077);
        const r = bus ? .503 : .372;
        const x = side*(sideX-.084), z = s*half*.643;
        cylinder(body, "#292727", x,r,z,r,r,.321,12).rotation.z = Math.PI/2;
        cylinder(body, cream, side*(sideX+.092),r,z,.552*r,.552*r,.066,8).rotation.z = Math.PI/2;
      }
    }
  }

  deck();
  arches();
  lamps();
  vehicle(true);
  vehicle(false);
  return kit.finish(bridge);
};
