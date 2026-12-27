// The same detailed models and marked clearances inform both drawing and travel.
globalThis.worldOrchard=function(T,kit,orchard){
  const local=orchardRoute(orchard),houses=orchardHouses(T,kit,orchard,local.ground);
  // Keep the through path to Market Square clear at its Orchard end.
  const layout={parking:[-443.5,-160.9],post:[-441.85,-160.7],chatOffset:.63};
  const residents=orchardLife(T,kit,orchard,local.ground,layout);
  local.blocks.push(...houses.blocks,...residents.blocks);
  const street=orchardStreet(T,kit,orchard,local),works=orchardPublic(T,kit,orchard,local,street,layout);
  const gardens=orchardGardens(T,kit,orchard,local.ground,street.free);
  local.trunks.push(...gardens.trunks);
  return {local,houses,residents,street,works,gardens};
};

// The roof under the cursor is resolved using the visible triangle range,
// never by finding the nearest door (which can belong to a neighbour).
globalThis.worldRoofPicker=function(plan,buildings,houses,hall,hospital,land){
  const doors=new Map(),lots=new Map(plan.data.buildings.map(b=>[b.structureId,b]));
  for(const d of plan.doors)if(!doors.has(d.building.structureId)||d.siteId==="MK-001")
    doors.set(d.building.structureId,d);
  const specials=new Map();
  for(const lot of houses.children)specials.set(lot,plan.data.buildings.find(b=>b.label===lot.name));
  specials.set(hall,plan.doors.find(d=>d.siteId==="MK-001")?.building);
  specials.set(hospital,plan.doors.find(d=>d.siteId==="HF-002")?.building);
  return ray=>{
    const targets=[];
    for(const group of [buildings,...specials.keys()])group.traverseVisible(o=>{if(o.isMesh)targets.push(o)});
    const hit=ray.intersectObjects(targets,false)[0];
    if(!hit)return null;
    const behind=ray.far;
    ray.far=hit.distance;
    const hidden=ray.intersectObjects(land.children,false).length>0;
    ray.far=behind;
    if(hidden)return null;
    const owner=hit.object.userData.owners?.find(o=>hit.faceIndex<o.end);
    let b=lots.get(owner?.id);
    for(let n=hit.object;!b&&n;n=n.parent)b=specials.get(n);
    return b?{building:b,door:doors.get(b.structureId)}:null;
  };
};

