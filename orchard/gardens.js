// The same leaves are drawn individually at the gate and in sprays further
// along the street. Cutouts leave gaps for sunlight in the shadow map too.
function orchardLeaves(T, random) {
  if(typeof document === "undefined")return null;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 2048;
  const c = canvas.getContext("2d");
  const pick = a => a[Math.floor(random()*a.length)];
  const {sin,cos,PI} = Math;
  const greens = ["#294620","#435c24","#638136","#8eaa40","#344f29","#567132"];
  const pinks = ["#a00858","#dc0d72","#fc428d","#ed2283","#ff76ae"];
  const reds = ["#be2721","#e74334","#fc6628","#ff9271"];
  const golds = ["#ec9935","#ffbd22","#f3df74","#fff3b5"];
  function stem(x,y,u,v,width,color) {
    c.strokeStyle = color;
    c.lineWidth = width;
    c.beginPath();
    c.moveTo(x,y);
    c.lineTo(u,v);
    c.stroke();
  }
  function blade(x,y,angle,length,width,color,detail=false) {
    c.save();
    c.translate(x,y);
    c.rotate(angle);
    c.scale(width,length);
    c.beginPath();
    c.moveTo(0,0);
    c.bezierCurveTo(-.51,-.14,-.81,-.55,0,-1);
    c.bezierCurveTo(.55,-.68,.64,-.25,0,0);
    const g = c.createLinearGradient(-.5,0,.5,-.05);
    g.addColorStop(0,color);
    g.addColorStop(detail ? .46 : .47,color);
    g.addColorStop(.5,detail?"#edf49c":"#ffffff83");
    g.addColorStop(detail ? .54 : .525,color);
    g.addColorStop(1,color);
    c.fillStyle = g;
    c.fill();
    c.clip();
    const shade = c.createLinearGradient(-.42,0,.45,0);
    shade.addColorStop(0,"#00080055");
    shade.addColorStop(.47,"#000c0027");
    shade.addColorStop(.52,"#fff8a62a");
    shade.addColorStop(1,"#fff8cd00");
    c.fillStyle = shade;
    c.fillRect(-1,-1,2,1);
    if(detail) {
      for(let j=0;j<27;j++)for(const d of [-1,1]) {
        const h = -.034*j;
        stem(0,h,d*.55,h-.15-random()*.05,.008,"#dbe28985");
      }
      for(let j=0;j<240;j++) {
        c.fillStyle = random()<.47 ? "#fff59d22" : "#182d0919";
        c.fillRect(random()-.5,-random(),random()*.018,.006);
      }
    }
    c.restore();
  }
  function flower(x,y,size,palette) {
    for(let i=0;i<3;i++) {
      const a = i*2.094 + .42*random();
      blade(x,y,a,size*(.72+random()*.5),size*.87,pick(palette));
    }
    c.fillStyle = "#fff2aa";
    c.beginPath();
    c.arc(x,y,size*.11,0,PI*2);
    c.fill();
  }
  // Each spray grows from the bottom middle of its tile.
  function spray(tile) {
    const vine = tile>=8;
    const tips = [];
    for(let i=0;i<12;i++) {
      const a = (i%2 ? 1 : -1)*(.12+random()*.92);
      const x = 256+sin(a)*(110+random()*84);
      const y = 410-cos(a)*(172+random()*156);
      stem(256,502,x,y,3,"#65512e");
      tips.push([x,y]);
      for(let j=0;j<16;j++) {
        const t = .16+random()*.9;
        const u = 256+(x-256)*t, v = 502+(y-502)*t;
        const l = 28+random()*(tile===6?54:39);
        const shade = Math.min(5,Math.floor(random()*3+t*2.6));
        blade(u,v,a+(random()-.5)*3.3,l,l*(vine ? .72 : .51),greens[[0,4,1,5,2,3][shade]]);
      }
    }
    if(vine)for(const [x,y] of tips) {
      if(random()<.28)continue;
      for(let j=0;j<6;j++) {
        flower(x+random()*54-27,y+random()*54-27,10+random()*13,[pinks,reds,golds,pinks][tile-8]);
      }
    }
  }
  for(let tile=0;tile<16;tile++) {
    c.save();
    c.translate(tile%4*512,Math.floor(tile/4)*512);
    c.beginPath();
    c.rect(6,6,500,500);
    c.clip();
    if(tile===0 || tile===3 || tile===14) {
      blade(256,505,0,497,460,tile===3?"#b1362b":tile===14?"#c58938":"#477337",true);
    } else if(tile===1) {
      stem(256,508,256,7,9,"#a4a345");
      for(let i=0;i<65;i++)for(const d of [-1,1]) {
        const t = i/65;
        const w = (54+172*sin(PI*t)**.62)*(.87+random()*.17);
        const y = 474-417*t, h = (1-t)*92+29*random();
        c.beginPath();
        c.moveTo(256,y+9);
        c.quadraticCurveTo(256+d*w*.73,y-h,256+d*w,y-h-23);
        c.quadraticCurveTo(256+d*w*.62,y-h,256,y-5);
        c.fillStyle = pick(greens.slice(1));
        c.fill();
      }
    } else if(tile===2) {
      for(const d of [-1,1])for(let i=0;i<173;i++) {
        const t = i/173, y = 471-420*t;
        const w = 224*sin(PI*t)**.38*(random()<.05 ? .53 : .91+random()*.08);
        stem(256,y,256+d*w,y-56,4,pick(["#628429","#77932b","#759730","#83a93c"]));
      }
      stem(256,506,256,11,12,"#d7c65a");
    } else if(tile<=11)spray(tile);
    else if(tile===13)flower(250,254,199,pinks);
    else for(let j=0;j<84;j++) {
      const a = (random()-.5)*2;
      blade(256+(random()-.5)*107,504,a,100+random()*360*cos(a),13+random()*16,pick(greens));
    }
    c.restore();
  }
  const map = new T.CanvasTexture(canvas);
  map.colorSpace = T.SRGBColorSpace;
  map.anisotropy = 4;
  return map;
}

