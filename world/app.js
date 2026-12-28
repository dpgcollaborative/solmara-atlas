(()=>{
  "use strict";
  const el=id=>document.getElementById(id);
  const all=s=>[...document.querySelectorAll(s)];
  const {min,max,hypot}=Math,clamp=(n,a,b)=>max(a,min(n,b));
  const icon=worldIcons();
  const api=window.marindiWorld={ready:false};
  for(const node of all("[data-icon]"))icon(node,node.dataset.icon);
  for(const node of all(".crest"))icon(node,"crest");
  for(const b of all("button[aria-label]"))b.title=b.getAttribute("aria-label");
  function fail(e){
    el("load").hidden=true;
    el("error").textContent="Marindi could not start. "+(e.message||e);
    console.error(e);
  }
  function start(){
    const plan=worldPlan(marindiDistrict),canvas=el("view"),map=worldChart(plan);
    const world=worldScene(canvas,plan,globalThis.worldAssets),{travel,nav}=world;
    const {stops}=travel;
    let p={...stops.air},weather="day",playing=null,paused=false,elapsed=0,rate=1,selected=null;
    let audio=null,wheel=null,context=null,sound=false,alertTimer=0,t=0,last=0,drag=null,quality=1,dirty=true;
    let frames=0,average=0,rateSamples=0,mapTick=-1,lastLabel=-1,active=null;
    const keys=new Set();
    const names={air:"Marindi",orchard:"Orchard Lane",home:"4 Orchard Lane",bridge:"Island Road",
      square:"Market Square",stall:"Elvessa’s stall",bay:"The shaded veranda",west:"Salvet bridge"};
    const extended=!!plan.data.region;
    el("aerialHelp").hidden=!extended;
    let origin=null;
    Object.assign(names,{bend:"The river bend",hospital:"District Hospital",river:"The two bridges"});
    const subtitles={air:extended?"9 KM²   /   TAP A ROOF":"MARINDI VALLEY   /   1 KM²",orchard:"BENEATH THE MANGO TREE",home:"ORCHARD LANE",
      bend:plan.data.riverName.toUpperCase(),hospital:"HOSPITAL ROAD   /   MARINDI",river:"MARINDI VALLEY",
      bridge:plan.data.riverName.toUpperCase(),square:"MARINDI MARKET HALL",stall:"STALL 12   /   CORGAN PRODUCE",bay:"MARINDI   /   STREET DETAIL"};
    const titles={flight:"The descent",walk:"To the market",ride:"Across Marindi",drive:"Two bridges",
      crossing:"Island Road",orchard:"Orchard Lane",custom:"On foot",valley:"Valley to market",hospital:"Orchard to hospital"};
    const caption=(title,sub)=>{
      el("place").textContent=title;
      el("place").classList.toggle("long",title.length>12);
      el("district").textContent=sub;
    };
    function note(message){
      el("note").textContent=message;el("note").hidden=false;
      clearTimeout(alertTimer);
      alertTimer=setTimeout(()=>{el("note").hidden=true},3200);
    }
    function close(){
      if(active){
        active.panel.hidden=true;active.trigger.setAttribute("aria-expanded","false");
        active=null;
      }
      el("find").blur();
    }
    function panel(trigger,id,open){
      const button=el(trigger),node=el(id);
      button.onclick=()=>{
        const show=node.hidden;
        close();
        if(show){
          node.hidden=false;
          button.setAttribute("aria-expanded","true");
          active={panel:node,trigger:button};open?.();
        }
      };
    }
    function resize(){
      world.resize(quality);stage="";dirty=true;
      if(!el("drawer").hidden)drawFull();
    }
    function touch(){
      dirty=true;
      const available=matchMedia("(pointer:coarse)").matches||innerWidth<=800;
      el("steer").hidden=el("move").hidden=!available||!!playing;
      el("altitude").hidden=el("move").hidden||p.mode!=="fly";
      el("brake").hidden=p.mode==="walk";
      el("choices").hidden=el("modes").hidden=!!playing;
      el("player").hidden=!playing;
      for(const b of all("[data-mode]"))b.setAttribute("aria-pressed",b.dataset.mode===p.mode);
    }
    function leave(){
      if(!playing)return;
      playing=null;p.speed=0;
      if(!nav.free(p.x,p.z,p.mode)&&p.mode!=="fly")Object.assign(p,nav.snap(p.x,p.z,p.mode));
      touch();describe();
    }
    function visit(id,d){
      close();leave();keys.clear();drag=null;
      origin=d||null;
      if(extended&&!d&&(id==="hospital"||id==="home"))origin=plan.search(id==="hospital"?"HF-002":"4 Orchard Lane")[0];
      p=d?.siteId==="HF-002"&&stops.hospital?{...stops.hospital}:d?travel.door(d):{...stops[id]};
      if(d)caption(d.title,d.siteId||d.address||"Marindi");
      else caption(names[id]||stops[id].title||"Marindi",subtitles[id]||"MARINDI");
      touch();
    }
    function describe(){
      let title,sub;
      if(p.mode==="fly"){
        title="Marindi";sub=Math.round(p.height)+" M ABOVE GROUND";
      }else if(hypot(p.x,p.z+9.6)<8){
        title=names.stall;sub=subtitles.stall;
      }else if(Math.abs(p.x)<35&&p.z>=-40&&p.z<64){
        title=names.square;sub=subtitles.square;
      }else if(hypot(p.x+450,p.z+168)<24){
        title=names.orchard;sub="MARINDI";
      }else{
        let min=Infinity;
        for(const r of nav.roads){
          if(!r.name||/^HH-|^B-/.test(r.name))continue;
          const d=r.path.nearest(p.x,p.z).distance;
          if(d<min){min=d;title=r.name}
        }
        if(min>44)title="Marindi";
        sub=p.mode==="walk"?"ON FOOT":Math.round(Math.abs(p.speed)*3.6)+" KM/H";
      }
      caption(title,sub);
    }
    function switchMode(mode){
      close();leave();
      if(mode!==p.mode){
        if(mode==="fly"){
          p={x:p.x,z:p.z,yaw:p.yaw,mode,height:68,pitch:-.57,speed:0,fov:57};
        }else{
          const snapped=travel.landing(p,mode);
          const stay=mode==="walk"&&nav.free(p.x,p.z,mode);
          const pose=stay?p:snapped;
          if(!pose){note("No road close enough here.");return}
          let yaw=pose.yaw;
          if(!stay&&Math.cos(p.yaw-yaw)<0)yaw+=Math.PI;
          p={x:pose.x,z:pose.z,mode,yaw,pitch:mode==="drive"?-.19:mode==="bike"?-.085:.025,height:1.62,speed:0,fov:62};
        }
        origin=null;describe();touch();
      }
    }
    const trail=world.trail,stamps=el("trailStamps");
    const badges=["fly","drive","bike","house","market","fruit"];
    for(const name of badges){
      const token=document.createElement("span");
      icon(token,name);stamps.append(token);
    }
    let stage="",advance=false;
    function nextStop(){
      close();leave();keys.clear();drag=null;origin=null;
      if(trail.status(p).done)trail.reset();
      p=trail.nearby();
      stage="";advance=false;
      touch();describe();
      el("note").hidden=true;
    }
    el("trailStart").onclick=el("trailGo").onclick=nextStop;
    el("trailClose").onclick=()=>{
      trail.stop();stage="";advance=false;
      el("trailCard").hidden=true;el("trailStart").hidden=false;
      const progress=trail.status(p);
      el("trailStart").lastChild.textContent=progress.earned&&!progress.done?"Resume trail":"Play the trail";
    };
    function trailGuide(dt){
      const manual=!playing&&!active?.panel.matches("#drawer");
      const state=trail.update(p,dt,manual);
      const {earned,total,target,event,done}=state;
      el("trail").hidden=!manual;
      if(!manual||!state.active)return null;
      if(event){
        advance=true;
        if(done)el("note").hidden=true;
        else note(event.title+" stamp collected!");
        if(done){
          keys.clear();
          p={...stops.stall};
          describe();touch();
        }
      }
      const prompt=advance&&target?.mode===p.mode&&p.speed&&target.distance<target.radius*2;
      if(prompt)advance=false;
      const key=[earned,advance,p.mode].join("/");
      if(key!==stage){
        stage=key;
        el("trailStart").hidden=true;el("trailCard").hidden=false;
        el("score").textContent="MARINDI TRAIL   "+earned+" / "+total;
        [...stamps.children].forEach((b,i)=>b.className=i<earned?"won":i===earned?"aim":"");
        el("trailTitle").textContent=done?"Trail complete":target.title;
        el("trailTask").textContent=done?"Six stamps, from the river to Stall 12.":target.action;
        const btn=el("trailGo"),mismatch=target&&target.mode!==p.mode;
        btn.textContent=done?"Play again":advance?"Next stop":mismatch?"Start nearby":"Try again";
        btn.classList.toggle("gold",done||advance||mismatch);
        el("bearing").hidden=done;
        el("hint").textContent=el("move").hidden?
          "Hold ↑ to go  ·  ← → to steer  ·  Shift to speed up":"Hold ↑ to move. Steer with ← and →.";
        el("hint").hidden=done||!!advance;
      }
      if(target){
        const m=Math.round(target.distance);
        const metres=m>999?(m/1000).toFixed(1)+" km":m+" m";
        if(el("metres").textContent!==metres)el("metres").textContent=metres;
        el("needle").style.transform="rotate("+target.direction+"rad)";
      }
      return target;
    }
    function pause(state=!paused){
      paused=state;
      dirty=true;
      icon(el("pause"),paused?"play":"pause");
      el("pause").title=paused?"Resume":"Pause";
      el("pause").setAttribute("aria-label",el("pause").title);
    }
    const seconds=s=>Math.floor(s/60)+":"+String(Math.floor(s%60)).padStart(2,"0");
    function sample(time){
      elapsed=clamp(time,0,playing.duration);
      const q=elapsed/playing.duration;
      p=playing.at(elapsed);
      if(q===1&&!paused)pause(true);
      el("scrub").value=q;
      el("time").value=seconds(elapsed)+" / "+seconds(playing.duration);
      const id=playing.name;
      if(id==="flight"){
        const time=elapsed-playing.lead;
        const name=time<14?"air":time<22?"square":"stall";
        caption(time>=22&&time<28?"Market Hall":names[name],time<14?"FROM THE RIVER TO STALL 12":time<28?"MARINDI   /   MARKET DISTRICT":subtitles.stall);
      }else{
        const metres=Math.round(playing.metres?.(elapsed)??playing.path.length*q);
        const title=id==="hospital"&&p.mode==="walk"?"Hospital entrance":playing.title||titles[id];
        caption(title,metres+" M  /  "+Math.round(playing.path.length)+" M");
      }
      dirty=true;
    }
    function begin(name,path,mode="walk"){
      close();keys.clear();drag=null;rate=1;el("speed").textContent="1×";
      origin=null;
      playing=travel.tour(path?(mode==="bike"?"ride":mode):name,path);
      if(path){
        playing.name="custom";
        playing.title={walk:"On foot",bike:"By bike",drive:"By road"}[mode];
      }
      pause(false);sample(0);touch();
    }
    const {doors,data}=plan;
    el("edition").textContent=data.version+"  ·  "+doors.length.toLocaleString("en")+" doors  ·  "+data.buildings.length.toLocaleString("en")+" structures including neighbours";
    el("tour").onclick=()=>begin("flight");
    el("pause").onclick=()=>{if(elapsed>=playing.duration)sample(0);pause()};
    el("speed").onclick=()=>{rate=rate===1?2:rate===2?4:rate===4?.5:1;el("speed").textContent=rate+"×"};
    el("leave").onclick=leave;
    el("scrub").oninput=()=>sample(el("scrub").valueAsNumber*playing.duration);
    for(const b of all("[data-mode]"))b.onclick=()=>switchMode(b.dataset.mode);
    for(const b of all("[data-tour]")){
      const name=b.dataset.tour,path=name==="orchard"?world.local.route:nav.paths[name];
      if(extended)b.hidden=false;
      if(!path){b.disabled=true;b.title="No connected route in this district";continue}
      const span=document.createElement("span");
      span.textContent=Math.round(name==="hospital"?travel.tour(name).path.length:path.length)+" m";b.append(span);
      b.onclick=()=>begin(name);
    }
    for(const b of all("[data-spot]")){
      b.hidden=!stops[b.dataset.spot];b.onclick=()=>visit(b.dataset.spot);
    }
    panel("weather","skies");panel("help","guide");panel("routes","trips");
    document.addEventListener("pointerdown",e=>{
      if(active&&!active.panel.contains(e.target)&&!active.trigger.contains(e.target))close();
    });
    function clean(on){
      close();el("hud").hidden=on;el("restore").hidden=!on;
    }
    el("focus").onclick=()=>clean(true);
    el("restore").onclick=()=>clean(false);
    let pick,focus={zoom:1};
    el("magnify").hidden=!extended;
    function drawFull(){
      if(el("destinations").hidden)return;
      pick=map(el("full"),p,selected?selected.path:playing?.path,true,selected,focus);
      el("closer").disabled=focus.zoom>=8;
      el("further").disabled=focus.zoom<=1;
    }
    function magnify(ratio){
      const {x,z}=selected||p;
      focus={zoom:clamp(focus.zoom*ratio,1,8),x,z};drawFull();
    }
    el("closer").onclick=()=>magnify(2);
    el("further").onclick=()=>magnify(.5);
    const input=el("find");
    function search(){
      const q=input.value.trim(),box=el("matches");
      selected=null;el("destination").hidden=true;
      el("stops").hidden=el("signal").hidden=false;
      box.hidden=!q;el("destinations").hidden=!!q;
      box.replaceChildren();
      if(!q){drawFull();return}
      const results=plan.search(q);
      if(!results.length){box.textContent="No matching door in this area.";return}
      for(const d of results.slice(0,40)){
        const row=document.createElement("button"),line=document.createElement("span");
        row.textContent=d.title;line.textContent=[d.address,d.siteId||d.doorId].filter(Boolean).join("  ·  ");
        row.append(line);row.onclick=()=>visit(null,d);
        if(!extended){box.append(row);continue}
        const result=document.createElement("div"),button=document.createElement("button");
        result.className="result";button.className="directions";
        button.textContent="Directions";button.setAttribute("aria-label","Directions to "+d.title);
        icon(button,"route");result.append(row,button);box.append(result);
        button.onclick=()=>{
          input.blur();input.value="";
          box.hidden=true;el("destinations").hidden=false;
          focus={zoom:1};choose(d,"walk");
        };
      }
      if(results.length>40)box.append("Showing 40 of "+results.length+". Type more to narrow the list.");
    }
    input.oninput=search;
    input.onkeydown=e=>{if(e.key==="Enter")el("matches").querySelector("button")?.click()};
    panel("map","drawer",()=>{
      if(playing)pause(true);
      input.value="";focus={zoom:1};
      el("signal").textContent=plan.signal(p.x,p.z)+"  ·  "+doors.length.toLocaleString("en")+" searchable doors";
      search();if(innerWidth>750)input.focus();
    });
    el("close").onclick=close;
    function choose(dest,mode){
      const route=extended?worldDirections(nav,origin||p,dest,mode):{path:nav.route(p,dest,"walk")};
      const path=route?.path;
      selected={x:dest.x,z:dest.z,path,dest,mode};
      el("stops").hidden=el("signal").hidden=extended;
      el("endpoint").hidden=el("transport").hidden=!extended;
      el("endpoint").textContent=dest.title||"Map point";
      const b=dest.building;
      el("profile").hidden=!b;
      if(b)el("profile").textContent=b.floors+(b.floors===1?" storey":" storeys")+" · "+b.roof+" roof · "+
        plan.signal(dest.x,dest.z)+" · "+dest.doorId;
      for(const b of all("[data-transport]"))b.setAttribute("aria-pressed",b.dataset.transport===mode);
      el("follow").textContent={walk:"Walk here",bike:"Ride here",drive:"Drive here"}[mode];
      icon(el("follow"),mode);
      el("go").textContent=dest.doorId?"Visit":"Fly here";
      icon(el("go"),dest.doorId?"house":"fly");
      el("follow").disabled=!path;
      let detail="between nearby street points";
      if(route?.departure==="gate")detail=route.arrival==="gate"?"from gate to gate":"from the gate to the street";
      else if(route?.arrival==="gate")detail="from the street to the gate";
      el("marked").textContent=path?Math.round(path.length).toLocaleString("en")+" m "+detail+".":"No connected route here in this mode.";
      el("destination").hidden=false;drawFull();
      el("destination").scrollIntoView({block:"nearest"});
    }
    el("full").onclick=e=>choose(pick(e),selected?.mode||"walk");
    for(const b of all("[data-transport]"))b.onclick=()=>choose(selected.dest,b.dataset.transport);
    el("go").onclick=()=>{
      const point=selected;
      if(point.dest.doorId)return visit(null,point.dest);
      close();leave();origin=null;
      p={...stops.air,x:point.x,z:point.z,yaw:0,height:74,pitch:-1.43};
      touch();describe();
    };
    el("follow").onclick=()=>{if(selected?.path)begin("custom",selected.path,selected.mode)};

    const loops=[el("ambience"),el("shower")];
    function ambience(){
      loops.forEach((v,i)=>{v.volume=(!sound||document.hidden)?0:i===+(weather==="rain")?(p.mode==="fly"?.14:.45):0});
    }
    function setWeather(id){
      close();weather=id;icon(el("weather"),id==="day"?"sun":id==="sunset"?"horizon":"cloud");
      for(const b of all("#skies button"))b.setAttribute("aria-pressed",b.id===id);
      ambience();dirty=true;
    }
    for(const b of all("#skies button"))b.onclick=()=>setWeather(b.id);
    async function toggleSound(){
      const b=el("sound");b.disabled=true;
      try{
        if(!context)context=new AudioContext();
        if(sound){sound=false;loops.forEach(v=>v.pause());await context.suspend()}
        else{
          await Promise.all([context.resume(),...loops.map(v=>v.play())]);
          audio=audio||await (globalThis.worldStreetSound??orchardSound)(context);
          wheel=wheel||worldWheel(context);
          sound=true;
        }
        dirty=true;
      }catch(e){
        sound=false;loops.forEach(v=>v.pause());await context?.suspend();
        note("Audio unavailable. "+e.message);
      }finally{
        b.disabled=false;ambience();
        icon(b,sound?"sound":"mute");
        b.setAttribute("aria-pressed",sound);b.title=sound?"Mute sound":"Enable sound";b.setAttribute("aria-label",b.title);
      }
    }
    el("sound").onclick=toggleSound;
    document.addEventListener("visibilitychange",()=>{
      last=0;ambience();
      if(sound){if(document.hidden)context.suspend();else context.resume()}
    });
    function zoom(amount){
      if(playing)leave();
      if(p.mode==="fly")p.height=clamp(p.height*Math.exp(amount),20,760);
      else p.fov=clamp(p.fov+amount*26,32,85);
      describe();dirty=true;
    }
    canvas.onwheel=e=>{e.preventDefault();zoom(clamp(e.deltaY*.0018,-.4,.4))};
    canvas.onpointerdown=e=>{
      if(playing)return;
      drag={x:e.clientX,y:e.clientY,id:e.pointerId,distance:0};
      canvas.setPointerCapture(e.pointerId);
    };
    canvas.onpointermove=e=>{
      if(!drag||drag.id!==e.pointerId)return;
      drag.distance+=hypot(e.clientX-drag.x,e.clientY-drag.y);
      const s=p.fov*.024/min(innerHeight,innerWidth);
      p.yaw-=(e.clientX-drag.x)*s;
      p.pitch=clamp(p.pitch+(e.clientY-drag.y)*s,-1.55,1.32);
      drag.x=e.clientX;drag.y=e.clientY;dirty=true;
    };
    canvas.onpointerup=e=>{
      if(!extended||playing||p.mode!=="fly"||!drag||drag.id!==e.pointerId||e.button!==0||
         drag.distance>5||el("hud").hidden)return;
      const hit=world.pick(e.clientX,e.clientY);
      if(!hit)return;
      if(!hit.door){note("No registered door here inside the playable area.");return}
      close();el("map").click();input.blur();
      choose(hit.door,"walk");
    };
    canvas.onlostpointercapture=()=>{drag=null};
    for(const [id,k] of [["forward","w"],["reverse","s"],["steerLeft","a"],["steerRight","d"],
                         ["climb","+"],["descend","-"],["boost","shift"],["brake"," "]] ){
      const b=el(id);
      b.onpointerdown=e=>{b.setPointerCapture(e.pointerId);keys.add(k)};
      b.onlostpointercapture=b.onpointercancel=()=>keys.delete(k);
    }
    const down=(...args)=>+args.some(key=>keys.has(key));
    addEventListener("keydown",e=>{
      const k=e.key.toLowerCase();
      if(k==="escape"){if(active)close();else if(el("hud").hidden)clean(false);else leave();return}
      if(e.metaKey||e.ctrlKey||e.altKey||e.target===input)return;
      if(k==="h"){if(!e.repeat)clean(!el("hud").hidden);return}
      if(/^[1234]$/.test(k)){if(!e.repeat)switchMode(["fly","walk","bike","drive"][+k-1]);return}
      if(k==="r"&&trail.status(p).active){if(!e.repeat)nextStop();return}
      if(k===" "&&playing){e.preventDefault();if(!e.repeat)el("pause").click();return}
      if(!["w","a","s","d","q","e","arrowup","arrowdown","arrowleft","arrowright","shift","+","=","-"," "].includes(k))return;
      if(e.target===el("scrub")&&k.startsWith("arrow"))return;
      e.preventDefault();
      // Arrival at the stall clears all held controls. A key that's still
      // physically down must not walk the player out of the closing shot.
      if(e.repeat)return;
      if(playing&&k!=="shift")leave();
      keys.add(k);
    });
    addEventListener("keyup",e=>keys.delete(e.key.toLowerCase()));
    addEventListener("blur",()=>{drag=null;keys.clear()});
    addEventListener("resize",()=>{resize();touch()});
    const reduced=matchMedia("(prefers-reduced-motion: reduce)");
    function tick(now){
      try{
        const raw=last?(now-last)*.001:0,dt=min(.09,raw);last=now;
        if(raw>0&&raw<1)average=average?average*.92+raw*.08:raw;
        if(++rateSamples===95){
          const desired=average>.08?.68:average>.046?.83:1;
          if(quality>desired){quality=desired;resize()}
        }
        if(playing){
          if(!paused){sample(elapsed+min(raw,.24)*rate);t+=dt}
        }else{
          t+=dt;
          if(!active?.panel.matches("#drawer")&&(keys.size||p.speed||p.flight||p.driving?.steer||p.driving?.braking)){
            origin=null;
            travel.step(p,{forward:down("w","arrowup")-down("s","arrowdown"),turn:down("d","arrowright")-down("a","arrowleft"),
              side:down("e")-down("q"),rise:down("+","=")-down("-"),fast:!!down("shift"),brake:!!down(" "),reduced:reduced.matches},dt);
            if(now-lastLabel>135||!p.speed){describe();lastLabel=now}
            dirty=true;
          }
        }
        if(!playing||!paused||dirty||world.stats.pending){
          const goal=trailGuide(dt);
          world.draw(p,t,weather,goal,!playing);frames++;
          if(dirty||now-mapTick>200){
            if(!el("hud").hidden)map(el("mini"),p,playing?.path);
            mapTick=now;dirty=false;
          }
          if(sound&&audio){
            const listen=p.mode==="fly"?{...p,x:5000}:p;
            audio.update(listen,world.sources(p));wheel(paused&&playing?{...p,speed:0}:p);ambience();
          }
        }
        requestAnimationFrame(tick);
      }catch(e){fail(e)}
    }
    // Read-only diagnostics support offline tests in the exported file.
    api.inspect=()=>({...p,doors:doors.length,edition:data.version,buildings:data.buildings.length,bays:world.bays,
      trail:trail.status(p),scenery:world.scenery,
      audio:sound?context.state:"off",weather,progress:playing?elapsed/playing.duration:0,paused:!!playing&&paused,
      journey:playing?.name,frames,fps:average?Math.round(1/average):0,quality,nearTiles:world.stats.nearTiles,
      resident:world.stats.resident,pending:world.stats.pending,loaded:world.stats.loaded,evicted:world.stats.evicted,
      draws:world.renderer.info.render.calls,triangles:world.renderer.info.render.triangles});
    el("hud").hidden=false;
    function locate(){
      const {id,door,missing}=plan.bookmark(location.hash,stops);
      visit(id,door);
      if(missing)note("This stop is outside the current district or unavailable in this edition.");
    }
    addEventListener("hashchange",locate);
    setWeather("day");resize();locate();tick(performance.now());
    if(!el("error").textContent){el("load").hidden=true;api.ready=true}
  }
  requestAnimationFrame(()=>{try{start()}catch(e){fail(e)}});
})();