// The only adapter that knows how to draw the district with Three.js.
globalThis.worldScene=function(canvas,plan,assets=[]){
  const T=THREE,kit=MarindiKit(T),{data,tiles,orchard}=plan;
  const {sin,cos,hypot,abs,min,max}=Math;
  const renderer=new T.WebGLRenderer({canvas,antialias:false,powerPreference:"high-performance"});
  const small=innerWidth<740;
  renderer.info.autoReset=false;
  renderer.shadowMap.enabled=true;
  renderer.shadowMap.type=T.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate=false;
  const scene=new T.Scene(),camera=new T.PerspectiveCamera(54,1,.065,20500);
  const {local,houses,residents,street,works,gardens}=worldOrchard(T,kit,orchard);
  const surface=explorerSurface(T,data),nav=worldMobility(data,surface,local);
  const travel=worldTravel(plan,nav,surface);
  const hospital=data.region&&worldHospital(T,kit,plan,surface);
  if(hospital){
    nav.obstacles.push(...hospital.obstacles);
    travel.stops.hospital={...hospital.stop,minAspect:1.06};
    scene.add(hospital.group);
  }
  const buildings=worldArchitecture(T,kit,data,surface,tiles);
  const mounts=plan.mounts.filter(p=>assets.some(a=>a.model.id===p.id));
  const green=worldLandscape(T,kit,data,surface,tiles,mounts);
  if(data.region)worldSurfaceBatches(T,surface.group);
  nav.obstacles.push(...green.trunks);
  const scenery=globalThis.worldSceneryPack&&worldScenery(T,scene,globalThis.worldSceneryPack);
  const lights=scenery&&worldStreetLighting(scenery.models,green.planting.ground);
  const verge=worldVerges(T,kit,plan,surface,nav,lights);
  nav.obstacles.push(...verge.obstacles);
  scene.add(verge.group);
  const life=explorerLife(T,kit,data,surface,{doors:plan.doors,bridge:data.bridges[0],can:nav.free,obstacles:nav.obstacles});
  const trail=worldDiscovery(plan,nav,travel);
  const marker=worldDiscoveryMarker(T,surface);
  scene.add(marker.group);
  const skyMotion=explorerAtmosphere(T,kit,data,scene);
  const dusk={value:0};
  // Keep the horizon at the national DEM. Only change the light in the air.
  for(const node of scene.children){
    const mat=node.material;
    if(!mat?.isShaderMaterial)continue;
    mat.uniforms.dusk=dusk;
    const gradient=mat.side===T.BackSide?`
      float beam=max(0.,dot(d,normalize(vec3(-.72,.10,-.49))));
      vec3 gold=mix(vec3(.96,.43,.20),vec3(.11,.13,.29),smoothstep(.0,.51,h));
      gold=mix(gold,vec3(.03,.053,.18),smoothstep(.22,.96,h));
      gold=mix(gold,mix(vec3(1.,.51,.27),vec3(.28,.18,.27),smoothstep(.04,.31,h)),clouds*.82);
      gold+=vec3(1.,.49,.145)*(.66*pow(beam,15.)+1.5*pow(beam,360.)+6.*smoothstep(.99984,.9999,beam));
      gl_FragColor.rgb=mix(gl_FragColor.rgb,gold,dusk);`:
      "gl_FragColor.rgb=mix(gl_FragColor.rgb,gl_FragColor.rgb*vec3(.45,.23,.31)+vec3(.075,.034,.057),dusk);";
    mat.fragmentShader="uniform float dusk;\n"+mat.fragmentShader.replace("#include <colorspace_fragment>",gradient+"\n#include <colorspace_fragment>");
  }
  const sun=new T.DirectionalLight("#ffe1b2",3),sky=new T.HemisphereLight("#deefff","#dbb794",1.58);
  sun.castShadow=true;
  const shadow=sun.shadow;
  shadow.mapSize.setScalar(small?1536:3072);
  Object.assign(shadow,{normalBias:.022,bias:-.00012});
  scene.fog=new T.FogExp2("#a9c1c6",.0009);
  scene.add(camera,surface.group,buildings.group,green.group,life.group,sun,sun.target,sky);

  street.group.getObjectByName("soil").visible=false;
  const lane=new T.Group();
  lane.add(street.group,works.group,gardens.group,residents.group);
  scene.add(houses.group,lane);
  const grain=orchardFinish(T,kit,[street.group,houses.group,works.group]);
  const grade=worldFilm(T,renderer,scene,camera,grain,street,small,dusk);
  const car=worldCar(T,kit,!!data.region);
  scene.add(car);
  const carView=globalThis.marindiCarView?.(T,kit,car,nav,surface);
  const planeView=globalThis.marindiPlane?.(T,kit,scene);
  // Optional local model previews share the normal simulation and camera.
  const corridor=data.region&&worldCorridor(T,kit,plan,surface,nav,residents.group);
  const visitors=globalThis.worldVisitors?.({T,car,scene,life,plan,surface,nav,travel,corridor});
  const bars=worldBars(T,kit);
  camera.add(bars);

  const models=new Map();
  const sockets=mounts.map((m,i)=>{
    const {model,variants}=assets.find(a=>a.model.id===m.id),variant=variants[i%variants.length];
    const bay=new T.Group();
    bay.position.set(m.x,surface.ground(m.x,m.z),m.z);
    bay.rotation.y=m.yaw;
    scene.add(bay);
    const levels=["street","district","aerial"].map(lod=>{
      const key=[m.id,variant,lod].join("/");
      if(!models.has(key))models.set(key,model.build(T,kit,{variant,seed:192+i%variants.length,lod}));
      const o=models.get(key).clone();
      bay.add(o);
      return o;
    });
    nav.obstacles.push({x:m.x,z:m.z,radius:1.55});
    return {m,bay,levels};
  });
  for(const {m} of sockets){
    const x=m.x+6.6*sin(m.yaw)+2.25*cos(m.yaw),z=m.z+6.6*cos(m.yaw)-2.25*sin(m.yaw);
    if(![0,.25,.5,.75].every(f=>nav.free(x+(m.x-x)*f,z+(m.z-z)*f,"walk")))continue;
    travel.stops.bay={x,z,mode:"walk",height:1.55,speed:0,fov:49,yaw:Math.atan2(m.x-x,z-m.z),pitch:.045};
    break;
  }
  const reduced=scenery&&matchMedia("(prefers-reduced-motion: reduce)");
  let neighbours,pitches,conversations,vehicles;
  if(scenery){
    const ctx={T,kit,scene,plan,surface,nav,buildings,green,verge,travel,life,models:scenery.models,place:scenery.place};
    scenery.stats.roadDetail=worldRoadDetail(ctx).stats;
    scenery.stats.streets=worldStreets(ctx).stats;
    scenery.stats.groves=worldGroves(ctx).stats;
    scenery.stats.homes=worldHomes(ctx).stats;
    neighbours=worldNeighbours(ctx);
    pitches=worldPitches(ctx);
    scenery.stats.neighbours=neighbours.stats;
    scenery.stats.pitches=pitches.stats;
    scenery.stats.yards=worldYards(ctx).stats;
    conversations=neighbours.routes.filter(r=>r.chat).map(({x,z})=>({x,z}));
    if(pitches.stats.stands)conversations.push(pitches.source);
    vehicles=[...life.group.getObjectByName("Road traffic").children,...corridor?.group.children||[]]
      .filter(o=>o.name==="van");
  }
  const steps=data.region&&worldThresholds(T,kit,plan,surface,nav,buildings.group.userData.entrances);
  if(corridor)scene.add(corridor.group,steps.group);
  function resize(quality=1){
    const w=canvas.clientWidth,h=canvas.clientHeight;
    camera.aspect=w/h;
    renderer.setPixelRatio(quality*min(1.6,devicePixelRatio,1920/max(w,h)));
    renderer.setSize(w,h,false);
    grade.resize();
  }
  let lightState="",lastShadow=-1,carShadow=false;
  function illuminate(p,t,weather){
    const wet=weather==="rain",late=weather==="sunset",high=p.mode==="fly"&&p.height>55;
    const r=high?min(645,max(210,Math.round(p.height/60)*205)):p.mode==="fly"?105:lane.visible?35:53;
    const px=p.x+r*(high?.77:.32)*sin(p.yaw),pz=p.z-r*(high?.77:.32)*cos(p.yaw);
    const target=sun.target.position,state=weather+r;
    if(lightState!==state||hypot(target.x-px,target.z-pz)>r*.27||(!high&&t-lastShadow>.27)){
      lastShadow=t;lightState=state;
      const py=data.region?surface.ground(px,pz):0;
      target.set(px,py,pz);
      if(late)sun.position.set(px-1.42*r,py+.49*r,pz-.96*r);
      else sun.position.set(px-r*.92,py+r*1.35,pz+r*.85);
      Object.assign(shadow.camera,{left:-r,right:r,top:r,bottom:-r,near:1,far:r*4});
      shadow.camera.updateProjectionMatrix();
      renderer.shadowMap.needsUpdate=true;
    }
    sky.color.set(late?"#a8b9ed":"#deefff");
    sky.groundColor.set(late?"#ffa579":"#dbb794");
    sun.color.set(late?"#ffae63":"#ffe1b9");
    sun.intensity=wet?.62:late?3.05:2.96;
    sky.intensity=wet?1.84:late?.96:1.46;
    scene.fog.color.set(wet?"#a4b7c1":late?"#c5897b":"#b3cbd2");
    scene.fog.density=wet?.00265:late?.00156:high?.00098:.00121;
    dusk.value=late?1:0;
    buildings.setDusk(dusk.value);
    skyMotion(t,camera,wet);
  }
  function draw(p,t,weather,goal,manual=true){
    p=visitors?.frame(p,t,manual)??p;
    marker.update(goal,p,t);
    const {x,z,mode,height,yaw}=p,fly=mode==="fly",drive=mode==="drive",bike=mode==="bike",wet=weather==="rain";
    const dx=sin(yaw),dz=-cos(yaw),d=hypot(x+450,z+164);
    const y=surface.ground(x,z);
    lane.visible=d<119&&height<64;
    let eye=mode==="walk"?(lane.visible?street.floor(x,z):steps?.height(x,z)??y):y;
    if(lane.visible){residents.update(t,wet);gardens.update(t,wet)}
    if(mode==="walk"&&p.speed)eye+=.018*sin(t*9);
    camera.position.set(x,eye+(drive?3.21:height),z);
    if(drive){
      let reach=7.65;
      for(let f=1;f<reach;f+=.62){
        if(!nav.free(x-f*dx,z-f*dz,"walk")&&!surface.water(x-f*dx,z-f*dz)){reach=max(2.6,f-.4);break}
      }
      camera.position.x-=dx*reach;
      camera.position.z-=dz*reach;
    }
    camera.rotation.set(p.pitch,-yaw,0,"YXZ");
    camera.fov=min(97,p.fov+max(0,1-camera.aspect)*37);
    if(p.minAspect)camera.fov=max(camera.fov,min(97,360/Math.PI*Math.atan(Math.tan(p.fov*Math.PI/360)*p.minAspect/camera.aspect)));
    camera.near=fly?max(.065,height*.006):.065;
    planeView?.(p,camera,t);
    camera.updateProjectionMatrix();
    car.visible=drive;
    bars.visible=bike;
    if(bike){
      const size=Math.tan(camera.fov*Math.PI/360);
      bars.position.set(0,-size*(.72+.57*(p.dismount??0))+.003*sin(t*7)*min(abs(p.speed),1),-.87);
      bars.rotation.z=.008*sin(t*3);
      bars.scale.setScalar(min(.97,camera.aspect)*size*1.55);
    }
    if(drive){
      car.position.set(x,y+(data.region ? .031 : .046),z);
      const slope=surface.ground(x+dx,z+dz)-surface.ground(x-dx,z-dz);
      const fall=data.region?surface.ground(x+dz,z-dx)-surface.ground(x-dz,z+dx):0;
      car.rotation.set(-Math.atan(slope*.5),Math.PI-yaw,Math.atan(fall*.5),"YXZ");
      carView?.(p,camera,t);
    }
    // The moving vehicle shares the near shadow pass. Refresh once when
    // changing modes to avoid leaving a parked silhouette on the road.
    if(data.region&&(drive||carShadow))renderer.shadowMap.needsUpdate=true;
    carShadow=drive;
    surface.update(t);
    hospital?.update(x,z,height,t,wet);
    corridor?.update(t,p,wet);
    steps?.update(x,z,height);
    const pending=buildings.stats.pending;
    buildings.update(x,z,height);
    if(pending&&!buildings.stats.pending)renderer.shadowMap.needsUpdate=true;
    green.update(x,z,height,t,wet);
    verge.update(x,z,height,t,weather==="sunset"?1:0);
    for(const {m,bay,levels} of sockets){
      const dist=hypot(x-m.x,z-m.z,height);
      bay.visible=dist<285;
      if(bay.visible)levels.forEach((v,i)=>{v.visible=i===(dist<26?0:dist<110?1:2)});
    }
    life.update(t,p);
    visitors?.update(p,t);
    neighbours?.update(p,t,wet);
    pitches?.update(p,t,wet);
    scenery?.update(p,t,camera,wet,reduced.matches);
    illuminate(p,t,weather);
    renderer.info.reset();
    grade.draw(t,wet,lane.visible&&wet,local.ground(x,z));
  }
  function sources(p,seconds,wet){
    if(seconds!==undefined)residents.update(seconds,wet);
    const src=residents.sources();
    if(scenery)Object.assign(src,{conversations,vehicles});
    if(hypot(p.x,p.z)<55){
      src.family={x:1.3,z:-9.2};
      src.neighbours={x:4,z:23.1};
    }
    if(p.mode==="drive")src.motor={x:p.x,z:p.z,speed:abs(p.speed)*.5};
    return src;
  }
  const select=data.region&&worldRoofPicker(plan,buildings.group,houses.group,
    life.group.getObjectByName("Marindi Market Hall"),hospital.group,surface.group);
  function pick(clientX,clientY){
    if(!select)return null;
    const rect=canvas.getBoundingClientRect(),ray=new T.Raycaster();
    ray.setFromCamera({x:2*(clientX-rect.left)/rect.width-1,y:1-2*(clientY-rect.top)/rect.height},camera);
    ray.far=1550;
    return select(ray);
  }
  return {draw,resize,nav,travel,trail,sources,local,renderer,pick,scenery:scenery?.stats,stats:buildings.stats,bays:sockets.length};
};

