// The east gable overlooks the registered pedestrian approach to Hospital Road.
// The building, doorway and gate come from the register. Fixtures are illustrative.
globalThis.worldHospital=function(T,kit,plan,surface){
  const b=plan.data.buildings.find(o=>o.structureId==="B-0516-11455");
  if(b?.siteId!=="HF-002" || b.doorId!=="D-0516-11455" || b.ring.length!==4 ||
    b.form!=="gable" || b.floors!==1 || b.wall!=="masonry" || b.roof!=="metal")
    throw Error("Review the hospital entrance and roof against the current register");
  const {ground}=surface, {box,beam,mesh}=kit;
  const group=new T.Group(),shell=new T.Group(),joinery=new T.Group(),visitors=new T.Group();
  group.name=b.name;
  group.add(shell,joinery,visitors);
  const cream="#f9edcf",teal="#126468",pine="#134747",trim="#429089",ochre="#e5a749",
    timber="#a26437",iron="#425453",glass="#264749",white="#fdf9e7";
  const obstacles=[],random=kit.random(11455),sides=[-1,1];
  const base=ground(...b.entrance),ridge=base+b.height_m,eave=ridge-1.43;
  const ring=b.ring,foot=Math.min(...ring.map(p=>ground(...p)))-.35;
  const mid=(p,q)=>p.map((x,i)=>(x+q[i])/2);
  const xyz=([x,z],y)=>[x,y,z];
  const west=mid(ring[3],ring[0]),east=mid(ring[1],ring[2]);
  const reserve=(x,z,radius)=>obstacles.push({x,z,radius});

  function facade(i){
    const [x,z]=ring[i],[u,v]=ring[(i+1)%4],length=Math.hypot(u-x,v-z);
    const dx=(u-x)/length,dz=(v-z)/length;
    const point=(s,d=0)=>[x+dx*s-dz*d,z+dz*s+dx*d];
    const along=([a,c])=>(a-x)*dx+(c-z)*dz;
    const yaw=Math.atan2(-dz,dx);
    function frame(parent){
      const o=new T.Group();
      o.position.set(x,base,z);
      o.rotation.y=yaw;
      parent.add(o);
      return o;
    }
    return {length,point,along,frame,yaw,level:(s,d)=>ground(...point(s,d))-base};
  }
  const front=facade(1),door=front.along(b.entrance);

  // Seam shadows repeat at sheet pitch. The second texture is porous plaster
  // with fine aggregate and vertical rain trails under the capping.
  function skin(color,metal,paving=false){
    const n=256,bytes=new Uint8ClampedArray(n*n*4);
    for(let i=0;i<n;i++)for(let j=0;j<n;j++){
      const a=i*Math.PI/128,c=j*Math.PI/128;
      const fleck=(random()-.5)*38+6*Math.cos(4*a+5*c)+4*Math.cos(15*a-9*c);
      const rib=25*Math.sin(a*16)+11*Math.cos(a*32)-(i<3||j<3?38:0);
      const stain=12*Math.sin(a*3+Math.sin(c))+8*Math.cos(a*14+Math.cos(2*c));
      const joint=paving&&(i%64<2||j%64<2);
      const tile=paving?Math.sin(7*Math.floor(i/64)+3*Math.floor(j/64))*12:0;
      const v=222+fleck+(metal?rib:paving?tile-(joint?67:0):stain);
      bytes.set([v,v,v,255],4*(j*n+i));
    }
    const map=new T.DataTexture(new Uint8Array(bytes.buffer),n,n);
    map.wrapS=map.wrapT=T.RepeatWrapping;
    map.generateMipmaps=map.needsUpdate=true;
    map.magFilter=T.LinearFilter;
    map.minFilter=T.LinearMipmapLinearFilter;
    map.anisotropy=4;
    return new T.MeshStandardMaterial({color,map,roughness:metal?.56:.92,side:T.DoubleSide});
  }
  function sheets(name,material){
    const positions=[],indices=[],uv=[];
    function face(points,coords){
      const start=positions.length/3;
      for(let i=0;i<points.length;i++){
        positions.push(...points[i]);
        uv.push(coords[i][0]/2.56,coords[i][1]/2.56);
        if(i>1)indices.push(start,start+i-1,start+i);
      }
    }
    function finish(){
      const g=new T.BufferGeometry();
      g.setAttribute("position",new T.Float32BufferAttribute(positions,3));
      g.setAttribute("uv",new T.Float32BufferAttribute(uv,2));
      g.setIndex(indices);
      g.computeVertexNormals();
      mesh(group,material,g).name=name;
    }
    return {face,finish};
  }
  const roof=sheets("Hospital roof",skin(b.finish,true));
  const wall=sheets("Limewashed masonry",skin("#eed9b4",false));
  for(const [a,c] of [[ring[0],ring[1]],[ring[3],ring[2]]]){
    roof.face([xyz(a,eave),xyz(c,eave),xyz(east,ridge),xyz(west,ridge)],
      [[0,0],[38.1,0],[38.1,7.8],[0,7.8]]);
    beam(shell,pine,xyz(a,eave-.07),xyz(c,eave-.07),.19,.17);
    beam(shell,cream,xyz(a,eave-.177),xyz(c,eave-.177),.083,.22);
  }
  beam(shell,trim,xyz(west,ridge),xyz(east,ridge),.13,.185);
  for(const [a,c,m] of [[ring[1],ring[2],east],[ring[3],ring[0],west]]){
    wall.face([xyz(a,eave),xyz(c,eave),xyz(m,ridge)],[[0,0],[15.4,0],[7.7,1.43]]);
    for(const p of [a,c])beam(shell,cream,xyz(p,eave),xyz(m,ridge),.17,.145);
  }
  roof.finish();

  // Every bay has a projecting sill and dark frame. Near the pavement,
  // patterned grilles shade the glazing and louvres ventilate the high lights.
  function windowBay(building,near,x,w,y){
    box(building,cream,x,y,.048,w+.28,1.67,.124);
    box(building,teal,x,y,.123,w+.13,1.53,.095);
    box(building,glass,x,y,.179,w,1.4,.046);
    box(building,cream,x,y-.821,.156,w+.41,.105,.36);
    box(building,cream,x,y+.857,.235,w+.47,.096,.52);
    for(let j=0;j<3;j++){
      const u=x+w*(j-1)/3;
      box(near,j===1?"#507171":"#36565b",u,y+.223,.207,w/3-.055,.31,.017);
      for(let k=0;k<4;k++){
        box(near,trim,u,y+.451+.069*k,.228,w/3-.04,.035,.075).rotation.x=.29;
      }
    }
    for(const side of sides)box(near,cream,x+side*w/6,y,.227,.054,1.42,.054);
    box(near,white,x,y+.398,.226,w,.051,.056);
    box(near,trim,x,y-.192,.22,w,.031,.042);
  }

  for(let i=0;i<4;i++){
    const edge=facade(i),w=edge.length,building=edge.frame(shell),near=edge.frame(joinery);
    const ranges=i===1?[[0,door-1.18],[door+1.18,w]]:[[0,w]];
    for(const [a,c] of ranges){
      wall.face([xyz(edge.point(a),base-.04),xyz(edge.point(c),base-.04),
        xyz(edge.point(c),eave),xyz(edge.point(a),eave)],[[a,0],[c,0],[c,3.41],[a,3.41]]);
      box(building,teal,(a+c)/2,.29,.024,c-a,.645,.064);
      box(building,trim,(a+c)/2,.664,.043,c-a,.067,.088);
    }
    // The west end is downhill. A continuous level plinth supports the ward.
    const bottom=foot-base;
    box(building,"#8a806c",w/2,bottom/2,-.083,w,-bottom,.16);
    box(building,cream,w/2,-.042,.038,w,.087,.134);
    const count=i%2?4:10;
    for(let j=0;j<count;j++){
      const x=w*(j+.5)/count;
      if(i===1&&j===0)continue;
      windowBay(building,near,x,i===1?2.16:2.47,i===1?1.83:1.75);
      if(edge.level(x,0)<-1.05){
        box(building,iron,x,-.612,.011,1.37,.41,.035);
        for(let l=0;l<4;l++)box(near,"#b5a68e",x,-.76+l*.1,.066,1.44,.037,.13);
      }
    }
    for(let j=0;j<=count;j++){
      const x=.119+(w-.238)*j/count;
      box(building,cream,x,1.61,.043,.19,3.22,.13);
      box(near,teal,x,.363,.095,.24,.726,.14);
    }
    if(i===1)continue;
    for(const x of [.32,w-.32]){
      const y=edge.level(x,.18);
      kit.cylinder(near,"#758781",x,(y+3.16)/2,.185,.049,.049,3.25-y,9);
      for(const h of [.48,2.52])kit.cylinder(near,pine,x,h,.185,.066,.066,.071,9);
      kit.cylinder(near,iron,x,3.15,.185,.118,.049,.145,10);
    }
    if(i%2===0)for(let j=0;j<5;j++){
      const x=w*(j+.5)/5;
      box(near,pine,x,2.845,.035,1.12,.286,.043);
      for(let k=0;k<8;k++)box(near,cream,x-.49+.14*k,2.845,.071,.061,.302,.058).rotation.z=.34;
    }
  }
  wall.finish();

  const f=front.frame(shell),detail=front.frame(joinery);
  // Recessed lobby and paired sliding doors. No riser across the opening.
  box(f,"#967d57",door,-.061,-1.69,2.7,.1,3.38);
  box(f,"#8f876e",door,1.58,-3.38,2.67,3.19,.12);
  box(f,cream,door,2.94,0,2.4,.88,.18);
  for(const side of sides){
    box(f,"#c0aa8d",door+side*1.234,1.29,-1.73,.14,2.64,3.46);
    box(f,pine,door+side*1.153,1.25,0,.108,2.5,.2);
    const u=door+side*.977;
    box(detail,"#376261",u,1.16,-.075,.36,2.31,.04);
    box(detail,ochre,u,1.13,-.018,.38,.068,.04);
    box(detail,iron,door+side*.77,1.22,-.056,.058,2.44,.13);
    box(detail,white,door+side*.814,1.06,.062,.032,.47,.033);
  }
  box(detail,"#623f2c",door,.487,-2.698,2.35,.97,.45);
  for(let i=-13;i<=13;i++)box(detail,i%3?timber:"#ad7145",door+i*.086,.506,-2.46,.079,.864,.038);
  box(detail,cream,door,.99,-2.62,2.35,.085,.65);
  box(detail,pine,door,.934,-2.425,2.34,.039,.096);
  box(detail,cream,door,2.438,-1.4,.75,.083,.32);
  box(detail,new T.MeshBasicMaterial({color:"#fff4d6"}),door,2.406,-1.4,.706,.053,.294);
  kit.sign(detail,"Reception",door,1.931,-3.268,1.89,.412,{bg:pine,ink:white,font:"bold 80px sans-serif"});

  // Keep the task light local to the desk, without adding a light to every
  // material in the district when the hospital comes into range.
  function underLamp(part){
    kit.finish(part);
    const batch=part.children.find(o=>o.isMesh&&o.material.vertexColors);
    batch.material=batch.material.clone();
    batch.material.color.setRGB(2.04,1.92,1.74);
  }
  const desk=front.frame(visitors);
  const {sphere,cylinder}=kit;
  const monitor=door+.43;
  box(desk,iron,monitor,1.046,-2.675,.236,.026,.172);
  box(desk,iron,monitor,1.13,-2.675,.06,.17,.05);
  box(desk,"#273c42",monitor,1.282,-2.675,.49,.307,.045);
  box(desk,iron,monitor,1.278,-2.643,.302,.138,.027);
  for(let i=-6;i<=6;i++)box(desk,glass,monitor+i*.018,1.302,-2.627,.008,.05,.006);
  // Blank paper, a folded cover and pencils. No patient information.
  box(desk,trim,door-.22,1.041,-2.62,.31,.016,.401).rotation.y=-.12;
  box(desk,white,door-.223,1.058,-2.616,.281,.02,.36).rotation.y=-.12;
  cylinder(desk,ochre,door-.538,1.091,-2.53,.057,.048,.117,16);
  cylinder(desk,timber,door-.538,1.151,-2.53,.048,.048,.004,16);
  for(let i=-1;i<=1;i++)cylinder(desk,[teal,"#c45235",pine][i+1],
    door-.538+i*.025,1.157,-2.53,.007,.007,.169+.018*i,8).rotation.z=-i*.23;
  // A small framed block print on the side wall.
  box(desk,timber,door+1.141,1.68,-2.238,.046,.83,.62);
  box(desk,white,door+1.113,1.68,-2.238,.016,.777,.569);
  box(desk,"#aed5c9",door+1.102,1.68,-2.238,.009,.646,.46);
  cylinder(desk,ochre,door+1.093,1.82,-2.18,.088,.088,.015,24).rotation.z=Math.PI/2;
  for(const s of sides)sphere(desk,s>0?teal:trim,door+1.087-s*.006,1.536,-2.238+s*.052,.007,.148,.176,16);
  box(desk,pine,door+1.07,1.431,-2.238,.01,.15,.46);
  underLamp(desk);

  const clerk=front.frame(visitors),seat=door-.125;
  const skinTone="#ad6040",uniform="#258986",hair="#321e23",ink="#29191e";
  sphere(clerk,uniform,seat,1.133,-3.124,.197,.235,.127,20);
  sphere(clerk,uniform,seat,1.278,-3.124,.215,.084,.104,18);
  cylinder(clerk,skinTone,seat,1.369,-3.105,.056,.069,.17,16);
  for(const s of sides){
    sphere(clerk,uniform,seat+s*.182,1.223,-3.096,.074,.135,.086,14).rotation.z=s*.235;
    sphere(clerk,skinTone,seat+s*.215,1.132,-3.048,.052,.109,.058,12).rotation.x=-.48;
    sphere(clerk,skinTone,seat+s*.181,1.088,-2.916,.048,.045,.147,14).rotation.y=-s*.328;
    sphere(clerk,skinTone,seat+s*.119,1.092,-2.754,.043,.028,.077,12).rotation.y=-s*.47;
    beam(clerk,white,[seat+s*.072,1.349,-3.051],[seat,1.22,-2.995],.019,.014);
  }
  box(clerk,white,seat+.105,1.211,-3.012,.079,.053,.012);
  box(clerk,ochre,seat+.105,1.231,-3.004,.079,.014,.006);
  underLamp(clerk);
  const head=new T.Group();
  head.name="Receptionist";
  head.position.set(seat,1.491,-3.078);
  clerk.add(head);
  sphere(head,skinTone,0,.005,0,.111,.14,.112,24);
  sphere(head,hair,0,.057,-.039,.124,.119,.133,20);
  sphere(head,hair,.008,.108,-.127,.084,.076,.085,14);
  for(let i=-6;i<=6;i++){
    const a=i*.257;
    sphere(head,i%2?hair:"#41282b",.103*Math.sin(a),.037+.064*Math.cos(a),
      -.016+.088*Math.cos(a),.027,.032,.03,10);
  }
  sphere(head,skinTone,0,-.013,.11,.015,.029,.016,12);
  sphere(head,"#be6c49",0,-.031,.118,.021,.013,.013,12);
  for(const s of sides){
    sphere(head,skinTone,s*.107,-.017,0,.019,.032,.021);
    sphere(head,ochre,s*.113,-.043,.012,.008,.009,.007);
    sphere(head,"#fff3de",s*.044,.003,.101,.024,.012,.009,14).rotation.y=s*.37;
    sphere(head,ink,s*.043,.004,.109,.011,.011,.006,12);
    sphere(head,white,s*.043-.004,.008,.115,.003,.003,.002,8);
    sphere(head,hair,s*.044,.028,.101,.026,.004,.005,14).rotation.set(0,s*.385,-s*.144,"YXZ");
  }
  const smile=new T.CatmullRomCurve3([[-.036,-.052,.098],[0,-.063,.101],[.036,-.052,.098]]
    .map(p=>new T.Vector3(...p)));
  mesh(head,"#762e2c",new T.TubeGeometry(smile,12,.005,6));
  underLamp(head);

  // A cantilever keeps the turn from the road to the gate unobstructed.
  const w=front.length,run=3.46;
  box(f,cream,w/2,3.235,run/2,w+.42,.17,run+.27).rotation.x=.069;
  box(f,teal,w/2,3.34,run/2,w+.5,.073,run+.35).rotation.x=.069;
  box(f,pine,w/2,2.983,run-.29,w+.15,.23,.26);
  for(const x of [4.08,7.85,11.67,15.28]){
    const z=run-.29,y=front.level(x,z);
    box(f,cream,x,(y+2.96)/2,z,.225,3.02-y,.225);
    box(f,teal,x,y+.351,z,.316,.77,.316);
    box(detail,ochre,x,y+.755,z,.34,.062,.34);
    box(detail,trim,x,2.766,z,.348,.142,.348);
    for(const side of sides)if(x+side*.67<w)beam(detail,cream,[x,2.372,z],[x+side*.67,2.938,z],.086);
    reserve(...front.point(x,z),.51);
  }
  for(let x=.11;x<w;x+=.73){
    box(detail,"#cdbd9f",x,3.124,run/2,.067,.106,run).rotation.x=.069;
  }
  for(const x of [door,5.63,9.52,13.4]){
    box(detail,iron,x,3.02,1.41,.84,.111,.32);
    box(detail,"#fff4d5",x,2.945,1.41,.73,.049,.265);
  }

  const signX=6.98,signY=3.576;
  box(f,pine,signX,signY,run+.064,13.79,1.26,.205);
  for(const side of sides)box(f,ochre,signX,signY+side*.595,run+.184,13.77,.044,.05);
  const letters=kit.sign(f,b.name,signX+.61,signY,run+.178,12.25,1.124,
    {bg:"#104c4c",ink:"#fff7da",font:"bold 80px sans-serif"});
  letters.name="Hospital name";
  const emblem=kit.cylinder(f,white,.924,signY,run+.196,.487,.487,.074,32);
  emblem.rotation.x=Math.PI/2;
  for(const side of sides)box(f,teal,.924,signY,run+.254,side===1?.627:.222,side===1?.222:.627,.069);
  kit.sign(detail,"Main entrance",door,2.701,.132,2.473,.372,
    {bg:"#17544e",ink:white,font:"bold 80px sans-serif"});
  const south=facade(0).frame(joinery);
  box(south,pine,32.35,2.832,.365,5.62,.65,.128);
  kit.sign(south,"Main entrance  →",32.35,2.832,.44,5.48,.57,
    {bg:"#165852",ink:white,font:"bold 80px sans-serif"});

  // Timber benches under the shelter, level seats with feet fitted to the slope.
  for(const x of [9.58,13.42]){
    const y=front.level(x,1.02)+.482;
    for(let j=0;j<4;j++)box(detail,timber,x,y,.782+j*.122,2.55,.069,.10);
    for(let j=0;j<3;j++)box(detail,"#b57b45",x,y+.2+j*.125,.716,2.55,.1,.049).rotation.x=-.11;
    for(const side of sides){
      const u=x+side*.981;
      for(const d of [.804,1.104]){
        const ground=front.level(u,d);
        box(detail,iron,u,(ground+y)/2,d,.072,y-ground+.056,.07);
      }
      box(detail,iron,u,y+.25,.674,.085,.599,.067);
      box(detail,iron,u,y+.214,.956,.062,.057,.509);
      box(detail,iron,u,y+.11,1.175,.062,.232,.057);
    }
    for(const offset of [-.9,0,.9])reserve(...front.point(x+offset,.978),.59);
  }

  const people=[];
  for(const [s,d,heading,seed] of [[5.15,1.243,1.1,16],[6.36,1.982,-2.03,20]]){
    const [x,z]=front.point(s,d),person=MarindiPerson(kit,{seed});
    person.group.position.set(x,ground(x,z)-.014,z);
    person.group.rotation.y=front.yaw+heading;
    visitors.add(person.group);
    people.push(person);
    reserve(x,z,.58);
  }

  // Set flush paving over the regional ground mesh. The warmer walking
  // strip is measured from the registered line, including the kink at the gate.
  const route=explorerPath(b.path);
  const court=sheets("Hospital paving",skin("#cebb9d",false,true));
  function pave(x0,x1,z0,z1){
    const cols=Math.ceil((x1-x0)/.85),rows=Math.ceil((z1-z0)/.64);
    const at=(i,j)=>{
      const x=x0+(x1-x0)*i/cols,z=z0+(z1-z0)*j/rows;
      return [x,ground(x,z)-.016,z];
    };
    for(let j=0;j<rows;j++)for(let i=0;i<cols;i++){
      const slab=[at(i,j),at(i,j+1),at(i+1,j+1),at(i+1,j)];
      court.face(slab,slab.map(([x,,z])=>[x,z]));
    }
  }
  pave(542,561,-849,-823.1);
  pave(505,542,-831,-826.57);
  court.finish();
  const walk=sheets("Hospital walk",skin("#e5c181",false,true));
  // Meet both legs at a common mitre. Offsetting each leg independently
  // leaves folds on the inside of the turn, right at the gate.
  const end=route.at(route.length-4.61);
  const line=[...b.path.slice(0,-1),[end.x,end.z]];
  const normals=line.slice(1).map(([x,z],i)=>{
    const [u,v]=line[i],length=Math.hypot(x-u,z-v);
    return [(v-z)/length,(x-u)/length];
  });
  const cuts=line.map(([x,z],i)=>{
    const [a,c]=normals[i-1]||normals[0],[u,v]=normals[i]||normals.at(-1);
    const scale=.925/(1+a*u+c*v);
    return sides.map(side=>i===0?front.point(door-side*.925):[x+side*(a+u)*scale,z+side*(c+v)*scale]);
  });
  for(let i=1;i<cuts.length;i++){
    const n=Math.ceil(Math.hypot(line[i][0]-line[i-1][0],line[i][1]-line[i-1][1])/.36);
    function at(j,k){
      const [u,v]=cuts[i-1][k],[a,c]=cuts[i][k];
      const x=u+(a-u)*j/n,z=v+(c-v)*j/n;
      return [x,ground(x,z)-.005,z];
    }
    for(let j=0;j<n;j++){
      const slab=[at(j,0),at(j,1),at(j+1,1),at(j+1,0)];
      walk.face(slab,slab.map(([x,,z])=>[x,z]));
    }
  }
  walk.finish();

  kit.finish(shell);
  kit.finish(joinery);
  const x=557.9,z=-825.12,[u,v]=front.point(5.15,1.79);
  const stop={mode:"walk",x,z,height:1.62,speed:0,fov:46,yaw:Math.atan2(u-x,z-v),
    pitch:Math.atan2(base+2.02-ground(x,z)-1.62,Math.hypot(x-u,z-v))};
  function update(x,z,height,t,wet){
    const d=Math.hypot(x-b.entrance[0],z-b.entrance[1],height);
    joinery.visible=d<105;
    visitors.visible=d<54;
    if(visitors.visible){
      people.forEach((p,i)=>p.update(t+i*.361));
      // Look up from the monitor as someone approaches, with a quiet nod.
      const greet=T.MathUtils.smoothstep(d,3,7);
      const nod=Math.max(0,Math.sin(t*1.24))**6;
      head.rotation.set(.31*greet-.035+.129*nod,.52*greet-.065+.031*Math.sin(.85*t),
        .027*Math.sin(t*.69),"YXZ");
    }
    roofSurface.roughness=wet?.37:.56;
  }
  const roofSurface=group.getObjectByName("Hospital roof").material;
  update(0,0,300,0,false);
  return {group,obstacles,stop,update};
};
