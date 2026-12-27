// Orthographic tabletop viewer shared by the country and its story layers.
globalThis.miniatureView = function (canvas, landscape, country, frame, onChange) {
  const T=globalThis.THREE;
  const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true});
  const backdrop=landscape.getContext("2d",{alpha:false});
  renderer.setPixelRatio(Math.min(2,window.devicePixelRatio));
  renderer.shadowMap.enabled=true;
  renderer.shadowMap.type=T.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate=false;
  const scene=new T.Scene(), base=new T.Scene(), camera=new T.OrthographicCamera(-1,1,1,-1,.1,850);
  base.add(country.model);
  const ambient=new T.HemisphereLight(0xfffcf0,0xb7d2ef,1.53);
  const sun=new T.DirectionalLight(0xffedd3,2.5);
  sun.castShadow=true;
  sun.shadow.mapSize.set(2048,2048);
  sun.shadow.normalBias=.035;
  sun.shadow.bias=-.00015;
  base.add(ambient,sun,sun.target);
  scene.add(new T.HemisphereLight(0xfffcf0,0xb7d2ef,2.1));
  const key=new T.DirectionalLight(0xffead1,2.25);
  key.position.set(-20,75,60);
  scene.add(key);
  const focus=new T.Vector3(), right=new T.Vector3(), forward=new T.Vector3();
  let width, height, pitch, yaw, scale, zoom, preset, shiftX, shiftY;
  const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
  function paint() {
    renderer.render(scene,camera);
  }
  // Keep the 3D terrain behind the route ink. Playback only needs to draw
  // the travellers above it until the season or camera changes.
  function drawLandscape() {
    renderer.render(base,camera);
    backdrop.drawImage(canvas,0,0);
  }
  function screen(x,y,z) {
    const p=new T.Vector3(x,y,z).project(camera);
    return [(p.x+1)*width/2,(1-p.y)*height/2];
  }
  function update() {
    const d=240;
    right.set(Math.cos(yaw),0,-Math.sin(yaw));
    forward.set(Math.sin(yaw),0,Math.cos(yaw));
    camera.position.copy(focus).addScaledVector(forward,d*Math.cos(pitch));
    camera.position.y+=d*Math.sin(pitch);
    camera.lookAt(focus);
    const pixels=scale*zoom;
    camera.left=(-width/2-shiftX)/pixels;
    camera.right=(width/2-shiftX)/pixels;
    camera.top=(height/2+shiftY)/pixels;
    camera.bottom=(-height/2+shiftY)/pixels;
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();
    if (sun.target.position.distanceTo(focus)>6) shadows();
    onChange({width,height,yaw,pitch,pixels,preset});
    drawLandscape();
    paint();
  }
  function shadows() {
    const range=preset==="country"?105:50;
    sun.target.position.copy(focus);
    sun.position.copy(focus).add(new T.Vector3(-91,105,104));
    Object.assign(sun.shadow.camera,{left:-range,right:range,top:range,bottom:-range,near:1,far:340});
    sun.shadow.camera.updateProjectionMatrix();
    renderer.shadowMap.needsUpdate=true;
  }
  function reset(view=preset) {
    preset=view;
    width=canvas.clientWidth;
    height=canvas.clientHeight;
    renderer.setSize(width,height,false);
    landscape.width=canvas.width;
    landscape.height=canvas.height;
    const pose=frame(preset,width,height);
    ({yaw,pitch,shiftX,shiftY,scale}=pose);
    focus.set(...pose.target);
    zoom=1;
    shadows();
    update();
  }
  function rain(value) {
    country.water.rain.value=+value;
    ambient.color.set(value?0xe5edff:0xfffcf0);
    ambient.intensity=value?1.98:1.53;
    sun.intensity=value?1.05:2.5;
    sun.color.set(value?0xd4e5ff:0xffedd3);
    drawLandscape();
  }
  function setCountry(next) {
    base.remove(country.model);
    next.water.rain.value=country.water.rain.value;
    country=next;
    base.add(country.model);
    shadows();
    update();
  }
  function magnify(ratio) {
    zoom=clamp(zoom*ratio,.45,6);
    update();
  }
  function rotate(dx,dy) {
    yaw+=dx;
    pitch=clamp(pitch+dy,.25,1.49);
    update();
  }
  function pan(dx,dy) {
    focus.addScaledVector(right,-dx/(scale*zoom));
    focus.addScaledVector(forward,-dy/(scale*zoom*Math.sin(pitch)));
    focus.x=clamp(focus.x,-70,70);
    focus.z=clamp(focus.z,-70,70);
    update();
  }
  const pointers=new Map();
  canvas.addEventListener("pointerdown",e=>{
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId,e);
  });
  canvas.addEventListener("lostpointercapture",e=>pointers.delete(e.pointerId));
  canvas.addEventListener("contextmenu",e=>e.preventDefault());
  canvas.addEventListener("pointermove",e=>{
    const old=pointers.get(e.pointerId);
    if (!old) return;
    pointers.set(e.pointerId,e);
    const dx=e.clientX-old.clientX, dy=e.clientY-old.clientY;
    if (pointers.size===2) {
      const other=[...pointers.values()].find(p=>p!==e);
      const distance=p=>Math.max(1,Math.hypot(p.clientX-other.clientX,p.clientY-other.clientY));
      magnify(distance(e)/distance(old));
      pan(dx/2,dy/2);
    } else if (e.shiftKey || e.buttons===2) pan(dx,dy);
    else rotate(-dx*.005,dy*.005);
  });
  canvas.addEventListener("wheel",e=>{
    e.preventDefault();
    magnify(Math.exp(-clamp(e.deltaY,-150,150)*.002));
  },{passive:false});
  canvas.addEventListener("keydown",e=>{
    const [dx,dy]=({ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]})[e.key]||[];
    if (dx===undefined) return;
    e.preventDefault();
    if (e.shiftKey) pan(dx*45,dy*45);
    else rotate(dx*.15,dy*.1);
  });
  window.addEventListener("resize",()=>reset());
  return {scene,screen,reset,paint,magnify,rain,rotate,setCountry};
};
