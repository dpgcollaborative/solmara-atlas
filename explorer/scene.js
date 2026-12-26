globalThis.explorerScene=function(canvas,data) {
  const T=THREE,kit=MarindiKit(T);
  const renderer=new T.WebGLRenderer({canvas,antialias:true,powerPreference:"high-performance"});
  renderer.shadowMap.enabled=true;
  renderer.shadowMap.type=T.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate=false;
  const scene=new T.Scene(),camera=new T.PerspectiveCamera(54,1,.05,20500);
  const surface=explorerSurface(T,data);
  const district=explorerFrontages(T,data,surface.ground);
  const nav=explorerNavigation(data,surface,explorerFootprintVisible);
  const planted=explorerGroves(T,kit,data,surface,nav);
  nav.obstacles.push(...planted.userData.trunks,...district.userData.poles);
  const life=explorerLife(T,kit,data,surface,nav);
  const atmosphere=explorerAtmosphere(T,kit,data,scene);
  const sun=new T.DirectionalLight("#ffe5c5",2.63),sky=new T.HemisphereLight("#e3f3ff","#ebba9e",1.33);
  const fill=new T.DirectionalLight("#c0deff",.52);
  fill.position.set(-7,8,-4);
  sun.castShadow=true;
  const shadow=sun.shadow;
  const size=innerWidth<750?1536:3072;
  shadow.mapSize.set(size,size);
  Object.assign(shadow,{normalBias:.032,bias:-.00016});
  const car=MarindiVehicle(kit,{kind:"car",paint:"#dd532c"});
  car.traverse(o=>{o.castShadow=false;});
  const barriers=new T.Group();
  const b=nav.bridge;
  for(const sign of [-1,1]){
    const rail=new T.Group();
    const x=b.x+sign*Math.sin(b.yaw)*24,z=b.z+sign*Math.cos(b.yaw)*24;
    rail.position.set(x,surface.ground(x,z),z);
    rail.rotation.y=b.yaw;
    for(const k of [-1,1]){
      kit.box(rail,"#363936",k*3,.5,0,.18,1,.16);
      kit.box(rail,"#363936",k*3,.12,0,.32,.24,1.3);
      kit.sphere(rail,"#ffab2b",k*3,1.29,0,.113,.146,.113);
    }
    for(let i=-8;i<=8;i++)kit.box(rail,i%2?"#fbecc7":"#cd4022",i*.56,.9,0,.56,.42,.18);
    barriers.add(kit.finish(rail));
  }
  scene.add(surface.group,district,planted,life.group,sun,sun.target,sky,fill,car,barriers);
  scene.fog=new T.FogExp2("#c2d8e2",.00066);
  const focus=new T.Vector3(),cam=new T.Vector3(),ray=new T.Raycaster();
  let shadowRange=0;
  function light(p,t){
    const high=p.mode==="fly" && p.height>64;
    const r=high?Math.max(180,Math.round(p.height/60)*125):65;
    const px=cam.x+r*.44*Math.sin(p.yaw),pz=cam.z-r*.44*Math.cos(p.yaw);
    const was=sun.target.position;
    if(r!==shadowRange || Math.hypot(was.x-px,was.z-pz)>r*.45){
      shadowRange=r;
      sun.position.set(px+r*.92,r*1.52,pz+r*.64);
      sun.target.position.set(px,0,pz);
      Object.assign(shadow.camera,{left:-r,right:r,top:r,bottom:-r,near:1,far:r*4});
      shadow.camera.updateProjectionMatrix();
      renderer.shadowMap.needsUpdate=true;
    }
    sun.intensity=p.wet?.63:2.86;
    sky.intensity=p.wet?1.54:1.28;
    scene.fog.color.set(p.wet?"#a8b9c3":"#99b6bb");
    scene.fog.density=p.wet?.00133:high?.00049:.0008;
    atmosphere(t,camera,p.wet);
  }
  const sphere=new T.Scene();
  const inside=new T.Mesh(new T.SphereGeometry(30,96,60).scale(-1,1,1),
    new T.MeshBasicMaterial({color:0xffffff}));
  inside.rotation.y=-Math.PI/2;
  sphere.add(inside);
  const views=new Map();
  function photo(key) {
    if(!views.has(key)){
      const img=document.getElementById("photo-"+key);
      if(!img.naturalWidth)throw Error("Could not load panorama "+key);
      const texture=new T.Texture(img);
      texture.colorSpace=T.SRGBColorSpace;
      texture.magFilter=T.LinearFilter;
      texture.needsUpdate=true;
      views.set(key,texture);
    }
    inside.material.map=views.get(key);
    inside.material.needsUpdate=true;
  }
  function resize(){
    const w=canvas.clientWidth,h=canvas.clientHeight;
    camera.aspect=w/h;
    renderer.setPixelRatio(Math.min(1.55,devicePixelRatio,1800/Math.max(w,h)));
    renderer.setSize(w,h,false);
  }
  function draw(t,p) {
    const wide=camera.aspect>1;
    const pano=p.mode==="pano",fly=p.mode==="fly",drive=p.mode==="drive";
    const yaw=pano?p.yaw-p.viewBase:p.yaw+(drive?p.look:0);
    const dx=Math.sin(yaw),dz=-Math.cos(yaw);
    const height=surface.ground(p.x,p.z);
    const bounce=p.mode==="walk" && p.speed?.024*Math.sin(t*9):0;
    cam.set(p.x,height+(fly?p.height:drive?3.26:1.65+bounce),p.z);
    if(drive)cam.addScaledVector(focus.set(dx,0,dz),-7.9);
    const fov=pano?p.fov:fly?60:drive?62:p.stall?49:62;
    camera.fov=p.frameFov??Math.min(103,fov+(wide?0:19)+(pano||fly?0:p.fov-66));
    camera.near=fly?Math.max(.06,p.height*.008):.055;
    camera.position.copy(cam);
    camera.rotation.set(p.pitch,-yaw,0,"YXZ");
    camera.updateProjectionMatrix();
    if(pano){
      if(canvas.dataset.view!==p.view){
        photo(p.view);
        canvas.dataset.view=p.view;
      }
      camera.position.set(0,0,0);
      renderer.render(sphere,camera);
      return;
    }
    delete canvas.dataset.view;
    barriers.visible=p.closed;
    car.visible=drive;
    if(drive){
      car.position.set(p.x,height+.046,p.z);
      const u=Math.sin(p.yaw),v=-Math.cos(p.yaw);
      const grade=surface.ground(p.x+u,p.z+v)-surface.ground(p.x-u,p.z-v);
      car.rotation.set(-Math.atan(grade*.5),Math.PI-p.yaw,0,"YXZ");
    }
    surface.update(t);
    planted.userData.setDetail(p.x,p.z,fly?p.height:0);
    life.update(t,p);
    light(p,t);
    renderer.render(scene,camera);
  }
  function pick(clientX,clientY){
    ray.setFromCamera({x:2*clientX/canvas.clientWidth-1,y:1-2*clientY/canvas.clientHeight},camera);
    const [hit]=ray.intersectObjects([district,surface.group,life.group]);
    if(!hit)return;
    const {x,z}=hit.point;
    return nav.pick(x,z)||nav.doors.find(d=>Math.hypot(x-d.x,z-d.z)<4);
  }
  return {draw,resize,nav,pick,surface,entrances:district.userData.entrances,stats:renderer.info.render};
};
