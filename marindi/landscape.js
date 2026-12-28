// The same terrain carries the land-use painting, roof groups and trees.
globalThis.MarindiLandscape=function(kit,region) {
  const T=THREE;
  const {ground,fields,roofs,roads,streets,streams,lake,grid,ox,oz}=region;
  const root=new T.Group(), distant=new T.Group();
  root.add(distant);
  const rng=kit.random(617), choose=list=>list[Math.floor(rng()*list.length)];
  const atMarket=(x,z)=>Math.abs(x)<41 && z>-43 && z<69;
  const half=7500;
  const surface=document.createElement("canvas");
  surface.width=surface.height=4096;
  let c=surface.getContext("2d");
  const ratio=surface.width/(2*half);
  c.translate(2048,2048);
  c.scale(ratio,ratio);
  c.fillStyle="#7da65b";
  c.fillRect(-half,-half,2*half,2*half);
  c.lineJoin=c.lineCap="round";
  function path(points){
    c.beginPath();c.moveTo(...points[0]);for(const p of points.slice(1))c.lineTo(...p);
  }
  function line(color,width){c.strokeStyle=color;c.lineWidth=width;c.stroke()}
  const crops=["#d9b560","#adbf65","#dee279","#a5ba45","#81b454","#d5cb6b","#cc9450"];
  for(const {points,tone} of fields){
    path(points);
    c.fillStyle=crops[tone%crops.length];c.fill();
    c.save();c.clip();
    const [x,z]=points[0];
    c.translate(x,z);c.rotate(Math.atan2(points[1][1]-z,points[1][0]-x));
    c.beginPath();
    for(let i=-650;i<650;i+=14){c.moveTo(i,-650);c.lineTo(i,650)}
    line("#52632544",4);c.restore();
    path(points);line("#618946",6);
  }
  function town(detail) {
    for(const {x,z,w,d,angle} of roofs){
      if(detail&&Math.hypot(x,z)>1250)continue;
      if(atMarket(x,z)||Math.abs(x)<75&&Math.abs(z)<47)continue;
      c.save();c.translate(x,z);c.rotate(angle);
      c.fillStyle="#b0b47c";c.fillRect(-w*.68,-d*.88,w*1.36,d*1.76);
      c.fillStyle="#c7ac82";c.fillRect(-w*.57,-d*.72,w*1.14,d*1.44);
      c.restore();
      c.save();c.translate(x-4,z-3);c.rotate(angle);
      c.fillStyle="#46393883";c.fillRect(-w*.51,-d*.48,w*1.02,d*.96);
      c.restore();
    }
    for(const linePoints of streams){
      const source=linePoints[0];
      const spring=!region.onLake(...source) && !streams.some(other=>
        other!==linePoints && Math.hypot(source[0]-other.at(-1)[0],source[1]-other.at(-1)[1])<10);
      for(const [color,width] of [["#618849",76],["#dfc786",55],["#7cd3b5",49],["#289798",41]]){
        if(!spring){path(linePoints);line(color,width);continue}
        for(let i=1;i<linePoints.length;i++){
          const end=linePoints[i];
          const f=T.MathUtils.smoothstep(Math.hypot(end[0]-source[0],end[1]-source[1]),0,990);
          path([linePoints[i-1],end]);line(color,width*(.06+.94*f));
        }
      }
      if(detail){
        c.setLineDash([5,12,16,6]);line("#47aba7",26);
        c.setLineDash([]);
        for(let i=1;i<linePoints.length;i++){
          const [x,z]=linePoints[i-1],[u,v]=linePoints[i];
          for(let j=0;j<Math.hypot(u-x,v-z)*.28;j++){
            const f=rng(),sz=.01+rng()*.07,b=(rng()-.5)*34,a=(rng()-.5)*5;
            path([[x+(u-x)*f+a,z+(v-z)*f+b],[x+(u-x)*(f+sz)+a,z+(v-z)*(f+sz)+b]]);
            line("#baffe7a0",.6);
          }
        }
      }
    }
  }
  town(false);
  path(lake);c.closePath();
  const water=c.createRadialGradient(-2320,0,320,-2260,0,1450);
  water.addColorStop(0,"#16899d");water.addColorStop(.65,"#29a6ae");water.addColorStop(1,"#5fc8ba");
  c.fillStyle=water;c.fill();line("#eddf9d",26);line("#a3e6ce",10);
  c.save();c.clip();c.fillStyle="#d8ffed80";
  for(let i=0;i<4700;i++)c.fillRect(-3900+rng()*2800,-1490+rng()*3000,6+rng()*16,2);
  c.restore();
  // Carry the current across the narrow sand fringe at the mouths.
  for(const s of streams)for(let i=1;i<s.length;i++){
    const [x,z]=s[i-1],[u,v]=s[i];
    if(region.onLake(x,z)===region.onLake(u,v))continue;
    let a=0,b=1;
    for(let j=0;j<12;j++){
      const t=(a+b)*.5;
      if(region.onLake(x+t*(u-x),z+t*(v-z))===region.onLake(x,z))a=t;
      else b=t;
    }
    const cx=x+a*(u-x),cz=z+a*(v-z),r=Math.hypot(u-x,v-z);
    const dx=(u-x)*23/r,dz=(v-z)*23/r;
    path([[cx-dx,cz-dz],[cx+dx,cz+dz]]);
    line("#35a7a5",37);
  }
  function ways(detail) {
    for(const pts of streets){path(pts);line("#95865d",12);line("#e4c992",10)}
    if(detail){
      path([[-41,-45],[41,-45],[41,69],[-41,69],[-41,-45]]);
      line("#988461",12);line("#cfb68d",11);
      path([[0,69],[0,62]]);line("#d7be94",11);
    }
    for(const road of roads){
      path(road);line("#ab976c",22);line("#edcc98",17);line("#a5886b",11);
      if(detail){
        c.setLineDash([4,6]);line("#f5e3b2",.65);c.setLineDash([]);
      }
    }
  }
  ways(false);
  for(let i=0;i<120000;i++){
    const x=(rng()-.5)*14000,z=(rng()-.5)*14000;
    c.fillStyle=i%2?"#fff1c114":"#0643120c";
    c.fillRect(x,z,rng()*39,rng()*26);
  }
  const tex=new T.CanvasTexture(surface);
  tex.colorSpace=T.SRGBColorSpace;
  tex.anisotropy=4;
  // A second tile resolves individual pavements near the market without a
  // high-resolution raster of the whole country.
  const inset=document.createElement("canvas");
  inset.width=inset.height=2048;
  const span=1440;
  c=inset.getContext("2d");
  c.translate(1024,1024);c.scale(2048/span,2048/span);
  c.fillStyle="#7da65b";c.fillRect(-span/2,-span/2,span,span);
  c.lineJoin=c.lineCap="round";
  town(true);ways(true);
  for(let i=0;i<115000;i++){
    c.fillStyle=i%3?"#fff1c116":"#29531816";
    c.fillRect((rng()-.5)*span,(rng()-.5)*span,rng()*8,rng()*4);
  }
  const detailTex=new T.CanvasTexture(inset);
  detailTex.colorSpace=T.SRGBColorSpace;
  detailTex.anisotropy=4;
  // Fine facets near town, coarser facets at the horizon.
  const positions=[],indices=[],uv=[],colors=[],coords=[0];
  for(let u=0;u<28000;){
    u+=Math.max(14,Math.min(220,u*.053));
    coords.push(u);coords.unshift(-u);
  }
  const size=coords.length;
  const white=new T.Color(), forest=new T.Color("#397f60"), rock=new T.Color("#857e5e");
  for(let b=0;b<size;b++)for(let a=0;a<size;a++){
    const x=coords[a],z=coords[b],i=b*size+a;
    const dist=Math.hypot(x,z);
    let y=ground(x,z);
    const strength=T.MathUtils.smoothstep(y,45,590);
    y+=strength*(Math.sin(.007*x+.011*z)*Math.cos(.016*z-.004*x)*65+75*(rng()-.5));
    const inland=grid.land(ox+x/1000,oz+z/1000);
    const outside=dist>4300&&!inland;
    const fade=T.MathUtils.smoothstep(dist,4300,7100);
    positions.push(x,y-.07,z);
    uv.push(.5+x/(half*2),.5-z/(half*2));
    white.set("#ffffff").lerp(forest,Math.max(strength*.9,fade*.56));
    white.lerp(rock,T.MathUtils.smoothstep(y,1350,3200));
    if(outside)white.set("#6bbed2");
    else white.multiplyScalar(1-.17*strength*(1+Math.sin(x*.004)*Math.sin(z*.003))-.045*rng());
    colors.push(white.r,white.g,white.b);
    if(a<size-1 && b<size-1)indices.push(i,i+size,i+1,i+size,i+size+1,i+1);
  }
  const geometry=new T.BufferGeometry();
  geometry.setIndex(indices);
  geometry.setAttribute("position",new T.Float32BufferAttribute(positions,3));
  geometry.setAttribute("color",new T.Float32BufferAttribute(colors,3));
  geometry.setAttribute("uv",new T.Float32BufferAttribute(uv,2));
  geometry.computeVertexNormals();
  const groundMaterial=new T.MeshLambertMaterial({vertexColors:true,map:tex,flatShading:true});
  const sunClock={value:0};
  function morning(shader){
    // Keep a little tonal relief on the ridge as the camera enters the town.
    shader.fragmentShader=shader.fragmentShader.replace("#include <fog_fragment>",`
       float aerial=1.-exp(-fogDensity*fogDensity*vFogDepth*vFogDepth);
       float ridge=smoothstep(.0001,.00045,fogDensity);
       vec3 haze=mix(fogColor,vec3(.69,.82,.86),ridge);
       gl_FragColor.rgb=mix(gl_FragColor.rgb,haze,aerial*(1.-.17*ridge));`);
  }
  // Outside the local map use the height colours, avoiding stretched field edges.
  groundMaterial.onBeforeCompile=shader=>{
    shader.uniforms.neighbourhood={value:detailTex};
    shader.uniforms.sunClock=sunClock;
    shader.fragmentShader="uniform float sunClock; uniform sampler2D neighbourhood;\n"+shader.fragmentShader.replace("#include <map_fragment>",
      `vec4 tile=texture2D(map,vMapUv);
       float edge=max(abs(vMapUv.x-.5),abs(vMapUv.y-.5));
       vec2 townUv=(vMapUv-.5)*${2*half/span}+.5;
       tile=mix(texture2D(neighbourhood,townUv),tile,smoothstep(.031,.047,edge));
       float wet=smoothstep(.1,.22,tile.b-tile.r);
       vec2 p=vMapUv*15000.;
       float wave=sin(p.x*.079+p.y*.213+sunClock*1.35+sin(p.x*.031-p.y*.103)*3.);
       wave+=cos(p.x*.109-p.y*.27+sunClock*1.5+cos(p.x*.179+p.y*.02)*2.);
       float gleam=smoothstep(.22,.96,sin(p.x*.023+p.y*.049)*cos(p.y*.022));
       tile.rgb+=vec3(.26,.26,.18)*wet*gleam*smoothstep(1.54,2.,wave);
       float shadow=sin(p.x*.002+p.y*.003-sunClock*.05)+cos(p.x*.004-p.y*.001);
       tile.rgb*=1.-.19*smoothstep(.5,1.9,shadow);
       diffuseColor *= mix(tile,vec4(.55,.74,.57,1.),smoothstep(.41,.5,edge));`);
    morning(shader);
  };
  const floor=new T.Mesh(geometry,groundMaterial);
  floor.receiveShadow=true;
  root.add(floor);

  const dummy=new T.Object3D();
  function instances(g,parts,container) {
    const m=new T.InstancedMesh(g,new T.MeshLambertMaterial({flatShading:true}),parts.length);
    m.material.onBeforeCompile=morning;
    parts.forEach(([x,y,z,w,h,d,yaw,color],i)=>{
      dummy.position.set(x,y,z);
      dummy.rotation.y=yaw;
      dummy.scale.set(w,h,d);
      dummy.updateMatrix();
      m.setMatrixAt(i,dummy.matrix);
      m.setColorAt(i,white.set(color));
    });
    container.add(m);
  }
  const walls=[],tiles=[],blocks=[],trees=[],shrubs=[],trunks=[];
  const fades=["#f1c084","#eadbb4","#fce9be","#f7cfa7","#e8e4d7","#95cabe","#e8ae81"];
  const clay=["#cc7043","#a84528","#eb8c54","#b65736","#557779","#db7047","#dee5d2"];
  const canopy=["#255f40","#43743a","#39754e","#4b8c44","#629b4d","#548737"];
  function tree(x,z,r){
    if(!region.canPlant(x,z,r))return;
    const y=ground(x,z);
    const close=Math.hypot(x,z)<670;
    trees.push([x,y+r*(close?1.56:.68),z,r,r*1.2,r,rng()*6,choose(canopy)]);
    if(close){
      trunks.push([x,y+.6*r,z,.16*r,1.4*r,.16*r,0,"#665035"]);
      for(const s of [-1,1])trees.push([x+s*r*.59,y+r*(1.4+rng()*.55),z+r*(rng()-.5),
        r*.64,r*.8,r*.71,rng()*6,choose(canopy)]);
    }
    shrubs.push([x-r*.68,y+.02,z-r*.5,r*1.45,.12,r*1.14,.6,"#516539"]);
  }
  for(const {x,z,w,d,angle} of roofs) {
    const dist=Math.hypot(x,z);
    if(atMarket(x,z)||region.onLake(x,z))continue;
    const near=dist<460;
    const units=Math.max(1,Math.round(w/(near?12:19)));
    const blockW=w/units;
    for(let i=0;i<units;i++){
      const along=(i+.5)*blockW-w/2;
      const a=x+Math.cos(angle)*along,b=z+Math.sin(angle)*along,y=ground(a,b);
      const h=3.6+Math.floor(rng()*3)*3.1;
      const depth=Math.min(d,near?17:24)*(.79+rng()*.16);
      if(near && (Math.abs(a)<51 && b<82 && b> -56 || !region.canPlant(a,b,Math.min(5,depth*.34))))continue;
      const wall=choose(fades),roof=choose(clay);
      if(near){
        blocks.push({x:a,y,z:b,w:blockW*.87,h,d:depth,yaw:-angle,wall,roof});
        continue;
      }
      walls.push([a,y+h*.5-1.6,b,blockW*.87,h+3.2,depth,-angle,wall]);
      const rh=Math.min(3.1,depth*.23);
      tiles.push([a,y+h+rh*.5,b,blockW*.97,rh,depth+1,-angle,roof]);
    }
    if(rng()<.84)tree(x+w*.4,z+d*.63,2+rng()*4.6);
    if(near)tree(x-w*.51,z-d*.66,1.9+rng()*2.9);
  }
  // Street trees at uneven intervals between the road shoulder and the lots.
  for(const path of [...streets,...roads])for(let i=1;i<path.length;i++){
    const [x,z]=path[i-1],[u,v]=path[i];
    const length=Math.hypot(u-x,v-z);
    if(!length)continue;
    for(let d=9;d<length;d+=12+rng()*22){
      const a=x+(u-x)*d/length,b=z+(v-z)*d/length;
      if(Math.hypot(a,b)>1800)continue;
      for(const side of [-1,1]){
        if(rng()<.24)continue;
        const dist=side*((roads.includes(path)?14:10)+rng()*2.5);
        const px=a+(v-z)*dist/length,pz=b-(u-x)*dist/length;
        if(Math.abs(px)<46 && Math.abs(pz-13)<63)continue;
        if(blocks.some(h=>Math.abs(h.x-px)<h.w*.53+1&&Math.abs(h.z-pz)<h.d*.53+1))continue;
        tree(px,pz,2.4+rng()*2.2);
      }
    }
  }
  // Small groves and gardens break up the grass between roof groups.
  for(let i=0;i<1650;i++){
    const r=68+Math.pow(rng(),1.5)*1930,angle=rng()*Math.PI*2;
    const x=Math.sin(angle)*r,z=Math.cos(angle)*r;
    if(blocks.some(h=>Math.hypot(h.x-x,h.z-z)<Math.max(h.w,h.d)*.72+6))continue;
    for(let j=0;j<3;j++)tree(x+(rng()-.5)*17,z+(rng()-.5)*17,1.9+rng()*4);
  }
  for(let i=0;i<850;i++){
    const a=rng()*Math.PI*2,r=2700+rng()*5100;
    const x=r*Math.cos(a),z=r*Math.sin(a);
    if(ground(x,z)<80)continue;
    for(let j=0;j<9;j++)tree(x+(rng()-.5)*195,z+(rng()-.5)*145,10+rng()*18);
  }
  for(const {points} of fields) {
    const [x,z]=points[0];
    if(Math.hypot(x,z)<200)continue;
    for(let i=0;i<6;i++)tree(x+(rng()-.5)*36,z+(rng()-.5)*36,5+rng()*10);
  }
  const river=streams.find(line=>line.some(([x,z])=>Math.hypot(x,z)<500));
  if (river) {
    const bank=river;
    for(let i=1;i<bank.length;i++) {
      const [x,z]=bank[i],[u,v]=bank[i-1];
      if(Math.hypot(x,z)>1700)continue;
      for(let j=0;j<Math.hypot(u-x,v-z)*.16;j++){
        const f=rng(),a=x+(u-x)*f,b=z+(v-z)*f;
        tree(a,b+(rng()>.5?1:-1)*(31+19*rng()),2+rng()*5);
      }
    }
  }
  instances(new T.BoxGeometry(),walls,distant);
  instances(new T.BoxGeometry(),trunks,distant);
  instances(new T.ConeGeometry(Math.SQRT1_2,1,4).rotateY(Math.PI/4),tiles,distant);
  instances(new T.IcosahedronGeometry(1),trees,distant);
  instances(new T.IcosahedronGeometry(1),shrubs,distant);
  distant.add(MarindiBlocks(kit,blocks));
  for(const {x,z,yaw} of region.crossings){
    const bridge=MarindiBridge(kit,{length:108,width:15});
    bridge.position.set(x,ground(x,z),z);
    bridge.rotation.y=yaw;
    distant.add(bridge);
  }
  const vehicles=MarindiTraffic(region).map(trip=>{
    const model=MarindiVehicle(kit,trip);
    root.add(model);
    return {model,trip};
  });

  const sky=new T.Mesh(new T.SphereGeometry(1,32,20),new T.ShaderMaterial({
    side:T.BackSide,depthWrite:false,
    vertexShader:`varying vec3 dir;
      void main(){dir=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader:`varying vec3 dir;
      void main(){
        vec3 n=normalize(dir);
        float p=pow(max(n.y,0.),.58);
        vec3 haze=mix(vec3(.82,.89,.87),vec3(.29,.72,.90),smoothstep(.04,.62,p));
        vec3 c=mix(haze,vec3(.07,.37,.65),p*p);
        float d=max(0.,dot(n,normalize(vec3(.94,.32,-.16))));
        gl_FragColor=vec4(c+vec3(.65,.39,.2)*pow(d,18.)+.35*pow(d,260.),1.);
      }`
  }));
  sky.renderOrder=-10;root.add(sky);
  const cloud=MarindiClouds(kit);
  const flock=MarindiFlock(kit);
  root.add(cloud,flock.group);
  function update(t,eye) {
    sunClock.value=t;
    sky.position.copy(eye);
    sky.scale.setScalar(eye.y>100?44000:14000);
    cloud.position.x=t*3;
    cloud.visible=eye.y>140;
    flock.update(t);
    for(const {model,trip} of vehicles){
      const {x,y,z,yaw}=trip.at(t);
      model.position.set(x,y,z);
      model.rotation.y=yaw;
    }
  }
  return {group:root,update};
};
