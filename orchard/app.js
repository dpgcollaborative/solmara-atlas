function openOrchard(){
  const $=id=>document.getElementById(id);
  const canvas=$("world"),data=orchardDistrict;
  const world=orchardWorld(canvas,data),{s}=world;
  const map=orchardMap(s,world.street,data),walk=orchardWalk(s);
  const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
  const keys=new Set(),pointers=new Map();
  const p=walk.spot(0,world.camera.aspect<1.2);
  const reduced=matchMedia("(prefers-reduced-motion: reduce)").matches;
  let wet=false,audible=false,cinema=false,guide=false,playing=false,progress=0,pace=1,time=0;
  let timer,nextMap=0,stop=0,changed=true;
  const note=message=>{
    clearTimeout(timer);
    $("status").textContent=message;
    $("status").hidden=false;
    timer=setTimeout(()=>$("status").hidden=true,2200);
  };
  function select(index){
    stop=index;
    $("label").textContent=s.stops[stop].label;
    $("count").textContent="0"+(stop+1)+" / 0"+s.stops.length;
  }
  function position(){
    const m=guide?progress:s.route.nearest(p.x,p.z).along;
    select(s.stops.reduce((a,b,i)=>Math.abs(m-b.metres)<Math.abs(m-s.stops[a].metres)?i:a,0));
    nextMap=0;
  }
  function playback(active,run=false){
    guide=active;playing=run;
    $("transport").hidden=!guide;
    document.body.classList.toggle("guiding",guide);
    $("tour").classList.toggle("active",guide);
    $("play").setAttribute("aria-pressed",playing);
    $("play").title=playing?"Pause":guide?progress>=200?"Replay walk":"Continue walking":"Start the guided walk";
    $("play").setAttribute("aria-label",$("play").title);
    changed=true;
  }
  function seek(m){
    progress=clamp(m,0,200);
    $("progress").value=progress;
    $("dist").textContent=Math.floor(progress)+" / 200 m";
    Object.assign(p,walk.pose(progress));
    position();
    changed=true;
  }
  function play(){
    if(!guide||progress>=200){
      time=0;
      seek(0);
    }
    playback(true,!playing);
  }
  function visit(index){
    playback(false);keys.clear();
    const i=(index+s.stops.length)%s.stops.length;
    progress=s.stops[i].metres;
    $("progress").value=progress;
    Object.assign(p,walk.spot(i,world.camera.aspect<1.2));
    if(i===0)time=0;
    select(i);nextMap=0;
  }
  $("play").onclick=play;
  $("home").onclick=()=>visit(0);
  $("previous").onclick=()=>visit(stop-1);
  $("next").onclick=()=>visit(stop+1);
  $("progress").oninput=e=>{playback(true,false);seek(Number(e.target.value))};
  $("pace").onclick=()=>{
    pace=pace===4?1:pace*2;
    $("pace").textContent=pace+"×";
  };
  $("end").onclick=()=>playback(false);
  let context,ready,streetSound,revision=0;
  async function sounds(){
    const request=++revision;
    const next=wet?$("shower"):$("day"),other=wet?$("day"):$("shower");
    other.pause();
    $("sound").setAttribute("aria-pressed",audible);
    if(!audible||document.hidden){
      next.pause();
      streetSound=null;
      if(context)await context.suspend();
      return;
    }
    try{
      // Start both clocks inside the gesture. Changing weather keeps the
      // current conversations and scooter running without restarting them.
      context??=new AudioContext();
      ready??=orchardSound(context);
      const [stage]=await Promise.all([ready,context.resume(),next.play()]);
      if(request===revision){
        streetSound=stage;
        changed=true;
      }
    }catch(error){
      if(request!==revision)return;
      audible=false;
      streetSound=ready=null;
      if(context)context.close();
      context=null;
      next.pause();
      $("sound").setAttribute("aria-pressed","false");
      note("The browser could not play street sounds.");
    }
  }
  document.addEventListener("visibilitychange",sounds);
  function weather(rain){
    wet=rain;changed=true;
    $("rain").setAttribute("aria-pressed",wet);
    $("sun").setAttribute("aria-pressed",!wet);
    sounds();
  }
  $("sound").onclick=()=>{audible=!audible;sounds()};
  $("rain").onclick=()=>weather(true);
  $("sun").onclick=()=>weather(false);
  function clean(value){
    cinema=value;
    $("hud").hidden=cinema;
    if(cinema)canvas.focus({preventScroll:true});
  }
  $("clean").onclick=()=>clean(true);
  const comparing=()=>$("comparison").open;
  const modal=()=>comparing()||$("atlas").open||$("instructions").open;
  function show(dialog){
    keys.clear();pointers.clear();
    $(dialog).showModal();
  }
  $("edition").textContent="Atlas "+data.version+" · Addresses "+data.addressVersion+(data.housingVersion?" · Homes "+data.housingVersion:"");
  $("help").onclick=()=>show("instructions");
  for(const [button,dialog] of [["closeMap","atlas"],["closeHelp","instructions"],["closeCompare","comparison"]]){
    $(button).onclick=()=>$(dialog).close();
    $(dialog).onclose=()=>{
      changed=true;nextMap=0;
      $("hud").hidden=cinema;
      canvas.focus({preventScroll:true});
    };
  }
  function split(){
    $("comparison").style.setProperty("--cut",$("divider").value+"%");
  }
  $("compare").onclick=()=>{
    $("divider").value=50;split();
    $("hud").hidden=true;
    changed=true;show("comparison");
  };
  $("divider").oninput=split;
  $("map").onclick=$("place").onclick=()=>{
    map.draw($("plan"),p,true);
    for(const [i,b] of [...$("places").children].entries()){
      if(i===stop)b.setAttribute("aria-current","location");
      else b.removeAttribute("aria-current");
    }
    show("atlas");
  };
  s.stops.forEach(({label},i)=>{
    const b=document.createElement("button"),n=document.createElement("b");
    n.textContent=i+1;b.append(n,label);$("places").append(b);
    b.onclick=()=>{$("atlas").close();visit(i)};
  });
  $("plan").onclick=e=>{
    const m=map.position($("plan").getBoundingClientRect(),e.clientX,e.clientY);
    const i=s.stops.findIndex(b=>Math.abs(b.metres-m)<2.6);
    $("atlas").close();
    if(i>=0)visit(i);
    else{playback(false);seek(m)}
  };

  function manual(){
    if(guide)playback(false);
    changed=true;
    $("cue").hidden=true;
  }
  const controls=["KeyW","KeyS","KeyA","KeyD","KeyQ","KeyE","ArrowUp","ArrowDown","ArrowLeft","ArrowRight","ShiftLeft","ShiftRight"];
  addEventListener("keydown",e=>{
    if(modal()||e.metaKey||e.ctrlKey||e.altKey)return;
    if(e.code==="Escape"){
      if(cinema)clean(false);
      else playback(false);
      return;
    }
    if(e.code==="KeyH"){if(!e.repeat)clean(!cinema);return}
    if(e.code==="KeyM"&&!cinema){if(!e.repeat)$("map").click();return}
    if(e.code==="Space"&&!e.target.closest("button,input")){
      e.preventDefault();if(!e.repeat)play();return;
    }
    if(!controls.includes(e.code)||(e.target.matches("input")&&e.code.startsWith("Arrow")))return;
    e.preventDefault();manual();keys.add(e.code);
  });
  addEventListener("keyup",e=>keys.delete(e.code));
  addEventListener("blur",()=>{keys.clear();pointers.clear()});
  for(const btn of document.querySelectorAll("[data-key]")){
    btn.onpointerdown=e=>{manual();btn.setPointerCapture(e.pointerId);keys.add(btn.dataset.key)};
    btn.onlostpointercapture=()=>keys.delete(btn.dataset.key);
  }
  function move(dt){
    const held=(a,b)=>Number(keys.has(a)||keys.has(b));
    const turn=held("KeyD","ArrowRight")-held("KeyA","ArrowLeft");
    const fwd=held("KeyW","ArrowUp")-held("KeyS","ArrowDown"),side=held("KeyE")-held("KeyQ");
    p.yaw+=turn*dt*1.52;
    const metres=dt*(held("ShiftLeft","ShiftRight")?5:1.75)/Math.max(1,Math.hypot(fwd,side));
    if(!walk.move(p,fwd*metres,side*metres) && !walk.inside(p.x+Math.sin(p.yaw)*fwd,p.z-Math.cos(p.yaw)*fwd)){
      note("Edge of this walk");
    }
    position();changed=true;
  }
  const span=()=>{
    const [a,b]=[...pointers.values()];
    return !b?0:Math.hypot(a.x-b.x,a.y-b.y);
  };
  let dragged=false;
  canvas.onpointerdown=e=>{
    if(!pointers.size)dragged=false;
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
  };
  canvas.onpointermove=e=>{
    const prev=pointers.get(e.pointerId);
    if(!prev)return;
    const dx=e.clientX-prev.x,dy=e.clientY-prev.y;
    if(!dragged && Math.abs(dx)+Math.abs(dy)<3)return;
    dragged=true;manual();
    const before=span();
    prev.x=e.clientX;prev.y=e.clientY;
    if(before){
      p.fov=clamp(p.fov*before/Math.max(1,span()),29,81);
    }else{
      const k=p.fov*.021/Math.min(innerHeight,innerWidth*1.35);
      p.yaw-=dx*k;p.pitch=clamp(p.pitch+dy*k,-1.34,1.34);
    }
    nextMap=0;
  };
  canvas.onlostpointercapture=e=>pointers.delete(e.pointerId);
  canvas.onpointerup=e=>{
    pointers.delete(e.pointerId);
    if(!dragged && cinema)clean(false);
  };
  canvas.onwheel=e=>{
    e.preventDefault();manual();
    p.fov=clamp(p.fov+.035*e.deltaY,29,81);
  };
  addEventListener("resize",()=>{world.resize();changed=true;nextMap=0});
  canvas.addEventListener("webglcontextlost",e=>{
    e.preventDefault();
    $("loading").hidden=false;
    $("loading").querySelector("small").textContent="The 3D view stopped. Reload this page to reopen the walk.";
  });
  let before=performance.now();
  function frame(now){
    const dt=clamp((now-before)/1000,0,.1);
    before=now;
    if(!document.hidden){
      const quiet=modal()||(!playing && (reduced||guide));
      if(!quiet)time+=dt;
      if(!modal()){
        if(playing){
          seek(progress+dt*pace*1.69);
          if(progress>=200)playback(true,false);
        }else if(keys.size)move(dt);
      }
      if(changed||!quiet){
        const reference=comparing(),aspect=world.camera.aspect;
        const view=reference?{...walk.opening}:{...p};
        if(reference && aspect>16/9)view.fov=Math.atan(Math.tan(view.fov*Math.PI/360)*16/(9*aspect))*360/Math.PI;
        if(!reference && aspect<1.2){
          view.fov+=Math.min(25,(1.2-aspect)*31);

        }
        world.draw(view,reference?1:time,wet&&!reference);
        streetSound?.update(view,world.sources());
        canvas.dataset.position=[p.x,p.z,p.yaw,p.pitch].map(n=>n.toFixed(3)).join(",");
        changed=false;
      }
      if(now>=nextMap && !modal()){
        map.draw($("mini"),p);nextMap=now+120;
      }
    }
    if(!canvas.hasAttribute("data-ready")){
      canvas.setAttribute("data-ready","");$("loading").hidden=true;
    }
    requestAnimationFrame(frame);
  }
  frame(before);
}
try{openOrchard()}catch(error){
  document.querySelector("#loading small").textContent="Could not open the 3D walk. "+error.message;
  console.error(error);
}