function worldCar(T,kit,movingShadow=false){
  const paint="#cf4825",model=globalThis.marindiCarBody?marindiCarBody(T,kit,paint):MarindiVehicle(kit,{kind:"car",paint});
  const trim=new T.Group(),lens=new T.Group(),dark="#302f2b",chrome="#b9bdba";
  const box=(...args)=>kit.box(trim,...args);
  const lamp=new T.MeshBasicMaterial({color:"#ff5132"});
  for(const s of [-1,1]){
    box(dark,.576*s,.74,-2.16,.362,.191,.038);
    box("#fdce6d",.697*s,.743,-2.183,.08,.134,.015);
    box("#ffeccf",.461*s,.743,-2.183,.09,.134,.015);
    kit.box(lens,lamp,.58*s,.743,-2.186,.127,.134,.014);
    box(dark,s*.622,1.714,-.21,.044,.061,1.52);
    box(chrome,s*.622,1.75,-.21,.046,.023,1.56);
    for(const z of [-.78,.36])box(dark,s*.622,1.68,z,.077,.124,.12);
    box(dark,s*.934,1.12,.86,.18,.04,.05);
    kit.sphere(trim,paint,s*1.013,1.15,.88,.084,.085,.162);
    box(dark,s*.741,.449,-2.103,.091,.149,.22);
    kit.beam(trim,dark,[s*.684,1.013,-1.61],[s*.55,1.578,-1.104],.039);
  }
  box(chrome,0,1.03,-1.595,1.4,.039,.037);
  box(dark,0,.961,-2.127,1.5,.024,.044);
  box(dark,0,.697,-2.145,.553,.226,.026);
  box(chrome,0,.867,-2.157,.19,.04,.044);
  box(dark,0,.427,-2.118,1.69,.048,.095);
  box("#efe1ba",0,1.682,-.23,1.25,.011,1.46);
  for(let i=0;i<6;i++)box("#40555a",0,1.08+i*.083,-1.55+i*.075,1.08,.009,.009);
  kit.sign(trim,"M  0516",0,.698,-2.163,.495,.17,{bg:"#fff0b6",ink:"#202921",font:"bold 70px sans-serif"}).rotation.y=Math.PI;
  lens.name="Tail lights";
  model.add(kit.finish(trim),lens);
  model.traverse(o=>{if(o.isMesh)o.castShadow=movingShadow&&!o.material.transparent});
  return model;
}