function orchardBark(T,random) {
  if(typeof document === "undefined")return null;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 512;
  const c = canvas.getContext("2d");
  c.fillStyle = "#72563e";
  c.fillRect(0,0,512,512);
  for(let i=0;i<9800;i++) {
    const x = random()*512, y = random()*560-24;
    const w = i<720 ? 3+random()*10 : .4+random()*1.7;
    const h = (w+2)*(random()*8+1);
    c.lineWidth = w;
    c.strokeStyle = random()<.57 ? "#1f17116a" : "#ebd3a854";
    c.beginPath();
    c.moveTo(x,y);
    c.bezierCurveTo(x-w,y+h*.32,x+w,y+h*.6,x+random()*w,y+h);
    c.stroke();
  }
  const map = new T.CanvasTexture(canvas);
  map.colorSpace = T.SRGBColorSpace;
  map.wrapS = map.wrapT = T.RepeatWrapping;
  return map;
}

globalThis.orchardGardens = function(T,kit,data,ground,free) {
  const group = new T.Group(), trunks = [];
  const {sin,cos,PI} = Math;
  let random = kit.random(7389);
  const turn = () => random()*2*PI;
  const between = (lo,hi) => lo+(hi-lo)*random();
  const color = (hex,t=1) => new T.Color(hex).multiplyScalar(t);
  const point = (p,a,r,h) => [p[0]+cos(a)*r,p[1]+h,p[2]+sin(a)*r];
  const root = (x,z) => [x,ground(x,z),z];
  const time = {value:0}, wind = {value:.016};
  const leaf = new T.MeshLambertMaterial({
    vertexColors:true, map:orchardLeaves(T,kit.random(4)), alphaTest:.36,
    side:T.DoubleSide, emissive:0x0d1406
  });
  const depth = new T.MeshDepthMaterial({
    depthPacking:T.RGBADepthPacking, map:leaf.map, alphaTest:leaf.alphaTest, side:T.DoubleSide
  });
  const bark = new T.MeshLambertMaterial({vertexColors:true, map:orchardBark(T,kit.random(98)),side:T.DoubleSide});
  const fruit = new T.MeshStandardMaterial({vertexColors:true, roughness:.42, side:T.DoubleSide});

  // Apply the same gusts to the visible canopy and its cast shadow.
  leaf.onBeforeCompile = depth.onBeforeCompile = shader => {
    shader.uniforms.seconds = time;
    shader.uniforms.sway = wind;
    shader.vertexShader = "uniform float seconds, sway; attribute float bend;\n"+shader.vertexShader.replace(
      "#include <begin_vertex>",`#include <begin_vertex>
      float gust = sin(seconds * 1.7 + position.x * .91 + position.z * .65);
      transformed.xz += vec2(gust, .54*sin(position.y * 1.8 + seconds * 2.4 + gust)) * sway * bend;`);
  };

  // Batch by neighbourhood, leaving three.js free to cull whole gardens.
  const cells = new Map();
  function batch(p,material) {
    const id = Math.floor(p[0]/52)+","+Math.floor(p[2]/52)+","+material.id;
    if(!cells.has(id))cells.set(id,{material,xyz:[],rgb:[],uv:[],bend:[],index:[]});
    return cells.get(id);
  }
  function vertex(b,p,c,u,v,flex=0) {
    b.xyz.push(...p);
    b.rgb.push(c.r,c.g,c.b);
    b.uv.push(u,v);
    if(b.material===leaf)b.bend.push(flex);
  }
  function quad(b,i,j) {
    b.index.push(i,i+1,j,j,i+1,j+1);
  }

  // Swept blade with a folded midrib on the broadest leaves.
  function frond(p,tile,angle,length,rise,arch,width,tint,steps=1,roll=0,flex=1) {
    const b = batch(p,leaf), fold = tile===1||tile===2;
    const columns = fold ? 3 : 2;
    const bend = sin(angle*37)*width*.12;
    for(let i=0;i<=steps;i++) {
      const t = i/steps;
      const mid = point(p,angle,t*length,t*rise+4*arch*t*(1-t));
      const twist = roll+.16*sin(angle+t*PI);
      for(let j=0;j<columns;j++) {
        const s = j/(columns-1);
        const side = (s-.5)*width;
        const pos = point(mid,angle+PI/2,side*cos(twist)+t*t*bend,
          side*sin(twist)-(fold?Math.abs(side)*.43*sin(PI*t):0));
        const k = b.xyz.length/3;
        const c = tile===0 ? tint.clone().multiplyScalar(.59+.53*t+.38*s) : tint;
        vertex(b,pos,c,(tile%4+.012+.976*s)/4,(3-Math.floor(tile/4)+.012+.976*t)/4,flex*t);
        if(i && j)quad(b,k-columns-1,k-1);
      }
    }
  }

  function wood(p,q,r,s,sides=6,tint=0xffffff) {
    const b = batch(p,bark), a = new T.Vector3(...p), v = new T.Vector3(...q).sub(a);
    const h = v.length();
    const rot = new T.Quaternion().setFromUnitVectors(new T.Vector3(0,1,0),v.normalize());
    const shade = color(tint);
    for(let i=0;i<=sides;i++) {
      const angle = 2*PI*i/sides;
      const dir = new T.Vector3(cos(angle),0,sin(angle)).applyQuaternion(rot);
      const k = b.xyz.length/3;
      vertex(b,dir.clone().multiplyScalar(r).add(a).toArray(),shade,i/sides,0);
      vertex(b,dir.multiplyScalar(s).add(a).addScaledVector(v,h).toArray(),shade,i/sides,h*1.1);
      if(i)quad(b,k-2,k);
    }
  }

  // Share each ring through the crooks so the bark stays continuous.
  function limb(nodes,radii) {
    const b = batch(nodes[0],bark);
    const curve = new T.CatmullRomCurve3(nodes.map(p=>new T.Vector3(...p)));
    const steps = (nodes.length-1)*8;
    const {normals,binormals} = curve.computeFrenetFrames(steps,false);
    for(let i=0;i<=steps;i++) {
      const p = curve.getPointAt(i/steps);
      const k = Math.min(radii.length-2,Math.floor(i/8));
      const r = T.MathUtils.lerp(radii[k],radii[k+1],i/8-k);
      for(let j=0;j<=18;j++) {
        const theta = PI*j/9;
        const d = r*(1+.045*cos(7*theta+i*.15)+.04*sin(5*theta-i*.23));
        const v = p.clone().addScaledVector(normals[i],d*cos(theta)).addScaledVector(binormals[i],d*sin(theta));
        const n = b.xyz.length/3;
        vertex(b,v.toArray(),color(0xc8c3c0,.87+.14*sin(theta*7)),j/18,i/steps*curve.getLength()*.72);
        if(i && j)quad(b,n-20,n-1);
      }
    }
  }

  function mango(p,size,drop,reach=0) {
    const b = batch(p,fruit), a = turn(), h = size*1.36;
    const top = point(p,a,.016,-(drop ?? between(.11,.29)));
    top[2]+=reach;
    wood(p,top,.005,.003,4);
    for(let i=0;i<=18;i++) {
      const t = i/18, r = size*sin(PI*t)*(.9+.13*cos(t*PI));
      const centre = point(top,a,size*t*t*.39,-h*(1-cos(PI*t)));
      for(let j=0;j<=24;j++) {
        const angle = j*PI/12, k = b.xyz.length/3;
        const sun = sin(angle-.54)*sin(PI*t);
        const blush = T.MathUtils.clamp(1.63-t*2.7+.26*sun+.1*cos(a),0,1);
        const c = color(0x77932f).lerp(color(0xffc64a),sin(PI*t)**3*.82)
          .lerp(color(0xe53625),blush).multiplyScalar(.88+.56*sun+.28*sin(PI*t));
        const gloss = Math.max(0,cos(angle-2.53)*sin(PI*t-.15))**36;
        c.lerp(color(0xfff0ac),gloss*.43);
        vertex(b,point(centre,angle,r,0),c,0,0);
        if(i && j)quad(b,k-26,k-1);
      }
    }
  }

  function whorl(p,r,withFruit) {
    for(let i=0;i<12;i++) {
      const a = i*2.4+p[0]+sin(p[2]*8+i), drop = random();
      const l = r*between(.7,1.2);
      frond(p,0,a,l*(1-drop*.57),-l*drop,l*(.14+.09*cos(i)),l*between(.24,.41),
        color(i%4?0xf0ffdb:0xffe684,between(.63,1.72)),5,between(-1.06,1.06),.67);
    }
    if(withFruit)mango(p,between(.075,.105));
  }

  function hero() {
    const p = root(-448.4,-168.72);
    trunks.push({x:p[0],z:p[2],radius:.38});
    const shoulder = point(p,.98,.46,2.52);
    const knee = point(p,1.3,.09,.43);
    const fork = point(shoulder,.89,1.6,.56);
    const arm = point(fork,.68,1.41,.43);
    const tip = point(arm,1.06,1.56,.18);
    limb([point(p,0,0,-.12),knee,shoulder,fork,arm,tip],[.39,.27,.219,.16,.12,.044]);
    for(const [i,base] of [shoulder,fork,arm,tip].entries()) {
      for(let j=0;j<5;j++) {
        const a = j*2.4+i;
        const joint = point(base,a,between(.42,.88),between(.19,1.04));
        wood(base,joint,.098-i*.016,.035,8);
        for(let k=0;k<6;k++) {
          const end = point(joint,a+k*2.4,between(.32,.85),between(-.25,.62));
          wood(joint,end,.034,.009,5);
          whorl(end,between(.39,.66),random()<.137);
        }
      }
    }
    for(const [joint,dx,dy,dz,drop] of [[fork,.92,-.22,.55,.13],[arm,.28,-.35,.49,.32],[tip,.7,-.37,-.27,.12]]) {
      const end = [joint[0]+dx,joint[1]+dy,joint[2]+dz];
      wood(joint,end,.043,.012);
      whorl(end,.51,false);
      mango(end,between(.076,.097),drop);
      if(joint===arm)mango(end,.069,.17,-.135);
    }
    // The lower bough stays below the roofline as it reaches for the lane.
    const elbow = [-446.32,p[1]+2.72,-167.47];
    const split = [-445.66,p[1]+2.96,-166.47];
    const wrist = [-444.92,p[1]+3.18,-165.83];
    limb([shoulder,elbow,split,wrist,tip],[.178,.135,.107,.068,.036]);
    for(const start of [elbow,split,wrist])for(let i=0;i<6;i++) {
      const twig = point(start,i*2.4,between(.28,.65),between(.08,.38));
      wood(start,twig,.031,.009,5);
      whorl(twig,between(.38,.57),false);
    }
  }

  function shrub(p,h,tile,stems=5) {
    for(let i=0;i<stems;i++) {
      const a = i*2.4+p[0], k = h*between(.53,.87);
      const end = point(p,a,h*between(.07,.34),k);
      wood(point(p,0,0,-.105),end,.023,.012,4);
      for(let j=0;j<7;j++) {
        const l = h*between(.27,.54);
        const t = tile && j<3 ? tile : 7;
        frond(j<5?end:point(p,a,.1,k*.39),t,j*2.4+a,l*.74,l*between(-.27,.91),
          .075,l*1.16,color(0xffffff,between(.74,1.31)),2,between(-.84,.84),.61);
      }
    }
  }

  function palm(p,h,close,banana=false,mature=false) {
    const lean = between(.036,.16)*h, a = turn(), r = banana ? .094 : .155;
    const steps = banana?3:close?13:5;
    let last = point(p,0,0,-.12);
    for(let i=1;i<=steps;i++) {
      const t = i/steps;
      const end = point(p,a,lean*t*(2-t),h*t);
      const radius = r*(1.17-.33*t);
      wood(last,end,i===1?r*1.72:radius*1.13,radius,close?8:5,
        banana ? 0xb5f480 : i%2 ? 0xffefda : 0xe9e9cd);
      last = end;
    }
    const n = banana?12:close?19:14, l = banana?between(1.48,2.38):between(2.62,3.8);
    for(let i=0;i<n;i++) {
      const age = i/n;
      const radius = l*(.23+.72*sin(.09+age*2.48)), angle = a+i*2.4+random()*.29;
      const rise = l*(.89-age*1.57), arch = l*(.08+age*.25);
      frond(last,banana?2:1,angle,radius,rise,arch,
        l*(banana ? .31 : .44),color(age>.9?0xe8c489:0xffffff,between(.81,1.47)),
        close?8:4,between(-.49,.49),2.6);
      if(mature)for(let k=1;k<24;k++) {
        const t = k/24, mid = point(last,angle,radius*t,rise*t+4*arch*t*(1-t));
        const w = l*between(.18,.28)*sin(PI*t)**.54;
        for(const d of [-1,1]) {
          frond(mid,0,angle+d*1.19,w,-w*between(.58,1.14),.08,.14,
            color(age>.84?0xe3aa54:0xffffff,between(.92,1.74)),2,d*.3,1.8);
        }
      }
    }
    trunks.push({x:p[0],z:p[2],radius:r*1.65});
  }

  function tree(p,h,close) {
    const phase = turn(), r = h*.034;
    const fork = point(p,phase,.28,h*between(.34,.45));
    wood(point(p,0,0,-.13),fork,r,r*.75,close?9:6);
    trunks.push({x:p[0],z:p[2],radius:r});
    const n = close ? 10 : 7;
    const tone = color(random()<.44 ? 0xc3e7d5 : 0xfff6bf,between(.81,1.42));
    for(let i=0;i<n;i++) {
      const a = phase+i*2.4, t = i/n;
      const tip = point(fork,a,h*(.05+t*.32),h*(between(.41,.6)-t*.31));
      const joint = point(fork,a+.35,h*t*.17,(tip[1]-fork[1])*.34);
      wood(fork,joint,r*.54,r*.32,5);
      wood(joint,tip,r*.34,.028,5);
      for(let j=0;j<(close?16:9);j++) {
        const scale = h*between(.16,.29);
        const tilt = between(-.85,1.12);
        frond(tip,4+Math.floor(random()*3),j*2.4+a,scale*cos(tilt),scale*sin(tilt),.08,
          scale*1.36,tone.clone().multiplyScalar(1+tilt*.3),close?2:1,between(-1.2,1.2),1.6);
      }
    }
  }

  // At number 4, thread the woody vine between the eave and the bicycle.
  hero();
  const bed = new T.Group();
  const soil = ground(-447.59,-168.78);
  kit.box(bed,0x964f32,-447.59,soil+.214,-168.78,1.52,.26,.61);
  kit.box(bed,0xc37850,-447.59,soil+.342,-168.78,1.58,.073,.67);
  kit.box(bed,0x422e22,-447.59,soil+.381,-168.78,1.43,.018,.54);
  group.add(...kit.finish(bed).children);
  trunks.push({x:-447.88,z:-168.78,radius:.4},{x:-447.24,z:-168.78,radius:.4});
  for(let i=0;i<4;i++) {
    shrub(root(-448.07+i*.35,-168.78-i*.046),between(1.7,2.34),8,8);
  }
  for(let j=0;j<14;j++) {
    const base = root(-447.65,-168.91);
    const tip = point(base,between(.09,.86),between(.48,1.29),between(1.08,2.76));
    const fork = point(base,.64,.41,tip[1]-base[1]-.12);
    wood(base,fork,.021,.012,5);
    wood(fork,tip,.013,.008,4);
    for(let i=0;i<7;i++) {
      const p = fork.map((v,k)=>T.MathUtils.lerp(v,tip[k],i/6));
      frond(p,7,i*2.4,.21,.21,.04,.32,color(0xffffff),2,.46);
      for(let k=0;k<4;k++) {
        const bud = point(p,turn(),random()*.14,between(.04,.16));
        wood(p,bud,.003,.0015,3);
        frond(bud,13,turn(),.067,between(.06,.12),.014,.125,color(0xffffff,1.7),2,between(-.54,.48),.43);
      }
    }
  }
  shrub(root(-436.18,-169.47),2.29,9);
  shrub(root(-435.18,-169.86),2.09,10);
  // Opposite the porch, keep the service gate and terrace open.
  for(let i=0;i<9;i++) {
    shrub(root(-459.64+.88*i,-158.38),between(1.25,2.6),[0,10,9][i%3]);
  }
  palm(root(-455.4,-156.4),9.2,true);
  palm(root(-435.35,-174.92),8.56,true,false,true);
  for(let i=0;i<5;i++) {
    const p = root(-441.45+i*.5,-158.55);
    shrub(p,between(1.46,2.27),i%2?10:0);
    const top = point(p,0,0,between(1.91,2.26));
    wood(point(p,0,0,-.105),top,.033,.014);
    for(let j=0;j<17;j++) {
      frond(top,3,j*2.4,.51*j/17,.76-.064*j,.128,.145,
        color(0xffffff,between(.72,1.38)),4,random()*.65);
    }
  }
  for(let i=0;i<85;i++) {
    const x = between(-448.8,-444), z = between(-167.95,-166.75);
    const p = point(root(x,z),0,0,.123);
    frond(p,i%4?13:14,turn(),between(.045,.11),0,0,.053,color(0xffffff),1,0,0);
  }

  // Solid bands of planting frame the lower floors. Keep the sky between
  // the taller palm crowns and leave a gap for the turning footpath.
  for(const [x,z,h] of [[-438.15,-157,7.88],[-430,-171.3,6.42],[-413.2,-159.9,5.64]]) {
    if(free(x,z,.34))tree(root(x,z),h,true);
  }
  for(const [x,z,h] of [[-415,-175,12.12],[-412.9,-173.3,10.43],[-416.2,-170.95,8.52],
    [-431,-155,9.26],[-434.74,-156.49,4.32],[-417,-164,3.75],[-410.8,-162,4.08]]) {
    if(free(x,z,.36))palm(root(x,z),h,true,h<5,h>=5);
  }
  for(const [x,z,count] of [[-417.6,-173,21],[-414.5,-170,14],[-431.4,-173,6],[-436.3,-158.3,10]]) {
    for(let i=0;i<count;i++) {
      const u = x+random()*1.8, v = z+i*.83;
      if(free(u,v,.56))shrub(root(u,v),between(1.32,2.92),[0,10,9,0,8][i%5],7);
    }
  }

  // Detail follows the bend of Market Street and both walking lanes.
  const path = explorerPath([[-449,-164],[-424.03,-159.05],[-425.54,-136.38],
    [-488.87,-126.1],[-473.97,-187.36]]);
  const distance = (x,z) => path.nearest(x,z).distance;
  const nearHouse = (x,z) => x>-461 && x< -434 && z> -177 && z< -153;
  // Give each plot its own seed. Moving a wall should only affect its garden.
  const sites = kit.random(910);
  for(let x=-559;x< -346;x+=7)for(let z=-259;z< -56;z+=7) {
    random = kit.random(Math.floor(sites()*4294967296));
    const u = x+random()*5, v = z+random()*5;
    const d = distance(u,v);
    if(nearHouse(u,v) || !free(u,v,1.25) || random()<(d<20 ? .21 : .44))continue;
    const p = root(u,v), kind = random();
    if(kind<.28)palm(p,between(6.7,12.4),d<22);
    else if(kind<.42)palm(p,between(1.9,3.5),d<22,true);
    else tree(p,between(5.2,9.3),d<22);
  }

  for(const road of data.roads) {
    if(!road.points.some(([x,z])=>distance(x,z)<25))continue;
    random = kit.random(Math.floor(sites()*4294967296));
    const along = explorerPath(road.points);
    for(const side of [-1,1])for(let s=random()*3;s<along.length;s+=between(1.1,2.6)) {
      const at = along.at(s), offset = side*(road.width/2+between(1.5,4.35));
      const x = at.x+cos(at.yaw)*offset, z = at.z+sin(at.yaw)*offset;
      if(distance(x,z)>22 || nearHouse(x,z) || !free(x,z,.58))continue;
      shrub(root(x,z),between(.88,2.54),random()<.45 ? 8+Math.floor(random()*3) : 0,3);
      for(let i=0;i<6;i++) {
        const p = point(root(x,z),turn(),random()*.44,-.086);
        const l = between(.28,.65);
        frond(p,12,turn(),.2,l,0,l*1.2,color(0xffffff),1,.1,.46);
      }
    }
  }

  // A low flowering border outside the long veranda at number six. Keep
  // the diagonal approach to the corner entrance open on both sides.
  random = kit.random(61548);
  for(let i=0;i<18;i++) {
    const x=-471.97+.79*i, z=-185.48-.047*i+between(-.18,.15);
    if(free(x,z,.44))shrub(root(x,z),between(1.23,1.71),[8,0,9,0,0,10][i%6],9);
  }
  for(const [x,z,h] of [[-469.02,-183.83,6.53],[-464.19,-182.42,3.8],[-476.57,-190.51,3.94]]) {
    if(free(x,z,.4))palm(root(x,z),h,true,h<4,h>=4);
  }
  for(let i=0;i<7;i++) {
    const x=-475.4+.081*i, z=-189.38-.89*i;
    if(free(x,z,.42))shrub(root(x,z),between(1.15,2.1),i%2?8:0,7);
  }

  for(const b of cells.values()) {
    const g = new T.BufferGeometry();
    g.setAttribute("position",new T.Float32BufferAttribute(b.xyz,3));
    g.setAttribute("color",new T.Float32BufferAttribute(b.rgb,3));
    g.setAttribute("uv",new T.Float32BufferAttribute(b.uv,2));
    if(b.bend.length)g.setAttribute("bend",new T.Float32BufferAttribute(b.bend,1));
    g.setIndex(b.index);
    g.computeVertexNormals();
    const m = kit.mesh(group,b.material,g);
    if(b.material===leaf)m.customDepthMaterial = depth;
  }
  return {group,trunks,update(seconds,rain) {
    time.value = seconds;
    wind.value = rain ? .048 : .016;
  }};
};
