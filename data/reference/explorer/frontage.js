// The market's perimeter is centred 12 m south of the hall. Allow a metre
// beyond its carriageways, both for the built model and for walking collisions.
globalThis.explorerFootprintVisible = ({ring}) =>
  ring.every(([x]) => x < -47) || ring.every(([x]) => x > 47) ||
  ring.every(([,z]) => z < -51) || ring.every(([,z]) => z > 75);

globalThis.explorerFrontages = function (T, data, ground) {
  const town = new T.Group(), kit = MarindiKit(T);
  town.name = "Marindi frontages";
  const entrances = town.userData.entrances = new Map();
  const cream = "#fff2d6", iron = "#303939", timber = "#654637";
  const sides = [-1,1];
  const clamp = (x,lo,hi) => Math.max(lo,Math.min(x,hi));
  const mix = (a,b,t) => a.map((v,i) => v+(b[i]-v)*t);
  const atHeight = ([x,z], y) => [x,y,z];
  const distance = (a,b) => Math.hypot(a[0]-b[0],a[1]-b[1]);
  function edge([x,z],[u,v]) {
    const length = Math.hypot(u-x,v-z);
    const dx = (u-x)/length, dz = (v-z)/length;
    // In a clockwise footprint +Z in the builder's frame points outside.
    const along = ([a,b]) => (a-x)*dx+(b-z)*dz;
    const depth = ([a,b]) => (a-x)*dz-(b-z)*dx;
    const point = (s,d) => [x+s*dx-d*dz, z+s*dz+d*dx];
    const nearest = p => point(clamp(along(p),0,length),0);
    return {length, along, depth, point, nearest, yaw: Math.atan2(-dz,dx)};
  }
  const edges = ring => ring.map((p,i) => edge(p,ring[(i+1)%ring.length]));
  function clip(ring, inside) {
    const out = [];
    let a = ring.at(-1);
    for (const b of ring) {
      const da = inside(a), db = inside(b);
      // Vertices on the line are already emitted by the inclusive test.
      if (da*db<0) out.push(mix(a,b,da/(da-db)));
      if (db>=0) out.push(b);
      a = b;
    }
    return out;
  }

  // Sun bleaching, mineral stains and repeating seams are baked once and
  // shared. UVs follow metres along each facade and up each roof pitch.
  function surface(metal) {
    const n = 256, pixels = new Uint8Array(n*n*4), rand = kit.random(419);
    for (let j=0; j<n; j++) for (let i=0; i<n; i++) {
      const a = i*Math.PI*2/n, b = j*Math.PI*2/n;
      const mottling = Math.sin(2*a+Math.sin(7*b))*5 + Math.cos(5*b-3*a)*4 + Math.sin(11*a+13*b)*3;
      const seam = metal ? 22*Math.sin(16*a)+10*Math.cos(32*a)-(i<3 || j<3 ? 32 : 0) : 0;
      const v = clamp(Math.round((metal ? 207 : 233)+mottling+seam+32*rand()-16),0,255);
      pixels.set([v,v,v,255], (i+j*n)*4);
    }
    const map = new T.DataTexture(pixels,n,n);
    map.wrapS = map.wrapT = T.RepeatWrapping;
    map.generateMipmaps = map.needsUpdate = true;
    map.magFilter = T.LinearFilter;
    map.minFilter = T.LinearMipmapLinearFilter;
    map.anisotropy = 4;
    return new T.MeshStandardMaterial({map, vertexColors:true, roughness:metal ? .64 : .93, side:T.DoubleSide});
  }
  const plaster = surface(false), roofing = surface(true);
  const colors = new Map(), blocks = new Map();
  function batch() {
    const positions = [], tint = [], uv = [], indices = [];
    function face(color, vertices, coords, shade) {
      if (!colors.has(color)) colors.set(color,new T.Color(color));
      const {r,g,b} = colors.get(color), offset = positions.length/3;
      vertices.forEach((v,i) => {
        const f = shade ? shade[i] : 1;
        positions.push(...v);
        tint.push(r*f,g*f,b*f);
        uv.push(coords[i][0]/2.56,coords[i][1]/2.56);
        if (i>=2) indices.push(offset,offset+i-1,offset+i);
      });
    }
    function finish(material) {
      if (!positions.length) return;
      const geo = new T.BufferGeometry();
      geo.setIndex(indices);
      for (const [name,values,n] of [["position",positions,3],["color",tint,3],["uv",uv,2]]) {
        geo.setAttribute(name,new T.Float32BufferAttribute(values,n));
      }
      geo.computeVertexNormals();
      kit.mesh(town,material,geo);
    }
    return {face,finish};
  }
  function block(x,z) {
    const key = Math.floor(x/100)+"/"+Math.floor(z/100);
    if (!blocks.has(key)) blocks.set(key,{walls:batch(), roofs:batch(), props:new T.Group()});
    return blocks.get(key);
  }

  const roads = [], walk = data.journeys?.walk.points || [];
  const route = walk.slice(1).map((p,i) => edge(walk[i],p));
  for (const road of data.roads) {
    road.points.slice(1).forEach((p,i) => {
      const segment = edge(road.points[i],p);
      if (segment.length>0) roads.push({...segment, road});
    });
  }
  function nearestStreet(p) {
    let best = Infinity, q;
    for (const r of roads) {
      const near = r.nearest(p), d = distance(p,near)-r.road.width/2;
      if (d<best) { best=d; q=near; }
    }
    return q;
  }
  const palettes = [
    ["#efbd76","#215653","#a34b38"], ["#f1dfbf","#57796b","#aa5441"],
    ["#d9b597","#477889","#849397"], ["#e6cc98","#405865","#884638"],
    ["#b2c9bc","#285960","#577877"], ["#f5e5ce","#734939","#a96147"],
    ["#b3cbd2","#365069","#687979"], ["#e2af93","#446555","#873f2a"]
  ];

  // The wheel rims and the frame share the porch's local XY plane.
  function bicycle(parent) {
    const frame = "#215756", spoke = "#a7afa8", rubber = "#302c2a";
    const tube = (a,b,r=.037,color=frame) => kit.beam(parent,color,[...a,0],[...b,0],r);
    for (const x of [-.54,.54]) {
      kit.mesh(parent,rubber,new T.TorusGeometry(.322,.027,6,24),x,.35,0);
      kit.mesh(parent,spoke,new T.TorusGeometry(.296,.009,4,24),x,.35,0);
      for (let j=0; j<16; j++) {
        const a = j*Math.PI/8;
        tube([x,.35],[x+.293*Math.cos(a),.35+.293*Math.sin(a)],.006,spoke);
      }
    }
    const crank = [-.12,.34], saddle = [-.23,.86], stem = [.4,.9];
    tube([-.54,.35],crank);
    tube([-.54,.35],saddle);
    tube(saddle,crank);
    tube(crank,stem);
    tube(saddle,stem);
    tube([.54,.35],[.36,1.05]);
    tube([.36,1.05],[.27,1.12],.028,spoke);
    kit.box(parent,rubber,.27,1.12,0,.03,.03,.52);
    kit.sphere(parent,timber,-.23,.89,0,.15,.043,.09,7);
    kit.mesh(parent,iron,new T.TorusGeometry(.101,.014,4,16),-.12,.34,.075);
    kit.beam(parent,iron,[-.54,.35,.075],[-.12,.434,.075],.022);
    kit.beam(parent,iron,[-.54,.35,.075],[-.12,.244,.075],.022);
    kit.cylinder(parent,"#a16b42",.57,.93,0,.213,.16,.28,9);
    for (let i=0; i<5; i++) {
      const r = .173+i*.011;
      kit.cylinder(parent,"#d19759",.57,.83+i*.054,0,r,r,.016,9);
    }
  }

  function basket(parent,random,hanging) {
    const terracotta = hanging ? "#a77746" : "#b7623c";
    kit.cylinder(parent,terracotta,0,.19,0,.248,.17,.38,10);
    kit.cylinder(parent,"#d59363",0,.353,0,.27,.27,.08,10);
    kit.cylinder(parent,"#42352a",0,.397,0,.237,.237,.014,10);
    if (hanging) for (const side of sides) {
      kit.beam(parent,timber,[side*.245,.36,0],[0,1.15,0],.017);
    }
    const bloom = random()<.5 ? "#e13e78" : "#ff7438";
    for (let j=0; j<17; j++) {
      const angle = j*2.4, r = .26+.25*random(), h = .2+random()*.43;
      const dx = Math.cos(angle), dz = Math.sin(angle), color = ["#49652f","#7f9537","#466932"][j%3];
      const stem = [0,.38,0], tip = [r*dx,.39+h*(hanging ? -.28 : 1),r*dz];
      const side = [.58*r*dx,.43+h*.82,.58*r*dz];
      for (const s of sides) {
        const points = [stem,[side[0]+s*dz*.077,side[1],side[2]-s*dx*.077],tip];
        const g = new T.BufferGeometry();
        g.setAttribute("position",new T.Float32BufferAttribute(points.flat(),3));
        g.computeVertexNormals();
        kit.mesh(parent,color,g);
      }
      if (j%3===0) kit.sphere(parent,bloom,...side,.081,.072,.077,5);
    }
  }

  function build(b) {
    const ring = b.ring, perimeter = edges(ring);
    const [x,z] = [0,1].map(i => ring.reduce((s,p) => s+p[i],0)/ring.length);
    const {walls,roofs,props} = block(x,z);
    let seed = 41;
    for (const c of b.id) seed = Math.imul(seed ^ c.charCodeAt(0),16777619);
    const random = kit.random(seed ^ seed>>>16);
    const home = !!b.addressId && b.addressId===data.home?.addressId;
    const orchard = home || /^[46] Orchard Lane(,|$)/.test(b.address);
    const civic = !!b.name || b.kind==="service";
    const [wash,paint,metal] = palettes[home ? 0 : Math.floor(random()*palettes.length)];
    const frontPoint = b.entrance || nearestStreet([x,z]) || ring[0];
    const rank = e => distance(frontPoint,e.nearest(frontPoint)) + (e.length<4 ? 8 : 0) - .001*e.length;
    const front = perimeter.reduce((a,e) => rank(e)<rank(a) ? e : a);
    const levels = ring.map(p => ground(...p));
    const base = Math.max(...levels)+.22, foot = Math.min(...levels)-.32;
    const storey = civic ? 3.55 : 3.04+random()*.32;
    const floors = b.floors ?? (orchard ? 1 : civic ? 2 : random()<.7 ? 1 : random()<.9 ? 2 : 3);
    const top = base + floors*storey;
    const concave = perimeter.some(e => ring.some(p => e.depth(p)<-.001));
    // Number 4 keeps the red corrugated roof of the street illustration.
    const roofType = home ? "metal" : b.roof ?? (civic || random()<.23 ? "concrete" : "metal");
    const flat = roofType==="concrete";
    const rich = orchard || civic || (!b.generated && route.some(e => distance([x,z],e.nearest([x,z])) < 37));
    // A deep porch at an acute corner would shift the door along the wall.
    const inset = front.point(front.along(frontPoint),-1.26);
    const narrow = perimeter.some(e => e.depth(inset)<-.75);
    const porch = orchard ? 1.94 : narrow || b.kind==="store" ? .48 : civic ? 1.68 : b.generated ? .9 : 1.26;
    // Recess the walls behind the actual eaves. Clipping also handles
    // triangular parcels and the short bevels of the Atlas roofs.
    const body = (concave ? [front] : perimeter).reduce((poly,e) =>
      clip(poly,p => e.depth(p)-(e===front ? porch : .34)),ring);
    const shell = body.length>=3 ? body : ring;
    const wallEdges = edges(shell).filter(e => e.length>.001);
    const entrance = wallEdges.reduce((a,e) => Math.abs(front.depth(e.point(e.length/2,0))-porch)
      < Math.abs(front.depth(a.point(a.length/2,0))-porch) ? e : a);

    function strip(e,color,s,y,d,w,h,shade) {
      const a = e.point(s-w/2,d), c = e.point(s+w/2,d);
      walls.face(color,[atHeight(a,y),atHeight(c,y),atHeight(c,y+h),atHeight(a,y+h)],
        [[0,0],[w,0],[w,h],[0,h]],shade);
    }
    function slab(poly,y,color) {
      if (!concave) return walls.face(color,poly.map(p => atHeight(p,y)),poly);
      const points = poly.map(p => new T.Vector2(...p));
      for (const triangle of T.ShapeUtils.triangulateShape(points,[])) {
        const face = triangle.map(i => poly[i]);
        walls.face(color,face.map(p => atHeight(p,y)),face);
      }
    }
    slab(ring,base,"#c8af93");
    slab(ring,top,flat ? "#bfb2a2" : "#c8ac89");
    // Rotate the seam texture across the slope for courses of clay tiles.
    // Bundled thatch follows the fall of the roof, with finer ridges.
    const tile = roofType==="tile", thatch = roofType==="thatch";
    const slope = (thatch ? .66 : tile ? .44 : .34)+random()*.12;
    const cover = tile ? "#bd6540" : thatch ? "#bc985e" : metal;
    // The nearest-eave rule would fold a pitched roof through a re-entrant
    // corner. Place a common apex where every eave faces it instead.
    let apex, rise;
    if (concave && !flat) {
      const kernel = perimeter.reduce((poly,e) => clip(poly,e.depth),ring);
      if (!kernel.length) throw Error("No common roof apex for "+b.id);
      apex = [0,1].map(i => kernel.reduce((s,p) => s+p[i],0)/kernel.length);
      rise = slope*Math.min(...perimeter.map(e => e.depth(apex)));
    }
    for (const e of perimeter) {
      const band = (c,y,h) => strip(e,c,e.length/2,y,0,e.length,h);
      band("#796d60",foot,base-foot);
      band("#d7c5a9",base-.085,.085);
      band(flat ? "#cbbfa9" : cream,top-.19,flat ? .54 : .19);
      band(flat ? "#f5e7cc" : timber,top-.24,.05);
      if (flat) continue;
      // Each hip is the portion of the footprint closest to this eave.
      const hip = apex ? [e.point(0,0),e.point(e.length,0),apex] :
        perimeter.reduce((poly,q) => q===e ? poly : clip(poly,p => q.depth(p)-e.depth(p)),ring);
      if (hip.length<3) continue;
      const roof = p => atHeight(p,top+(p===apex ? rise : slope*e.depth(p)));
      roofs.face(cover,hip.map(roof),hip.map(p => tile ? [e.depth(p)*.52,e.along(p)*6.4] :
        [e.along(p)*(thatch ? 3.2 : 1),e.depth(p)]));
      if (rich) {
        for (let j=0; j<hip.length; j++) {
          const a = hip[j], b = hip[(j+1)%hip.length];
          if (distance(a,b)>.1 && e.depth(a)+e.depth(b)>.1 && a[0]<b[0])
            kit.beam(props,"#8d4a39",roof(a),roof(b),.105);
        }
      }
    }
    if (flat && b.kind!=="store" && random()<(rich ? .66 : .22)) {
      const cx = x+.5, cz = z-.5;
      kit.box(props,"#ac9c8b",cx,top+.32,cz,2.1,.64,2.1);
      kit.cylinder(props,iron,cx,top+1.52,cz,.85,.85,1.76,12);
      for (let j=0; j<5; j++) kit.cylinder(props,"#485153",cx,top+.82+j*.37,cz,.883,.883,.065,12);
      kit.cylinder(props,iron,cx,top+2.49,cz,.42,.8,.18,12);
    }

    for (const e of wallEdges) {
      const main = e===entrance, w=e.length;
      const panel = (c,...args) => strip(e,c,...args);
      const box = (c,s,y,d,width,h,depth) => {
        const [u,v] = e.point(s,d);
        kit.box(props,c,u,y,v,width,h,depth).rotation.y = e.yaw;
      };
      const door = clamp(e.along(frontPoint),Math.min(w/2,1.32),Math.max(w/2,w-1.32));
      if (main) {
        // Navigation yaw looks from outside toward the recessed door.
        const [u,v] = e.point(door,.068);
        entrances.set(b.id,{x:u,z:v,yaw:-e.yaw});
      }
      for (let floor=0; floor<floors; floor++) {
        const y = base+floor*storey;
        panel(wash,w/2,y,0,w,storey,[.58,.58,main ? .5 : .81,main ? .5 : .81]);
        panel(paint,w/2,y,.012,w,.22);
        if (floor) panel(cream,w/2,y-.15,.024,w,.15);
        const bays = b.kind==="store" ? 0 : Math.floor(w/(main ? 3.1 : 3.85));
        for (let i=0; i<bays; i++) {
          const s = w*(i+.5)/bays;
          if (main && Math.abs(s-door)<1.9) continue;
          panel(cream,s,y+.82,.025,1.52,1.72);
          panel("#243538",s,y+.9,.045,1.34,1.56,[.59,.66,1.3,1.5]);
          if (!main && !rich) continue;
          panel(paint,s,y+.9,.07,.07,1.56);
          panel(cream,s,y+2.08,.063,1.34,.06);
          for (const side of sides) {
            const leaf = s+side*.94;
            panel(paint,leaf,y+.87,.075,.53,1.62);
            if (rich) {
              for (let j=0; j<12; j++) panel("#183c39",leaf,y+.96+j*.125,.091,.41,.035);
              box(cream,leaf,y+1.01,.108,.07,.063,.071);
            }
          }
          if (rich) box(cream,s,y+.82,.117,1.67,.11,.24);
        }
        if (!main) continue;
        panel(cream,door,y,.034,1.48,2.57);
        panel(iron,door,y,.051,1.27,2.47);
        panel(paint,door,y,.068,1.14,2.14);
        panel(cream,door,y+2.13,.089,1.28,.074);
        if (rich) {
          for (const s of sides) for (const h of [.52,1.53]) {
            panel("#1f403a",door+s*.253,y+h-.42,.08,.439,.84);
            panel(paint,door+s*.253,y+h-.38,.09,.38,.76);
          }
          box("#d6aa59",door+.43,y+1,.136,.075,.164,.1);
        }
        if (floor) {
          box("#dccaa9",w/2,y-.08,porch/2,w,.16,porch);
          box(paint,w/2,y+.97,porch-.22,w,.09,.1);
          for (let s=.15; s<w; s+=rich ? .27 : .45) panel(paint,s,y,porch-.22,.055,.94);
        }
      }
      if (!main || w<3 || b.kind==="store") continue;
      const outer = porch-.24;
      const posts = Math.max(2,Math.ceil(w/4.2));
      box(paint,w/2,top-.23,outer,w,.15,.19);
      for (let j=0; j<=posts; j++) {
        const s = .25+(w-.5)*j/posts;
        if (Math.abs(s-door)<.74) continue;
        box(cream,s,(base+top)/2,outer,.18,top-base,.18);
        if (rich) {
          box(paint,s,base+.315,outer,.29,.63,.29);
          box(cream,s,top-.41,outer,.34,.23,.34);
          for (const side of sides) {
            if (s+side*.66<0 || s+side*.66>w) continue;
            kit.beam(props,cream,atHeight(e.point(s,outer),top-.99),
              atHeight(e.point(s+side*.66,outer),top-.28),.103);
          }
        }
      }
      const sign = (text,s,y,d,width,h,style) => {
        const [u,v] = e.point(s,d);
        kit.sign(town,text,u,y,v,width,h,style).rotation.y = e.yaw;
      };
      function place(s,y,d) {
        const item = new T.Group(), [u,v] = e.point(s,d);
        item.rotation.y = e.yaw;
        item.position.set(u,y,v);
        props.add(item);
        return item;
      }
      if (rich && w>6) {
        const side = door>w/2 ? -1 : 1;
        basket(place(door+side*1.6,base,outer-.33),random,false);
        basket(place(door+side*2.25,top-1.42,outer-.25),random,true);
        if (home) {
          const cycle = place(door+side*3.93,base,outer-.462);
          cycle.rotation.x = -.105;
          bicycle(cycle);
          // A pierced timber valance shades the veranda.
          for (let s=.14; s<w-.13; s+=.238) {
            const point = [s,top-.508];
            for (const k of sides) {
              const a = e.point(point[0],outer+.095), c = e.point(s+.119*k,outer+.095);
              kit.beam(props,cream,atHeight(a,point[1]),atHeight(c,top-.29),.061);
            }
          }
        } else if (!civic && w>10 && random()<.55) {
          const s = door+side*4;
          box(timber,s,base+2.29,outer-.08,3.8,.019,.019);
          for (let j=0; j<4; j++) {
            const length = .73+random()*.51, pos = s+j*.8-1.2;
            panel(["#b64f37","#f3dfb0","#5a8492","#e9ac60"][j],pos,base+2.3-length,outer-.07,.72,length);
            panel(cream,pos,base+2.39-length,outer-.05,.72,.043);
          }
        }
      }
      if (b.name) {
        const width = Math.min(w-.3,Math.max(3.1,b.name.length*.22)), s = clamp(door,width/2,w-width/2);
        box("#bf9653",s,base+2.93,outer,width+.14,.77,.21);
        sign(b.name,s,base+2.93,outer+.12,width,.67,{bg:"#1e5052",ink:cream});
      }
      if (orchard) {
        const gate = door + (e.along(frontPoint)>door ? .96 : -.96);
        for (const side of sides) {
          const post = door+.96*side;
          box(wash,post,base+.81,outer,.38,1.62,.39);
          box(cream,post,base+1.65,outer,.48,.12,.48);
          const end = side<0 ? 0 : w;
          // Leave one open bay next to the gate for the cycle.
          const start = home && side<0 ? Math.max(0,door-5.8) : post;
          const span = Math.abs(start-end);
          if (span>.01) {
            box(wash,(start+end)/2,base+.43,outer,span,.86,.21);
            box(cream,(start+end)/2,base+.91,outer,span,.1,.29);
          }
        }
        sign(b.address.split(" ")[0],gate,base+1.29,outer+.21,.31,.4,
          {bg:cream,ink:iron,border:iron,font:"bold 80px sans-serif"});
        for (let j=-6; j<=6; j++) {
          const h = 1.08+.23*(j/6)**2;
          box(cream,door+.116*j,base+.07+h/2,outer,.068,h,.065);
        }
        for (const h of [.22,.97]) box(cream,door,base+h,outer+.048,1.54,.085,.057);
      }
    }
  }

  for (const b of data.buildings) if (explorerFootprintVisible(b)) build(b);

  // Place supports a metre past the carriageway, leaving intersections,
  // entrances and bridge decks clear. The central line carries the lamps.
  const poles = town.userData.poles = [];
  const clear = ([x,z]) => !(Math.abs(x)<48 && z>-52 && z<76) &&
    !data.bridges?.some(b => Math.hypot(b.x-x,b.z-z)<40) &&
    !roads.some(e => distance([x,z],e.nearest([x,z])) < e.road.width/2+.5) &&
    !poles.some(p => Math.hypot(x-p.x,z-p.z)<7) &&
    !data.buildings.some(b => b.ring.some(([u]) => u>x-.5) && b.ring.some(([u]) => u<x+.5) &&
      b.ring.some(([,v]) => v>z-.5) && b.ring.some(([,v]) => v<z+.5));
  const circuits = new Map();
  for (const e of roads) {
    const {name,width} = e.road;
    if (width<4 || e.length<12) continue;
    if (!circuits.has(name)) circuits.set(name,[]);
    const n = Math.ceil(e.length/34), verge = width/2+1;
    for (let i=0; i<n; i++) {
      const s = e.length*(i+.5)/n;
      const [x,z] = e.point(s,verge);
      if (!clear([x,z])) continue;
      const y = ground(x,z), {props} = block(x,z);
      const wire = offset => atHeight(e.point(s,verge+offset),y+7.13);
      const pole = {x,z,radius:.48};
      poles.push(pole);
      circuits.get(name).push({x,z,wire});
      kit.cylinder(props,"#665849",x,y+3.45,z,.103,.155,7.36,8);
      kit.beam(props,iron,wire(-1),wire(1),.101);
      for (const side of sides) {
        const [u,,v] = wire(side*.82);
        kit.cylinder(props,"#afb4a9",u,y+7.22,v,.068,.083,.22,6);
      }
      const [u,v] = e.point(s,verge-1.6);
      kit.beam(props,iron,[x,y+5.25,z],[u,y+5.97,v],.068);
      kit.box(props,"#5d6260",u,y+5.94,v,.36,.15,.76).rotation.y = e.yaw;
      kit.box(props,"#fff4cd",u,y+5.85,v,.29,.05,.6).rotation.y = e.yaw;
    }
  }
  for (const line of circuits.values()) {
    for (let i=0; i<line.length; i++) {
      const a = line[i], {walls} = block(a.x,a.z);
      for (const b of line.slice(i+1)) {
        const d = Math.hypot(a.x-b.x,a.z-b.z);
        if (d>53 || line.some(c => c!==a && c!==b &&
          Math.hypot(c.x-a.x,c.z-a.z)+Math.hypot(c.x-b.x,c.z-b.z)<d+1)) continue;
        for (const offset of [-.82,0,.82]) {
          const from = a.wire(offset), to = b.wire(offset);
          const step = t => {
            const p = mix(from,to,t);
            p[1] += (offset ? .2 : .04) - d*.108*t*(1-t);
            return p;
          };
          for (let j=0; j<8; j++) {
            const p = step(j/8), q = step((j+1)/8);
            const over = ([x,y,z]) => [x,y+.035,z];
            const side = ([x,y,z]) => [x+.04*(a.z-b.z)/d,y,z+.04*(b.x-a.x)/d];
            const uv = [[0,0],[1,0],[1,.04],[0,.04]];
            walls.face(iron,[p,q,side(q),side(p)],uv);
            walls.face(iron,[p,q,over(q),over(p)],uv);
          }
        }
      }
    }
  }
  for (const {walls,roofs,props} of blocks.values()) {
    walls.finish(plaster);
    roofs.finish(roofing);
    if (props.children.length) town.add(...kit.finish(props).children.filter(o => o.isMesh));
  }
  return town;
};
