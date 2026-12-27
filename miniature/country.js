// A story-independent model. All positions are in local kilometres.
globalThis.buildSolmara = function (atlas, terrain) {
  const T = globalThis.THREE;
  const {water:drainage,access,coverage,towers,fields}=terrain;
  const {project,coord,coast,surface,size}=terrain;
  const shore=drainage?solmaraShore(atlas,terrain):null;
  const onShore=(x,z)=>shore?.patches.has(
    Math.floor((x-coord(0))/terrain.step)+size*Math.floor((z-coord(0))/terrain.step));
  function height(x,z) {
    if(!onShore(x,z)) return terrain.height(x,z);
    const {y,level}=shore.sample(x,z);
    return Math.max(y,level);
  }
  const bankClear=(x,z,r)=>!onShore(x,z)||shore.sample(x,z).distance>=r;
  const model = new T.Group();
  const details=globalThis.solmaraDetails;
  const landuse=solmaraCover(terrain,details);
  let seed = 910;
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647;

  function mesh(geometry,material) {
    const obj = new T.Mesh(geometry,material);
    model.add(obj);
    return obj;
  }
  const pos=[], colours=[], seaPos=[], distances=[], landFaces=[], seaFaces=[];
  const palette = [
    [0,"#c0d882"],[0.9,"#a1c96b"],[2.2,"#7ab963"],[4,"#599c60"],
    [5.5,"#83a659"],[7,"#acb579"],[8.3,"#ae9b7f"],[10,"#d1c6ac"],[12,"#fff6df"]
  ].map(([h,c])=>[h,new T.Color(c)]);
  const sand = new T.Color("#ffe2a1");
  const basalt = new T.Color("#76635f");
  const gardens=["#d9b752","#bdcc60","#f1cf68","#a3bd48","#d4db78"].map(c=>new T.Color(c));
  const rainForest=new T.Color("#268366");
  const dryGrass=new T.Color("#dab963");
  const steepness = new Float32Array(surface.length);
  const shade = new T.Color();
  for (let k=0;k<surface.length;k++) {
    const i=k%size, j=Math.floor(k/size), x=coord(i), z=coord(j), y=surface[k];
    pos.push(x,y,z);
    const lake=drainage?.lakeLevels[k];
    seaPos.push(x,lake ? .22+.0038*lake : 0,z);
    distances.push(lake?100-coast[k]:-coast[k]);
    const n = palette.findIndex(([h],i)=>i>0 && (h>y || i===palette.length-1));
    const [low,a]=palette[n-1], [high,b]=palette[n];
    shade.copy(a).lerp(b,T.MathUtils.clamp((y-low)/(high-low),0,1));
    const exposure=.5+.5*Math.tanh((x+.45*z-18)/20);
    const woodland=T.MathUtils.smoothstep(y,.5,2.4)*(1-T.MathUtils.smoothstep(y,5,8));
    shade.lerp(rainForest,woodland*exposure*.68);
    shade.lerp(dryGrass,(1-exposure)*.35*(1-woodland));
    if (y>1) {
      const slope=Math.hypot(surface[k+1]-surface[k-1],surface[k+size]-surface[k-size])/(2*terrain.step);
      steepness[k]=slope;
      shade.lerp(basalt,.87*T.MathUtils.smoothstep(slope,.52,1.55)*T.MathUtils.smoothstep(y,1,3.8));
    }
    shade.lerp(sand,coast[k]<0.3 ? 1 : coast[k]<0.8 ? 0.21 : 0);
    if(fields[k]) shade.copy(gardens[fields[k]-1]);
    shade.multiplyScalar(0.94+random()*0.10+0.035*Math.sin(x*2+Math.cos(z*1.6)));
    colours.push(shade.r,shade.g,shade.b);
    if (i===size-1 || j===size-1) continue;
    if(shore?.patches.has(k)) continue;
    const faces=[k,k+size,k+1,k+1,k+size,k+size+1];
    if (coast[k]>-0.8 && !(lake && coast[k]<0 && faces.every(v=>coast[v]<0))) landFaces.push(...faces);
    if (lake && coast[k]<0) pos[pos.length-2]-=.08;
    if (coast[k]<0.8) seaFaces.push(...faces);
  }
  // Subdivide only along the source shore. Sample the colour of the same
  // coarse land triangle for every new point, including thematic overlays.
  const shoreCells=[];
  if(shore) {
    const n=4, vertices=new Map(),stride=(size-1)*n+1;
    function vertex(a,b) {
      const key=b*stride+a;
      if(vertices.has(key)) return vertices.get(key);
      const x=coord(a/n),z=coord(b/n),source=terrain.index(x,z);
      const {distance,level,y}=shore.sample(x,z);
      const k=pos.length/3;
      pos.push(x,y,z);
      seaPos.push(x,level,z);
      distances.push((level?100:0)-distance);
      shoreCells.push(source);
      const i=Math.floor(a/n),j=Math.floor(b/n),u=a/n-i,v=b/n-j,p=i+j*size;
      for(let d=0;d<3;d++) {
        const c=h=>colours[h*3+d];
        const shade=u+v<=1?c(p)*(1-u-v)+c(p+1)*u+c(p+size)*v:
          c(p+size+1)*(u+v-1)+c(p+1)*(1-v)+c(p+size)*(1-u);
        colours.push(shade);
      }
      vertices.set(key,k);
      return k;
    }
    for(const k of shore.patches) {
      const a=k%size*n,b=Math.floor(k/size)*n;
      for(let i=0;i<n;i++) for(let j=0;j<n;j++) {
        const x=a+i,z=b+j;
        const tl=vertex(x,z),tr=vertex(x+1,z),bl=vertex(x,z+1),br=vertex(x+1,z+1);
        landFaces.push(tl,bl,tr,tr,bl,br);
        seaFaces.push(tl,bl,tr,tr,bl,br);
      }
    }
  }
  function geometry(positions,faces) {
    const g=new T.BufferGeometry();
    g.setAttribute("position",new T.Float32BufferAttribute(positions,3));
    g.setIndex(faces);
    return g;
  }
  const ground=geometry(pos,landFaces);
  ground.setAttribute("color",new T.Float32BufferAttribute(colours,3));
  const hills=mesh(ground,new T.MeshStandardMaterial({vertexColors:true,flatShading:true,roughness:1}));
  hills.receiveShadow=hills.castShadow=true;

  // A continuous shelf and a broken line of surf around every coast.
  const ocean=geometry(seaPos,seaFaces);
  ocean.setAttribute("shelf",new T.Float32BufferAttribute(distances,1));
  const water = new T.ShaderMaterial({
    uniforms:{rain:{value:0}},
    vertexShader:`
      attribute float shelf;
      varying float depth;
      varying vec2 p;
      void main(){
        depth=shelf;
        p=position.xz;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
      }`,
    fragmentShader:`
      varying float depth;
      varying vec2 p;
      uniform float rain;
      float hash(vec2 cell) {
        vec3 p3=fract(cell.xyx*.1031);
        p3+=dot(p3,p3.yzx+33.33);
        return fract((p3.x+p3.y)*p3.z);
      }
      float ripple(vec2 uv) {
        vec2 cell=floor(uv);
        vec2 local=fract(uv)-.5;
        float seed=hash(cell);
        local.y+=.57*(hash(cell+7.)-.5)+.028*cos(local.x*12.);
        local.x+=(seed-.5)*.4;
        float glint=length(local*vec2(4.,15.));
        return (1.-smoothstep(.15,1.,glint))*smoothstep(.37,.99,seed);
      }
      void main(){
        bool lake=depth>90.;
        float d=max(0.,lake?depth-100.:depth);
        float wave=sin(p.x*3.+p.y*0.9)+cos(p.y*1.4+p.x*.8)+sin(p.y*.001+p.x*.5);
        float deep=smoothstep(.15,9.,d+.26*wave);
        deep=max(deep,smoothstep(68.,72.,max(abs(p.x),abs(p.y))));
        vec3 c=mix(vec3(.12,.708,.743),vec3(.07,.485,.627),deep);
        c=mix(vec3(.51,.89,.82),c,smoothstep(0.,2.1,d+.075*wave));
        float lines=sin((d+.055*wave)*13.);
        c+=.05*max(0.,lines)*(1.-smoothstep(.2,2.,d));
        c=mix(c,vec3(.97,1.,.92),1.-smoothstep(.05,.17,d+.03*wave));
        vec2 uv=vec2(dot(p,vec2(.45,-.89)),dot(p,vec2(.89,.45)));
        c+=.37*ripple(uv*vec2(.58,1.9))+.21*ripple(uv*vec2(1.05,3.8));
        c+=.009*wave+.004*sin(p.x*21.+p.y*3.);
        if(lake) c=mix(vec3(.12,.67,.67),vec3(.045,.40,.55),smoothstep(.0,1.3,d))+.10*ripple(uv*vec2(1.,3.));
        gl_FragColor=vec4(mix(c,c*vec3(.86,.82,.9)+vec3(.035,.035,.05),rain),1.);
      }`
  });
  mesh(ocean,water);
  // Continue the sea outside the data bounds for oblique and overview cameras.
  const outer = 800, edge = coord(size-1);
  const seaBorder = new T.Shape();
  seaBorder.moveTo(-outer,-outer);
  for(const [x,y] of [[outer,-outer],[outer,outer],[-outer,outer]]) seaBorder.lineTo(x,y);
  const hole = new T.Path();
  hole.moveTo(-edge,-edge);
  for(const [x,y] of [[-edge,edge],[edge,edge],[edge,-edge]]) hole.lineTo(x,y);
  seaBorder.holes.push(hole);
  const border = new T.ShapeGeometry(seaBorder).rotateX(-Math.PI/2);
  border.setAttribute("shelf",new T.Float32BufferAttribute(new Array(border.attributes.position.count).fill(60),1));
  mesh(border,water);

  // Ribbon widths are map symbols, in horizontally exaggerated kilometres.
  // Sample both banks against the exact mesh triangles on steep mountains.
  const projected=layer=>layer.features.flatMap(f=>{
    const {type,coordinates}=f.geometry;
    return (type==="LineString"?[coordinates]:coordinates)
      .map(line=>({...f.properties,points:line.map(project)}));
  });
  const streams=drainage?drainage.rivers.map((points,i)=>({points,area:drainage.riverAreas[i],seasonal:drainage.seasonal[i]})):projected(atlas.rivers);
  const links=access?[...access.roads,{class:"trail",points:details.shorePath.slice(0,3).map(project)}]:projected(atlas.roads);
  const reserved=new Uint8Array(coast.length);
  const ribbons=[];
  function strip(lines,colour,width,category,detail=false,seasonal=false,local=false) {
    const paths=[],indices=[];
    for(const line of lines) {
      const {points}=line;
      for(let i=1;i<points.length;i++) {
        const [a,b]=points[i-1],[x,z]=points[i];
        const dx=x-a,dz=z-b,len=Math.hypot(dx,dz);
        if (!len) continue;
        const count=Math.ceil(len/.09);
        const w=width(line,i);
        for(let j=0;j<=count;j++) {
          const u=a+dx*j/count,v=b+dz*j/count,k=paths.length/3;
          const cell=terrain.index(u,v);
          reserved[cell]=1;
          // Share the tangent at joints so consecutive segments meet.
          let ex=dx/len,ez=dz/len;
          const adjacent=j===0?points[i-2]:j===count?points[i+1]:null;
          if(adjacent) {
            const sign=j===0?-1:1;
            const tx=(adjacent[0]-u)*sign,tz=(adjacent[1]-v)*sign;
            const l=Math.hypot(tx,tz)||1;
            ex+=tx/l; ez+=tz/l;
            const d=Math.hypot(ex,ez)||1;
            ex/=d; ez/=d;
          }
          for(const side of [-w,0,w]) {
            const px=u+side*ez,pz=v-side*ex;
            const lift=category==="water"?.024:category==="closure"?.071:category==="street"?.019:.048;
            paths.push(px,height(px,pz)+lift,pz);
          }
          if (j>0) for(let m=k;m<=k+1;m++) indices.push(m-3,m,m-2,m-2,m,m+1);
        }
      }
    }
    const obj=mesh(geometry(paths,indices),new T.MeshBasicMaterial({color:colour,side:T.DoubleSide}));
    ribbons.push({obj,category,detail,seasonal,local});
  }
  const bank=(r,i)=>r.area?Math.min(.135,.031+.008*Math.sqrt(r.area[i])):(r.importance===1?.085:.052);
  for(const seasonal of [false,true]) {
    const active=streams.filter(r=>!!r.seasonal===seasonal);
    if (!active.length) continue;
    strip(active,"#52bac6",bank,"water",false,seasonal);
    // At village scale national line widths can obscure an entire bank.
    // The local symbols retain the same centreline and area ranking.
    strip(active,"#399aa9",(r,i)=>.010+.21*bank(r,i),"water",false,seasonal,true);
    strip(active,seasonal?"#3eacbb":"#0985a1",(r,i)=>.014+.31*bank(r,i),"water",true,seasonal,true);
    strip(active,seasonal?"#199fbe":"#0879ab",(r,i)=>seasonal?bank(r,i)*1.13+.008:bank(r,i)*1.32+.027,"water",true,seasonal);
  }
  const trails=links.filter(r=>r.class==="trail");
  const roads=links.filter(r=>r.class!=="trail");
  strip(roads,"#ffe7b0",r=>r.class==="main road"?.102:.062,"road");
  strip(trails,"#ffe6b4",()=>.046,"road");
  strip(roads,"#ffe7b0",r=>r.class==="main road"?.022:.014,"street");
  strip(trails,"#ffe6b4",()=>.012,"street");
  strip(roads.filter(r=>r.class==="main road"),"#913b25",()=>.195,"road",true);
  strip(roads.filter(r=>r.class!=="main road"),"#ffb343",()=>.128,"road",true);
  strip(trails,"#8c2758",()=>.10,"road",true);
  strip(projected(atlas.ferries),"#deeaf7",()=>.093,"ferry",true);
  const closure=roads.filter(r=>r.closedInRain);
  if(closure.length) strip(closure,"#ca3419",()=>.185,"closure",true);

  // Use the narrow field verges and roof outlines from the country detail
  // layer at close range. At 400 m spacing the DEM cannot resolve terraces.
  const fieldPos=[],fieldColours=[],fieldFaces=[];
  const shades=["#ceab51","#acc353","#f1ce7b","#8eaa49","#b7cf6b","#dfc254"].map(c=>new T.Color(c));
  for (const {ring,tone} of landuse.fields) {
    const start=fieldPos.length/3;
    const points=ring.map(([x,z])=>new T.Vector2(x,z));
    const centre=points.reduce((p,v)=>p.add(v),new T.Vector2()).divideScalar(points.length);
    for(const v of points) {
      const {x,y:z}=v.lerp(centre,.055);
      fieldPos.push(x,height(x,z)+.017,z);
      fieldColours.push(...shades[tone].toArray());
    }
    for(const face of T.ShapeUtils.triangulateShape(points,[]))
      fieldFaces.push(...face.map(i=>start+i));
  }
  const plots=geometry(fieldPos,fieldFaces);
  plots.setAttribute("color",new T.Float32BufferAttribute(fieldColours,3));
  const farms=mesh(plots,new T.MeshStandardMaterial({vertexColors:true,side:T.DoubleSide,flatShading:true}));

  // Batch many individual miniature parts into a few draw calls.
  const trees=[], crowns=[], trunks=[], stones=[];
  const tones=ground.attributes.color;
  function shadeGround(x,z,strength) {
    const i=Math.round((x-coord(0))/terrain.step);
    const j=Math.round((z-coord(0))/terrain.step);
    for (let a=i-1;a<=i+1;a++) for (let b=j-1;b<=j+1;b++) {
      const k=a+b*size;
      const d=(coord(a)-x)**2+(coord(b)-z)**2;
      const factor=1-strength*Math.exp(-d/.13);
      tones.setXYZ(k,tones.getX(k)*factor,tones.getY(k)*factor,tones.getZ(k)*factor);
    }
  }
  const settlements=atlas.settlements.features.map(({geometry,properties})=>{
    const [x,z]=project(geometry.coordinates);
    return {...properties,x,z};
  });
  const neighbourhoods=new Map();
  for(const {id} of landuse.roofs) neighbourhoods.set(id,(neighbourhoods.get(id)??0)+1);
  const closeBlocks=[],closeRoofs=[],largeBlocks=[],largeRoofs=[];
  for(const {x,z,id,width,depth,angle} of landuse.roofs) {
    if(neighbourhoods.get(id)<20 || !bankClear(x,z,Math.max(width,depth))) continue;
    const y=height(x,z),w=width*1.72,d=depth*1.72;
    const h=.025+width*.73;
    const clay=["#a8432d","#c24c2f","#d77940","#995238","#517483"][Math.floor(random()*5)];
    closeBlocks.push([x,y+h/2-.022,z,w,h+.044,d,-angle,"#ffefd2"]);
    closeRoofs.push([x,y+h,z,w*1.15,.016,d*1.16,-angle,clay]);
  }
  for (const {x,z,rank} of settlements) {
    const angle=random()*Math.PI, c=Math.cos(angle),s=Math.sin(angle);
    const reach=rank===1?6:rank===2?3:2;
    for (let a=-reach;a<=reach;a++) for (let b=-reach;b<=reach;b++) {
      if (a*a+b*b>reach*reach+1 || random()<.2) continue;
      const u=x+(a*c-b*s)*.56, v=z+(a*s+b*c)*.56;
      const y=height(u,v);
      const k=terrain.index(u,v);
      if (y<.18 || !bankClear(u,v,.21) || coast[k]<=0 || steepness[k]>.68 || reserved[k] || fields[k] || !landuse.dry(u,v,.21)) continue;
      const h=.21+random()*(rank===1?.58:.19), w=.24+random()*.17;
      const clay=["#be5134","#d97845","#ad4931","#f2ac58","#5f8692"][Math.floor(random()*5)];
      largeBlocks.push([u,y+h/2-.12,v,w,h+.24,.29,-angle,"#fff2cd"]);
      largeRoofs.push([u,y+h,v,w+.06,.17,.36,-angle,clay]);
    }
  }
  // At neighbourhood scale use small clusters for places without published
  // roof groups. The symbols represent a settlement, not household locations.
  for(const [i,[x,z]] of terrain.places.entries()) {
    const site=solmara.gazetteer.features[i].properties;
    if(neighbourhoods.get(site.place_id)>=20) continue;
    const count=Math.max(4,Math.min(32,Math.ceil(Math.sqrt(site.households))));
    const angle=random()*Math.PI,c=Math.cos(angle),s=Math.sin(angle);
    for(let j=0;j<count;j++) {
      const spread=.18*Math.sqrt(j),turn=j*2.4+.22*random();
      const a=spread*Math.cos(turn),b=.56*spread*Math.sin(turn)+.065*Math.sin(a*7);
      const u=x+c*a-s*b,v=z+s*a+c*b;
      if(!bankClear(u,v,.067) || !landuse.dry(u,v,.067) || steepness[terrain.index(u,v)]>.82) continue;
      const y=height(u,v),h=.052+.046*random(),w=.069+.032*random();
      const bearing=-angle+.45*(random()-.5);
      closeBlocks.push([u,y+h/2-.035,v,w,h+.07,.067,bearing,"#ffecca"]);
      closeRoofs.push([u,y+h,v,w+.013,.039,.08,bearing,random()<.7?"#bf532d":"#64818a"]);
    }
  }
  const greens=["#297752","#40884c","#266749","#67a254","#33794a","#1f6448"];
  for (let i=0;i<1950;i++) {
    const a=132*random()-66, b=120*random()-60;
    if (height(a,b)<.28) continue;
    for (let j=0;j<20;j++) {
      const x=a+random()*3.8-1.9,z=b+random()*3.8-1.9,y=height(x,z);
      if (y<.29 || y>7.5 || settlements.some(p=>(p.x-x)**2+(p.z-z)**2<1.6)) continue;
      const k=Math.round((x-coord(0))/terrain.step)+size*Math.round((z-coord(0))/terrain.step);
      if (coast[k]<=0 || fields[k] || reserved[k] || steepness[k]>.9) continue;
      const wet=.5+.5*Math.tanh((x+.45*z-18)/20);
      if (landuse.cover[k]<4 || landuse.cover[k]===6) continue;
      if (random()>(landuse.cover[k]===4?.18:.57+.43*wet)) continue;
      const w=.13+random()*.225,h=w*(1.55+random()*.85);
      const colour=greens[Math.floor(random()*greens.length)];
      trunks.push([x,y+.035,z,.066,h*.69,.066,0,"#674f34"]);
      shadeGround(x,z,.49);
      if (y<1.6 && random()<.72) {
        crowns.push([x,y+h*.60,z,w*.89,w*1.05,w*.89,random()*6,colour]);
      } else {
        trees.push([x,y+h*.63,z,w,h,w,random()*6,colour]);
        if (random()<.58) trees.push([x,y+h*.91,z,w*.74,h*.79,w*.74,random()*6,colour]);
      }
    }
  }
  for (let k=0;k<coast.length;k++) {
    if (coast[k]>0 || coast[k]<-.61 || random()>.1) continue;
    const w=.08+.27*random();
    stones.push([coord(k%size),-.03,coord(Math.floor(k/size)),w,w*.7,w*1.15,random()*4,"#a2a795"]);
  }
  function batch(g,parts) {
    const m = new T.InstancedMesh(g,new T.MeshStandardMaterial({flatShading:true}),parts.length);
    const dummy = new T.Object3D();
    parts.forEach(([x,y,z,w,h,d,r,col],i)=>{
      dummy.position.set(x,y,z);
      dummy.rotation.y=r;
      dummy.scale.set(w,h,d);
      dummy.updateMatrix();
      m.setMatrixAt(i,dummy.matrix);
      m.setColorAt(i,shade.set(col));
    });
    m.castShadow=true;
    m.receiveShadow=true;
    model.add(m);
    return m;
  }
  const woods=[batch(new T.ConeGeometry(.65,1,7),trees),
    batch(new T.DodecahedronGeometry(1),crowns),batch(new T.BoxGeometry(),trunks)];
  batch(new T.DodecahedronGeometry(1),stones);
  const districts=[batch(new T.BoxGeometry(),largeBlocks),
    batch(new T.ConeGeometry(Math.SQRT1_2,1,4).rotateY(Math.PI/4).translate(0,.5,0),largeRoofs)];
  const buildings=[batch(new T.BoxGeometry(),closeBlocks),
    batch(new T.ConeGeometry(Math.SQRT1_2,1,4).rotateY(Math.PI/4).translate(0,.5,0),closeRoofs)];
  const spans=[],posts=[],beacons=[];
  for(const {point:[x,z],angle,kind} of access?.crossings??[]) {
    const foot=kind==="footbridge";
    const y=height(x,z);
    spans.push([x,y+.10,z,foot?.34:.46,.10,foot?.13:.24,angle,foot?"#884734":"#583c30"]);
  }
  for(const {x,z} of towers) {
    const y=height(x,z);
    posts.push([x,y+.84,z,.125,1.8,.125,0,"#253639"]);
    beacons.push([x,y+1.85,z,.39,.39,.39,0,"#ff5721"]);
  }
  const bridges=batch(new T.BoxGeometry(),spans);
  const transmitters=[batch(new T.BoxGeometry(),posts),batch(new T.OctahedronGeometry(),beacons)];
  const natural=tones.array.slice();
  const swatches=["#c5c6b7","#958ba7","#aa7359","#edb451","#287b78"].map(c=>new T.Color(c));
  let layer,rainy,zoomed;
  function show(next,rain,pixels=0) {
    const close=pixels>32;
    if(layer===next && rain===rainy && zoomed===close) return;
    zoomed=close;
    farms.visible=next==="physical";
    for(const m of districts) m.visible=!close;
    for(const m of buildings) m.visible=close;
    layer=next;
    rainy=rain;
    for(const tree of woods) tree.visible=layer==="physical";
    for(const mast of transmitters) mast.visible=layer==="mobile";
    bridges.visible=layer==="transport" || layer==="physical";
    for(const {obj,category,detail,seasonal,local} of ribbons) {
      obj.visible=category==="water" && local!==close?false:seasonal && !rain?false:category==="closure"?rain && layer==="transport":
        category==="ferry"?layer==="transport":
        category==="street"?close && (layer==="physical"||layer==="mobile"):
        category==="road"?(detail?layer==="transport":!close && (layer==="physical"||layer==="mobile")):
        detail===(layer==="drainage");
    }
    tones.array.set(natural);
    if(layer!=="physical") for(let k=0;k<tones.count;k++) {
      const source=k<coast.length?k:shoreCells[k-coast.length];
      if(coast[source]<0) continue;
      shade.fromBufferAttribute(tones,k);
      if(layer==="mobile") shade.lerp(swatches[coverage[source]],.94);
      else shade.lerp(swatches[0],layer==="transport"?.62:.35);
      tones.setXYZ(k,shade.r,shade.g,shade.b);
    }
    tones.needsUpdate=true;
  }
  show("physical",false);
  return {model,project,height,settlements,terrain,show,water:water.uniforms};
};
