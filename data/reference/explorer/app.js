async function explorerStart(){
  const $=id=>document.getElementById(id);
  const title=document.querySelector("h1"),canvas=$("world"),data=explorerDistrict(marindiDistrict);
  const {min,max,sin,cos,hypot,atan2,PI}=Math;
  const clamp=(n,lo,hi)=>min(hi,max(lo,n));
  const buttons=selector=>Array.from(document.querySelectorAll(selector));
  const touch=()=>matchMedia("(pointer:coarse),(max-width:810px)").matches;
  const keys=new Set();
  for(const image of buttons("#places img"))image.src=explorerPhotos[image.dataset.photo];
  await Promise.all(buttons("#places img").map(image=>image.decode()));
  const scene=explorerScene(canvas,data),{nav}=scene;
  const chart=explorerChart(data,nav),paths=explorerJourneys(data,nav);
  const b=nav.bridge;
  const p={x:0,z:0,height:155,yaw:0,pitch:0,speed:0,fov:66,look:0,mode:"fly",wet:false,closed:false};
  const home=nav.doors.find(d=>d.id===data.home.addressId);
  const hall=nav.doors.find(d=>d.siteId==="MK-001");
  const places={
    overview:{x:-270,z:375,height:87,pitch:-.16,yaw:.69,title:"Marindi",caption:"Market district · 1 km²",mode:"fly"},
    lane:{x:home.x+.3,z:home.z+7.7,pitch:.055,yaw:-.31,title:"4 Orchard Lane",caption:"Marindi · Modelled entrance",selected:home},
    bridge:{x:b.x+sin(b.yaw)*15-cos(b.yaw)*5.1,z:b.z+cos(b.yaw)*15+sin(b.yaw)*5.1,pitch:-.034,
      yaw:-b.yaw+.11,title:"Island Road",caption:"Marindi River · East crossing"},
    square:{x:-2.3,z:37.5,pitch:.135,yaw:.09,title:"Market Square",caption:"Marindi Market Hall · South entrance",selected:hall},
    stall:{x:.01,z:-4.98,pitch:-.015,yaw:0,title:"Elvessa Corgan",caption:"Stall 12 · Corgan Produce",stall:true}
  };
  const views=["lane","bridge","square"];
  let featured,origin,guide=null,modal=null,noticeTimer,clock=0,dirty=true;
  const tip=message=>{
    clearTimeout(noticeTimer);
    $("notice").textContent=message;
    $("notice").hidden=false;
    noticeTimer=setTimeout(()=>$("notice").hidden=true,2600);
  };
  function hidePanel(){
    if(modal)modal.hidden=true;
    modal=null;
    keys.clear();
    canvas.focus({preventScroll:true});
  }
  function showPanel(id){
    const same=modal===$(id);
    hidePanel();
    if(same)return;
    modal=$(id);
    modal.hidden=false;
    modal.scrollTop=0;
    modal.querySelector("button")?.focus({preventScroll:true});
    if(id==="plan")chart.draw($("atlas"),p,"plan");
    if(id==="trips")paintTrips();
    if(id==="detail")approach();
    if(id==="finder"){
      $("query").value="";
      $("query").focus();
      results();
    }
  }
  function status(){
    const photo=p.mode==="pano";
    document.body.dataset.mode=p.mode;
    for(const item of buttons("#modes button"))item.setAttribute("aria-pressed",item.dataset.mode===p.mode);
    for(const item of buttons("#places button")){
      if(item.dataset.stop===featured)item.setAttribute("aria-current","location");
      else item.removeAttribute("aria-current");
    }
    $("photos").hidden=!photo;
    $("tour").hidden=featured!=="overview" || !!guide;
    $("door").hidden=photo || !p.selected?.gate;
    $("guidance").hidden=!guide;
    $("dry").hidden=p.wet;
    $("wet").hidden=!p.wet;
    $("seasonName").textContent=p.wet?"Rainy":"Dry";
    $("prompt").textContent=guide?"Use movement controls to take over":photo?"Drag to look around · Walk to enter the model":
      touch()?"Drag to look · Tap the map to travel":({
        fly:"W A S D to fly   ·   Drag to look   ·   Scroll to descend",
        drive:"W S to accelerate or reverse   ·   A D to steer   ·   Space to brake",
        walk:"W A S D to walk   ·   Drag to look   ·   Shift to run"
      })[p.mode];
    dirty=true;
  }
  function label(name,context) {
    if(title.textContent!==name)title.textContent=name;
    if($("context").textContent!==context)$("context").textContent=context;
  }
  function readPosition(){
    const dist=hypot(p.x,p.z);
    const near=nav.road(p.x,p.z);
    let name=near.road.name;
    if(/^([A-Z]+-\d+)$/.test(name))name=name===data.home.id?"Orchard Lane":"Access lane";
    if(guide?.tour)label(p.title,p.caption);
    else if(guide){
      const progress=Math.round(100*guide.s/guide.path.length);
      label(guide.done?"Market Square":name,guide.done?"Arrived · Explore on foot":
        (p.mode==="walk"?"Walk to the market":"Varen to Marindi")+" · "+progress+"% of local playback");
    }else if(!origin || hypot(p.x-origin.x,p.z-origin.z)>(p.mode==="fly"?28:7)){
      if(featured||p.selected){p.selected=null;featured=null;status();}
      if(dist<60)label(p.z<18&&p.z>-18&&Math.abs(p.x)<13?"Marindi Market Hall":"Market Square","Marindi · Market district");
      else if(scene.surface.sampleBank(p.x,p.z)<17)label(data.riverName,near.distance<8?name:"Marindi · Riverbank");
      else label(near.distance<13?name:"Marindi","Market district"+(p.closed?" · Island Road bridge closed":""));
    }
    const grid=data.mobile;
    const i=clamp(Math.round((p.x-grid.x)/grid.step),0,grid.cols-1);
    const j=clamp(Math.round((p.z-grid.z)/grid.step),0,grid.rows-1);
    $("coverage").textContent=grid.labels[grid.levels[j*grid.cols+i]];
    $("metric").textContent=p.mode==="drive"?Math.round(Math.abs(p.speed)*3.6)+" km/h":
      p.mode==="fly"?Math.round(p.height)+" m up":p.mode==="pano"?"Panorama":"On foot";
    $("position").dataset.xz=p.x.toFixed(2)+","+p.z.toFixed(2);
    $("needle").style.transform="rotate("+(-p.yaw)+"rad)";
    chart.draw($("mini"),p,"mini");
    dirty=false;
  }
  function leaveGuide(){
    if(guide?.tour){
      p.frameFov=null;
      if(p.height<6){
        p.mode="walk";
        p.stall=p.z<0;
        if(p.stall)featured="stall";
        origin={x:p.x,z:p.z};
      }else p.height=Math.max(p.height,18);
    }else if(guide)origin=null;
    guide=null;
    p.trip=null;
    p.localPath=null;
    p.speed=0;
    status();
  }
  function enter(mode,pose){
    hidePanel();
    Object.assign(p,{stall:false,speed:0,pitch:0,look:0,fov:66,mode,selected:null},pose);
    p.mode=mode;
    origin={x:p.x,z:p.z};
    if(pose.title)label(pose.title,pose.caption);
    status();
  }
  function visit(key,panorama=false){
    leaveGuide();
    featured=key;
    const pose={...places[key]};
    if(key==="bridge" && p.closed){
      pose.x+=sin(b.yaw)*20;
      pose.z+=cos(b.yaw)*20;
      pose.caption="Marindi River · Bridge closed";
    }
    if(panorama){
      pose.view=key;pose.viewBase=pose.yaw;pose.pitch=key==="square"?.066:0;pose.fov=76;
      pose.caption="Marindi · Illustrated street view";
    }
    enter(panorama?"pano":pose.mode||"walk",pose);
  }
  function door(d){
    if(d.id===home.id)return visit("lane");
    if(d.siteId==="MK-001")return visit("square");
    leaveGuide();
    featured=null;
    const pose=nav.arrival(d,scene.entrances?.get(d.building.id));
    enter("walk",{...pose,pitch:.09,selected:d,title:d.title.replace(/, Marindi$/,""),
      caption:d.path && !d.path.length?"Marindi · No walking approach recorded":
        d.siteId && d.address!==d.title?d.address:"Marindi · Modelled entrance"});
  }
  function nearestView(){
    const dist=key=>hypot(places[key].x-p.x,places[key].z-p.z);
    return views.slice().sort((a,b)=>dist(a)-dist(b))[0];
  }
  function changeMode(mode){
    if(p.mode===mode && !guide)return;
    const view=p.mode==="pano"?p.view:null;
    if(mode==="pano")return visit(nearestView(),true);
    if(view){
      visit(view);
      if(mode==="walk")return;
    }
    leaveGuide();
    const pose={x:p.x,z:p.z,yaw:p.yaw,selected:p.selected};
    if(mode==="fly"){
      pose.height=96;pose.pitch=-.83;
    }
    if(mode==="drive"){
      // Pick the closest reachable carriageway. The active bridge closure
      // applies equally to manual and guided travel.
      const options=nav.roads.map(road=>({road,...road.path.nearest(p.x,p.z)})).sort((a,b)=>a.distance-b.distance);
      const n=options.find(v=>nav.can(v.x,v.z,"drive",p.closed));
      if(!n)return tip("Choose a road on the map first");
      pose.x=n.x;pose.z=n.z;
      pose.yaw=n.yaw+(cos(n.yaw-p.yaw)<0?PI:0);
      // On very short stubs, face along the longer available carriageway.
      const clear=yaw=>[4,8,15,28,50].filter(d=>nav.can(n.x+d*sin(yaw),n.z-d*cos(yaw),"drive",p.closed)).length;
      if(clear(pose.yaw)<2 && clear(pose.yaw+PI)>clear(pose.yaw))pose.yaw+=PI;
      const lane=n.road?.width>=8?2.08:1.32;
      const x=n.x+lane*cos(pose.yaw),z=n.z+lane*sin(pose.yaw);
      if(nav.can(x,z,"drive",p.closed)){pose.x=x;pose.z=z;}
      pose.pitch=-.214;
      if(n.distance>8)tip("Moved to the nearest drivable road");
    }
    if(mode==="walk" && !nav.can(pose.x,pose.z,"walk",p.closed)){
      let ok=false;
      for(let d=1;d<=46&&!ok;d+=1)for(let angle=0;angle<2*PI;angle+=.25){
        const x=p.x+sin(angle)*d,z=p.z+cos(angle)*d;
        if(nav.can(x,z,"walk",p.closed)){
          Object.assign(pose,{x,z});ok=true;break;
        }
      }
      if(!ok)return tip("Choose a dry landing point");
    }
    featured=null;
    enter(mode,pose);origin=null;
  }
  function turnPage(dir){
    visit(views[(views.indexOf(p.view)+dir+views.length)%views.length],true);
  }
  function approach(){
    const d=p.selected;
    const isHome=d.id===data.home.addressId;
    $("meeting").hidden=!isHome;
    $("doorName").textContent=d.title;
    const distance=d.path?.length>1?Math.round(explorerPath(d.path).length):0;
    const text=distance?"The modelled path runs "+distance+" m from the street or trail to this door.":
      "The register has a gate here. No walking approach is recorded.";
    $("approachText").textContent=text+(isHome?" The market journey begins at a separate meeting point, "+
      Math.round(hypot(home.x-data.home.stop[0],home.z-data.home.stop[1]))+" m from the door. Number 4 is a model assumption.":"");
    $("doorRef").textContent="Address model "+data.addressVersion+" · "+d.doorId;
    if(document.querySelector('script[src="district.js"]')){
      $("register").href="../addresses/Addresses.html#ST-0516/"+encodeURIComponent(d.doorId);
      $("register").hidden=false;
    }
    chart.draw($("approach"),p,"approach");
  }
  // Accept the same local fragments as the Atlas address viewer. The
  // standalone export never has to reach the register to resolve a door.
  function openFragment(){
    if(!location.hash)return visit("overview");
    const [place,key,unit]=location.hash.slice(1).split("/");
    if(place!=="ST-0516")return tip("The explorer covers central Marindi");
    if(key==="PR-001" || key==="MK-001" && unit==="Stall%2012")return visit("stall");
    const d=key==="PR-007"?nav.search("6 Orchard Lane")[0]:
      key===data.home.id?home:nav.doors.find(d=>[d.doorId,d.id,d.siteId].includes(key));
    if(d)door(d);
    else tip("No matching door in this square");
  }
  function results(){
    const q=$("query").value.trim().toLowerCase();
    const list=$("results");
    list.replaceChildren();
    function add(name,note,handler){
      const btn=document.createElement("button"),small=document.createElement("small");
      btn.textContent=name;small.textContent=note;btn.appendChild(small);
      btn.onclick=handler;
      list.appendChild(btn);
    }
    const doors=q?nav.search(q):nav.doors.filter(d=>d.siteId);
    if(!q)add(home.title,"See the modelled entrance",()=>visit("lane"));
    for(const [key,words] of [["stall","Elvessa Corgan Stall 12 Corgan Produce"],["bridge","Island Road bridge Marindi River"],["square","Market Square"]]){
      if(words.toLowerCase().includes(q))add(places[key].title,places[key].caption,()=>visit(key));
    }
    for(const d of doors)add(d.title,d.path && !d.path.length?"No walking approach recorded":
        d.title===d.address?"Modelled entrance":d.address,()=>door(d));
    $("resultCount").textContent=q?(list.children.length?list.children.length+" matches":"No matching place in this square"):
      "Featured places · "+nav.doors.length+" entrances to search";
  }
  function tripName(walk) {
    const key=walk?"walk":p.closed?"closed":"open";
    return p.wet?"wet"+key[0].toUpperCase()+key.slice(1):key;
  }
  function paintTrips(){
    const walk=data.journeys[tripName(true)],drive=data.journeys[tripName(false)];
    const direct=data.journeys[p.wet?"wetOpen":"open"];
    $("walkTime").textContent=Math.round(walk.metres)+" m · "+walk.minutes.toFixed(1)+" min on foot";
    $("startNote").textContent="The modelled walk starts "+Math.round(hypot(home.x-data.home.stop[0],home.z-data.home.stop[1]))+
      " m from the door. The walk crosses Market Square from the east and ends at the hall entrance.";
    $("impact").textContent=(drive.metres/1000).toFixed(1)+" km · "+Math.round(drive.minutes)+" min"+
      (p.closed?" · "+Math.round(drive.minutes-direct.minutes)+" min longer":"");
    $("closure").textContent=(p.closed?"Reopen":"Close")+" the Island Road bridge";
    $("closure").setAttribute("aria-pressed",p.closed);
    $("weather").textContent="Switch to the "+(p.wet?"dry":"rainy")+" season";
    $("estimate").textContent="Atlas "+data.version+" · "+(p.wet?"Rainy":"Dry")+" season. Estimates cover each full journey. The drive includes a final walk from Market Square. Vehicle playback stops at the perimeter.";
    chart.draw($("detour"),p,"route");
  }
  function weather(){
    leaveGuide();p.wet=!p.wet;
    status();paintTrips();
  }
  function closure(){
    leaveGuide();p.closed=!p.closed;
    if(p.mode!=="pano" && (featured==="bridge" || (p.closed&&nav.blocked(p.x,p.z)))){
      visit("bridge");
      showPanel("trips");
    }
    paintTrips();status();
  }
  function follow(walk,tour=false){
    leaveGuide();
    featured=null;
    const name=tripName(walk);
    const path=tour?explorerTour(places.overview,scene.surface):paths[name];
    guide={path,s:0,pace:1,paused:false,tour};
    $("progress").value=0;
    $("pace").textContent="1×";
    $("pause").textContent="Ⅱ";$("pause").setAttribute("aria-label","Pause");
    if(tour)enter("fly",path.at(0,canvas.clientWidth/canvas.clientHeight));
    else enter(walk?"walk":"drive",{...path.at(0),trip:name,localPath:path.points,pitch:walk?.012:-.21});
  }
  function pause(){
    if(!guide)return;
    if(guide.done){guide.s=0;guide.done=false;}
    guide.paused=!guide.paused;
    $("pause").textContent=guide.paused?"▶":"Ⅱ";
    $("pause").setAttribute("aria-label",guide.paused?"Continue":"Pause");
    if(guide.paused)p.speed=0;
  }
  function advance(dt){
    const {path,pace}=guide;
    const speed=guide.tour?1:p.mode==="walk"?1.5:9.5;
    if(!guide.paused)guide.s=Math.min(path.length,guide.s+dt*speed*pace);
    if(guide.tour)Object.assign(p,path.at(guide.s,canvas.clientWidth/canvas.clientHeight));
    else{
      const a=path.at(Math.max(0,guide.s-1.6)),b=path.at(guide.s+3);
      const here=path.at(guide.s);
      p.x=here.x;p.z=here.z;p.yaw=atan2(b.x-a.x,a.z-b.z);
      p.speed=guide.paused?0:speed;
    }
    $("progress").value=Math.round(guide.s/path.length*1000);
    if(guide.s>=path.length&&!guide.done){
      guide.done=guide.paused=true;p.speed=0;
      $("pause").textContent="↺";$("pause").setAttribute("aria-label","Replay");
    }
  }
  for(const btn of buttons("[data-stop]"))btn.onclick=()=>visit(btn.dataset.stop,p.mode==="pano"&&views.includes(btn.dataset.stop));
  for(const btn of buttons("#modes button"))btn.onclick=()=>changeMode(btn.dataset.mode);
  for(const btn of buttons(".dismiss"))btn.onclick=hidePanel;
  $("find").onclick=()=>showPanel("finder");
  $("tour").onclick=()=>follow(false,true);
  $("help").onclick=()=>showPanel("guide");
  $("journeys").onclick=()=>showPanel("trips");
  $("weather").onclick=$("season").onclick=weather;
  $("closure").onclick=closure;
  $("query").oninput=results;
  $("query").onkeydown=e=>{if(e.key==="Enter")$("results").firstElementChild?.click();};
  $("followWalk").onclick=()=>follow(true);
  $("followDrive").onclick=()=>follow(false);
  $("pause").onclick=pause;
  $("pace").onclick=()=>{
    guide.pace=guide.pace===1?4:guide.pace===4?8:1;
    $("pace").textContent=guide.pace+"×";
  };
  $("progress").oninput=()=>{
    guide.s=guide.path.length*$("progress").valueAsNumber/1000;
    if(guide.done){
      $("pause").textContent="▶";
      $("pause").setAttribute("aria-label","Continue");
    }
    guide.done=false;advance(0);dirty=true;
  };
  $("end").onclick=leaveGuide;
  $("previous").onclick=()=>turnPage(-1);
  $("next").onclick=()=>turnPage(1);
  $("map").onclick=()=>showPanel("plan");
  $("door").onclick=()=>showPanel("detail");
  $("locate").onclick=()=>showPanel("plan");
  $("atlas").onclick=e=>{
    const point=chart.point($("atlas"),e.clientX,e.clientY);
    const {x,z}=point;
    const target=nav.pick(x,z)||nav.doors.find(d=>hypot(x-d.x,z-d.z)<5);
    if(target)return door(target);
    leaveGuide();
    featured=null;
    enter("fly",{x:clamp(x,-500,500),z:clamp(z,-500,500),height:81,pitch:-1.43,yaw:0});
    origin=null;
  };
  $("source").textContent="Edition "+data.version+" supplies the terrain, roads, river and travel estimates. "+
    (data.addressVersion?"Address model "+data.addressVersion+" adds lanes, gates and homes. Housing "+data.housingVersion+" supplies roof materials. ":"")+
    "The distant hills are exaggerated. A bridge closure changes the route from Varen. Rain slows the walk.";
  function hud(){
    hidePanel();$("hud").hidden=!$("hud").hidden;dirty=true;
  }
  $("hide").onclick=hud;
  $("north").onclick=()=>{
    if(guide)leaveGuide();
    if(p.mode==="drive")return tip("Steer with A and D");
    p.yaw=0;dirty=true;
  };
  function zoom(d){
    if(guide?.tour)leaveGuide();
    if(p.mode==="fly")p.height=clamp(p.height*Math.exp(d),18,470);
    else p.fov=clamp(p.fov*Math.exp(d),34,88);
    dirty=true;
  }
  $("plus").onclick=()=>zoom(-.2);
  $("minus").onclick=()=>zoom(.2);
  canvas.onwheel=e=>{e.preventDefault();zoom(clamp(e.deltaY*.0017,-.34,.34));};
  const pointers=new Map();
  const gap=()=>{const [a,b]=pointers.values();return hypot(a.x-b.x,a.y-b.y);};
  canvas.onpointerdown=e=>{
    if(modal){hidePanel();return;}
    if($("hud").hidden){hud();return;}
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId,{x:e.clientX,y:e.clientY,moved:false});
  };
  canvas.onpointermove=e=>{
    const v=pointers.get(e.pointerId);
    if(!v)return;
    const prev=pointers.size===2?gap():0;
    const dx=e.clientX-v.x,dy=e.clientY-v.y;
    if(!v.moved && hypot(dx,dy)<3)return;
    Object.assign(v,{x:e.clientX,y:e.clientY,moved:true});
    if(pointers.size===2){
      for(const q of pointers.values())q.moved=true;
      zoom(Math.log((prev+1)/(gap()+1)));
      return;
    }
    if(guide)leaveGuide();
    if(p.mode==="drive")p.look+=dx*.005;
    else p.yaw+=dx*.005;
    p.pitch=clamp(p.pitch-dy*.004,p.mode==="fly"?-1.56:-1.22,p.mode==="drive"?.14:1.28);
    dirty=true;
  };
  canvas.onpointerup=e=>{
    const v=pointers.get(e.pointerId);
    pointers.delete(e.pointerId);
    if(!v)return;
    if(p.mode==="drive"){p.look=0;p.pitch=-.214;}
    if(!v.moved && p.mode!=="pano"){
      const hit=scene.pick(e.clientX,e.clientY);
      if(hit)door(hit);
    }
  };
  canvas.onpointercancel=e=>pointers.delete(e.pointerId);
  const controls=["KeyW","KeyS","KeyA","KeyD","KeyQ","KeyE","ArrowUp","ArrowLeft","ArrowRight","ArrowDown","Space","ShiftLeft","ShiftRight"];
  addEventListener("keydown",e=>{
    if(e.ctrlKey||e.altKey||e.metaKey)return;
    if(e.code==="Escape"){
      if(modal)hidePanel();
      else if($("hud").hidden)hud();
      else if(guide)leaveGuide();
      else if(p.mode==="pano")visit(p.view);
      else visit("overview");
      return;
    }
    if(e.target===$("query"))return;
    if(e.target===$("progress") && e.code.startsWith("Arrow"))return;
    if(e.code==="Space" && e.target.tagName==="BUTTON" && p.mode!=="drive")return;
    if(e.code==="KeyM")return showPanel("plan");
    if(e.key==="?")return showPanel("guide");
    if(e.code==="KeyH")return hud();
    if(modal)return;
    if(e.key==="+"||e.key==="-")return zoom(e.key==="+"?-.18:.18);
    if(!controls.includes(e.code))return;
    e.preventDefault();
    if(guide && e.code==="Space"){if(!e.repeat)pause();return;}
    if(guide)leaveGuide();
    keys.add(e.code);
  });
  addEventListener("keyup",e=>keys.delete(e.code));
  addEventListener("blur",()=>{keys.clear();pointers.clear();});
  for(const btn of buttons("[data-key]")){
    btn.onpointerdown=e=>{
      if(guide)leaveGuide();
      btn.setPointerCapture(e.pointerId);keys.add(btn.dataset.key);
    };
    btn.onlostpointercapture=()=>keys.delete(btn.dataset.key);
  }
  const key=(a,b)=>Number(keys.has(a)||keys.has(b));
  function move(dt){
    const forward=key("KeyW","ArrowUp")-key("KeyS","ArrowDown");
    const turn=key("KeyD","ArrowRight")-key("KeyA","ArrowLeft");
    if(p.mode==="pano"){
      p.yaw+=turn*dt*1.25;p.pitch=clamp(p.pitch+forward*dt,-1.34,1.34);
      return;
    }
    const before=p.x+","+p.z;
    nav.tick(p,{forward,turn,side:key("KeyE")-key("KeyQ"),fast:key("ShiftLeft","ShiftRight"),brake:key("Space")},dt,p.closed);
    if(forward && before===p.x+","+p.z && Math.max(Math.abs(p.x),Math.abs(p.z))>498)tip("Edge of the playable square");
  }
  function resize(){
    scene.resize();dirty=true;
    if(modal===$("plan"))chart.draw($("atlas"),p,"plan");
    if(modal===$("trips"))paintTrips();
    if(modal===$("detail"))approach();
  }
  addEventListener("resize",resize);
  visit("overview");
  if(location.hash)openFragment();
  addEventListener("hashchange",openFragment);
  resize();
  let prev=performance.now(),next=0;
  function frame(now){
    const dt=clamp((now-prev)/1000,0,.1);
    prev=now;
    if(!document.hidden){
      clock+=dt;
      if(!modal){
        if(guide)advance(dt);
        else move(dt);
      }
      if(p.mode!=="pano" || dirty || keys.size>0)scene.draw(clock,p);
      if(dirty||now>=next){
        readPosition();
        next=now+120;
      }
    }
    if(!canvas.hasAttribute("data-ready")){
      canvas.setAttribute("data-ready","");
      $("loading").hidden=true;
    }
    requestAnimationFrame(frame);
  }
  frame(prev);
}
explorerStart().catch(error=>{
  document.getElementById("loadText").textContent="Unable to start Marindi. "+error.message;
  console.error(error);
});
