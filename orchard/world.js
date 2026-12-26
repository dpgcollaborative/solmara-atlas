globalThis.orchardWorld=function(canvas,data){
  const T=THREE,kit=MarindiKit(T);
  const scene=new T.Scene(),camera=new T.PerspectiveCamera(54,1,.065,20500);
  const mobile=innerWidth<740;
  const renderer=new T.WebGLRenderer({canvas,antialias:true,powerPreference:"high-performance"});
  renderer.shadowMap.enabled=true;
  renderer.shadowMap.type=T.PCFSoftShadowMap;
  renderer.info.autoReset=false;
  const s=orchardRoute(data);
  const houses=orchardHouses(T,kit,data,s.ground);
  const life=orchardLife(T,kit,data,s.ground);
  s.blocks.push(...houses.blocks,...life.blocks);
  const street=orchardStreet(T,kit,data,s);
  const works=orchardPublic(T,kit,data,s,street);
  const gardens=orchardGardens(T,kit,data,s.ground,street.free);
  s.trunks.push(...gardens.trunks);
  const buildings=orchardSurroundings(data,s);
  const town=explorerFrontages(T,{...data,roads:[],journeys:{walk:{points:s.route.points}},buildings},s.ground);
  const secondaries=orchardNeighbours(T,kit,data,s);
  const atmosphere=explorerAtmosphere(T,kit,data,scene);
  const key=new T.DirectionalLight("#ffe3b8",3.3),sky=new T.HemisphereLight("#deefff","#dbb794",1.58);
  key.castShadow=true;
  const shadow=key.shadow;
  shadow.mapSize.setScalar(mobile?1536:3072);
  Object.assign(shadow,{normalBias:.014,bias:-.0001});
  Object.assign(shadow.camera,{left:-24,right:24,top:24,bottom:-24,near:1,far:136});
  shadow.camera.updateProjectionMatrix();
  scene.add(street.group,works.group,secondaries,town,houses.group,gardens.group,life.group,key,key.target,sky);
  scene.fog=new T.FogExp2("#c2d6d9",.009);
  const grain=orchardFinish(T,kit,[street.group,houses.group,town,works.group,secondaries]);
  const film=orchardFilm(T,renderer,scene,camera,street,grain,mobile);
  function resize(){
    camera.aspect=innerWidth/innerHeight;
    camera.updateProjectionMatrix();
    renderer.setPixelRatio(Math.min(1.5,devicePixelRatio));
    renderer.setSize(innerWidth,innerHeight,false);
    film.resize();
  }
  resize();
  function draw(p,t,wet){
    const y=street.floor(p.x,p.z)+p.height;
    camera.position.set(p.x,y,p.z);
    camera.rotation.set(p.pitch,-p.yaw,0,"YXZ");
    if(camera.fov!==p.fov){camera.fov=p.fov;camera.updateProjectionMatrix()}
    const c=key.target.position;
    if(Math.hypot(c.x-p.x,c.z-p.z)>13){
      c.set(p.x+8*Math.sin(p.yaw),0,p.z-8*Math.cos(p.yaw));
      key.position.copy(c).add(new T.Vector3(-29,42,30));
    }
    sky.intensity=wet?1.86:1.55;
    key.intensity=wet?.5:3.3;
    scene.fog.density=wet?.015:.0081;
    gardens.update(t,wet);life.update(t,wet);atmosphere(t,camera,wet);
    renderer.info.reset();
    film.draw(t,wet,s.ground(p.x,p.z));
  }
  return {draw,resize,renderer,s,camera,scene,street,sources:life.sources};
};