function worldBars(T,kit){
  const group=new T.Group();
  const tube=(points,r,c)=>{
    const curve=new T.CatmullRomCurve3(points.map(p=>new T.Vector3(...p)));
    kit.mesh(group,c,new T.TubeGeometry(curve,24,r,9));
  };
  const steel=new T.MeshStandardMaterial({color:"#bec9bf",roughness:.27,metalness:.37});
  for(const s of [-1,1]){
    tube([[0,0,0],[.12*s,.02,0],[.19*s,.055,.025],[.32*s,.05,.077]],.013,steel);
    tube([[.194*s,.055,.024],[.27*s,.052,.054],[.324*s,.05,.079]],.021,"#412d22");
    tube([[.18*s,.03,.02],[.13*s,-.053,-.14],[-.016*s,-.121,-.16],[0,-.32,-.1]],.0033,"#252926");
    kit.beam(group,"#363937",[.176*s,.055,.014],[.31*s,.048,-.006],.012);
    for(let i=0;i<2;i++){
      const a=.196+.118*i;
      tube([[a*s,.054-i*.004,.025+i*.051],[(a+.008)*s,.054-i*.004,.029+i*.051]],.0225,"#c18a48");
    }
  }
  kit.cylinder(group,"#176762",0,-.117,.035,.026,.026,.24,16);
  kit.box(group,"#223b3b",0,-.007,.014,.067,.039,.096);
  kit.cylinder(group,steel,0,.016,.018,.018,.018,.011,16);
  kit.sphere(group,"#efb044",-.15,.088,.016,.035,.032,.035,16);
  kit.box(group,"#382f26",-.163,.065,.044,.036,.009,.025);
  const o=kit.finish(group);
  o.traverse(v=>{v.castShadow=v.receiveShadow=false});
  return o;
}
