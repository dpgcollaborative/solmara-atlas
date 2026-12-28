// Mid-distance buildings share a handful of meshes across the whole town.
// The local reference lot has 10 × 12 m walls. Its main doors face +Z.
globalThis.MarindiBlocks = function(kit, buildings) {
  const town = new THREE.Group();
  town.name = "Marindi streets";
  if (!buildings.length) return town;
  const sides=[-1,1], cream="#ffedc8", glass="#273e46", teal="#215955";
  const plane=new THREE.PlaneGeometry();
  function panel(group,color,x,y,z,w,h) {
    const m=kit.mesh(group,color,plane,x,y,z);
    m.scale.set(w,h,1);
    return m;
  }
  function shell(group) {
    return kit.finish(group).children.find(item=>item.isMesh).geometry;
  }

  // Grey vertex colours multiply the per-lot roof tint. Narrow bands and
  // raised hip caps keep the same tile rhythm as the shop roofs in the square.
  function hip(vent) {
    const group=new THREE.Group(), ridge=vent ? 2.4 : 1.52;
    const corner=(s,t,u)=>[5.4*s*(1-u),2.25*u,t*(6.49*(1-u)+ridge*u)];
    for (let i=0; i<8; i++) {
      const strip=[], lo=i/8, hi=(i+1)/8;
      for (const s of sides) {
        const a=corner(s,s,lo), b=corner(s,-s,lo), c=corner(s,-s,hi), d=corner(s,s,hi);
        strip.push(a,b,c, a,c,d, a,d,corner(-s,s,lo));
        if (hi<1) strip.push(corner(-s,s,lo),d,corner(-s,s,hi));
      }
      const g=new THREE.BufferGeometry();
      g.setAttribute("position",new THREE.Float32BufferAttribute(strip.flat(),3));
      kit.mesh(group,i%2 ? "#ededed" : "#ffffff",g);
    }
    for (const s of sides) for (const t of sides) {
      kit.beam(group,"#c9c1bc",corner(s,t,0),corner(s,t,1),.167);
    }
    if (vent) {
      kit.box(group,"#806f62",0,2.25,0,1.42,.59,2*ridge);
      for (const s of sides) {
        kit.box(group,"#ffffff",s*.54,2.74,0,1.19,.13,2*ridge+.56).rotation.z=-s*.32;
      }
    }
    kit.box(group,"#bcaea8",0,vent?2.91:2.25,0,.24,.21,2*ridge+(vent?.62:.17));
    return shell(group);
  }

  function facade(floors,shop) {
    const group=new THREE.Group(), eaves=3.6+3.1*(floors-1);
    const paint=shop ? "#327584" : "#307363";
    kit.box(group,cream,0,eaves-.117,0,10.81,.247,12.99);
    kit.box(group,"#ceab82",0,.17,0,10.2,.34,12.2);
    for (let side=0; side<4; side++) {
      const face=new THREE.Group(), across=side%2===0;
      const front=side===0, width=across ? 10 : 12;
      face.rotation.y=side*Math.PI/2;
      face.position.set(0,0,across ? 6 : 5).applyQuaternion(face.quaternion);
      group.add(face);
      const rect=(...args)=>panel(face,...args);
      for (const s of sides) rect(cream,s*(width/2-.15),eaves/2,.055,.31,eaves);
      for (let i=0; i<floors; i++) {
        const base=i ? .5+i*3.1 : 0;
        if (i) rect(cream,0,base,.071,width,.195);
        for (const bay of [-1,0,1]) {
          const x=bay*width*.305, door=!i && across && bay===0;
          const windowWidth=front && shop && !i ? 2.15 : 1.42;
          const h=door ? 2.48 : 1.68, y=base+2.55-h/2;
          rect(cream,x,y,.048,windowWidth+.24,h+.224);
          rect(door?teal:glass,x,y,.092,windowWidth,h);
          if (across) {
            for (const s of sides) rect(paint,x+s*(windowWidth/2+.319),y,.085,.418,h+.035);
            rect(cream,x,y,.137,.076,h);
            rect(cream,x,base+2.09,.135,windowWidth,.077);
          } else {
            rect(teal,x,y-h/2-.13,.084,windowWidth+.51,.135);
          }
        }
      }
      if (!front) continue;
      // The deep balcony casts a visible edge even when window bars are subpixel.
      const level=floors===1 ? eaves-.22 : 3.55;
      kit.box(face,cream,0,level, .64,9.78,.23,1.36);
      for (const x of [-4.56,-1.52,1.52,4.56]) {
        kit.box(face,paint,x,level/2,1.12,.185,level,.185);
      }
      if (floors>1) {
        for (let i=-9; i<=9; i++) rect(paint,i*.5,level+.58,1.23,.109,.98);
        for (const h of [.22,1.08]) rect(teal,0,level+h,1.23,9.24,.14);
        for (const s of sides) {
          rect("#af593e",s*3.1,level+.83,1.27,1.71,.31);
          rect("#588540",s*3.1,level+1.12,1.28,1.86,.31);
        }
      }
      if (shop) {
        for (let i=-7; i<=7; i++) {
          const stripe=i%2 ? "#cf5036" : cream;
          rect(stripe,i*.625,2.91,.73,.625,1.43).rotation.x=-1.195;
          rect(stripe,i*.625,2.53,1.397,.625,.245);
        }
      }
    }
    return shell(group);
  }

  // Split walls and roofs from the details so each lot keeps its map colours.
  const fronts = Array.from({length:6},()=>[]), roofs = [[],[]];
  for (const b of buildings) {
    const random=kit.random(Math.imul(Math.round(b.x*10),73856093)^Math.imul(Math.round(b.z*10),19349663));
    const storeys=Math.round((b.h-.5)/3.1);
    fronts[2*(storeys-1)+Number(random()<.46)].push(b);
    roofs[Number(random()<.27)].push(b);
  }
  const dummy=new THREE.Object3D(), tint=new THREE.Color();
  function batch(lots,geometry,transform) {
    const material=new THREE.MeshLambertMaterial({
      vertexColors:!!geometry.attributes.color, side:THREE.DoubleSide
    });
    const m=new THREE.InstancedMesh(geometry,material,lots.length);
    lots.forEach((b,i)=>{
      dummy.position.set(b.x,b.y,b.z);
      dummy.rotation.y=b.yaw;
      dummy.scale.set(b.w/10,1,b.d/12);
      const color=transform(b);
      dummy.updateMatrix();
      m.setMatrixAt(i,dummy.matrix);
      if (color) m.setColorAt(i,tint.set(color));
    });
    town.add(m);
  }
  batch(buildings,new THREE.BoxGeometry(),b=>{
    // Continue the foundations into the hillside as the distant buildings do.
    dummy.position.y+=(b.h-3.2)/2;
    dummy.scale.set(b.w,b.h+3.2,b.d);
    return b.wall;
  });
  roofs.forEach((lots,vent)=>{
    if (lots.length) batch(lots,hip(vent),b=>{
      dummy.position.y+=b.h;
      dummy.scale.y=Math.min(1.23,b.w/9,b.d/10);
      return b.roof;
    });
  });
  fronts.forEach((lots,index)=>{
    if (lots.length) batch(lots,facade(1+Math.floor(index/2),index%2),()=>null);
  });
  return town;
};
