globalThis.MarindiScene=function(canvas) {
  const T=THREE;
  const renderer=new T.WebGLRenderer({canvas,antialias:true,powerPreference:"high-performance"});
  renderer.setPixelRatio(Math.min(1.7,devicePixelRatio));
  renderer.shadowMap.enabled=true;
  renderer.shadowMap.type=T.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate=false;
  renderer.shadowMap.needsUpdate=true;
  const scene=new T.Scene(),camera=new T.PerspectiveCamera(48,1,.05,30000);
  const kit=MarindiKit(T),flight=MarindiFlight();
  const valley=MarindiGeography(solmaraCountry,solmara,solmaraHeights,solmaraDetails);
  const {smoothstep,clamp}=T.MathUtils;
  scene.background=new T.Color("#ffdfbc");
  scene.fog=new T.FogExp2("#f6e1bb",.000063);
  const sun=new T.DirectionalLight("#ffe3c3",2.8);
  const skyLight=new T.HemisphereLight("#fff8ef","#e9ae98",1.27);
  const fill=new T.DirectionalLight("#bbdeff",.7);
  fill.position.set(-7,8,-3);
  sun.position.set(65,100,50);
  sun.castShadow=true;
  const mapSize=innerWidth>860?3072:2048;
  sun.shadow.mapSize.set(mapSize,mapSize);
  sun.shadow.normalBias=.013;
  sun.shadow.bias=-.00008;
  Object.assign(sun.shadow.camera,{left:-58,right:58,top:58,bottom:-58,near:18,far:220});
  sun.shadow.camera.updateProjectionMatrix();
  scene.add(sun,skyLight,fill);
  const world=MarindiLandscape(kit,valley);
  scene.add(world.group);
  const square=MarindiSquare(kit);
  scene.add(square.group);
  const hall=MarindiHall(kit);
  scene.add(hall);
  const booth=new T.Group();
  booth.position.set(0,.026,-10);
  const hero=MarindiPerson(kit,{hero:true});
  booth.add(MarindiStall(kit),hero.group);
  const key=new T.SpotLight("#ffefd9",32,10,.78,.9);
  key.position.set(1.9,3.8,3.2);
  key.target.position.set(0,1.3,0);
  booth.add(key,key.target);
  const lamps=[];
  for(const z of [-8,0,9,16]){
    const lamp=new T.PointLight("#ffddae",16,12);
    lamp.position.set(0,4,z);
    lamps.push(lamp);
    scene.add(lamp);
  }
  scene.add(booth);
  const people=new T.Group(),crowd=[];
  const rng=kit.random(334);
  const shade=new T.MeshBasicMaterial({transparent:true,opacity:.18,color:0x502400,depthWrite:false});
  const ellipse=new T.CircleGeometry(1,16).rotateX(-Math.PI/2);
  function person(x,z,rotation,walk=false,vendor=false) {
    const actor=MarindiPerson(kit,{seed:crowd.length+1,walk,vendor});
    actor.group.position.set(x,.03,z);
    actor.group.rotation.y=rotation;
    actor.group.traverse(m=>{if(m.isMesh)m.castShadow=false;});
    const shadow=new T.Mesh(ellipse,shade);
    shadow.scale.set(.34,1,.25);
    actor.group.add(shadow);
    people.add(actor.group);
    crowd.push({...actor,x,z,walk});
  }
  for(const side of [-1,1]) {
    for(const z of [-14.5,-8.7,-2.9,2.9,8.7,14.5]){
      person(side*6.65,z+.9*rng(),-side*1.52,false,true);
      if(z!==-8.7)person(side*(3.68+rng()*.52),z+1.6*rng(),side*(1.22+rng()*.97));
    }
    for (const z of [21.4,22.7,27,34,37,42]) person(side*(4.4+rng()*1.97),z,rng()*Math.PI*2);
  }
  for(const [x,z,r] of [[-9.36,21.5,1.58],[-10.8,28.5,1.33],[10.23,24.5,-1.62],[14.27,40,-1.5]])
    person(x,z,r,false,true);
  person(-8.14,27.7,-1.24);
  person(7.6,25.4,1.7);
  person(-5.4,35,-1.94);
  person(-2.2,0,0,true);
  person(2.35,0,Math.PI,true);
  scene.add(people);
  const look=new T.Vector3(), move=new T.Vector3();
  const offset=new T.Vector3(), angle=new T.Euler(0,0,0,"YXZ");
  let zoom=1, yaw=0, pitch=0, shadowReady=false;
  function reset(){
    offset.set(0,0,0);zoom=1;yaw=0;pitch=0;
  }
  function pan(dx,dy) {
    yaw-=dx*.004;
    pitch=clamp(pitch-dy*.004,-1.2,1.3);
  }
  function step(x,z) {
    const distance=Math.min(180,Math.max(1.25,camera.position.y*.18));
    move.set(x,0,z).applyQuaternion(camera.quaternion);
    move.y=0;
    offset.addScaledVector(move.normalize(),distance);
  }
  function draw(t) {
    const {eye,look:target,fov,chapter}=flight.at(t,camera.aspect);
    camera.position.fromArray(eye).add(offset);
    const v=camera.position;
    v.y=Math.max(v.y,valley.ground(v.x,v.z)+1.4);
    camera.lookAt(look.fromArray(target).add(offset));
    angle.set(pitch,yaw,0);
    camera.quaternion.multiply(new T.Quaternion().setFromEuler(angle));
    camera.near=clamp(v.y*.011,.035,25);
    camera.far=v.y>100?52000:16000;
    camera.fov=clamp(fov*zoom,24,94);
    camera.updateProjectionMatrix();
    const distance=v.length();
    scene.fog.density=.000091+.00125*(1-smoothstep(distance,20,470));
    scene.fog.color.set("#bcd3de").lerp(new T.Color("#f7e1c4"),smoothstep(distance,180,1850));
    const inside=1-smoothstep(distance,10,26);
    skyLight.intensity=1.27+.33*inside;
    world.update(t,v);
    square.group.visible=distance<5400;
    booth.visible=distance<1500;
    people.visible=distance<430;
    // The opening shot culls the small props. Bake their shadows once they
    // first enter range, even if the viewer skips straight to the stall.
    if(booth.visible && !shadowReady){
      renderer.shadowMap.needsUpdate=true;
      shadowReady=true;
    }
    for(const lamp of lamps)lamp.intensity=16*(1-smoothstep(distance,38,100));
    if(people.visible) {
      for(const actor of crowd){
        if(actor.walk) actor.group.position.z=actor.x<0?(t*1.03-23):(42-t*.85);
        actor.update(t);
      }
    }
    const greeting=smoothstep(t,38.1,39.3)*(1-smoothstep(t,41.25,42.85));
    hero.update(t,greeting);
    renderer.render(scene,camera);
    return chapter;
  }
  function resize(){
    camera.aspect=canvas.clientWidth/canvas.clientHeight;
    renderer.setSize(canvas.clientWidth,canvas.clientHeight,false);
  }
  // Keep the clickable basket in the same coordinate system as the prop.
  const ray=new T.Raycaster();
  const basket=new T.Box3(new T.Vector3(-1.22,.84,.42),new T.Vector3(-.37,1.37,1.22));
  function overBeans(x,y) {
    if(camera.position.distanceTo(booth.position)>10)return false;
    ray.setFromCamera({x:2*x/canvas.clientWidth-1,y:1-2*y/canvas.clientHeight},camera);
    ray.ray.origin.sub(booth.position);
    return ray.ray.intersectsBox(basket);
  }
  return {draw,resize,flight,valley,reset,pan,step,overBeans,zoom(d){zoom=clamp(zoom*Math.exp(d*.001),.55,1.55)}};
};
