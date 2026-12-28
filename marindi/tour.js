(() => {
  const get=id=>document.getElementById(id);
  const canvas=get("view"),frame=get("frame"),loading=get("loading");
  let scene;
  try {
    scene=MarindiScene(canvas);
  } catch(e) {
    loading.textContent="The model could not start. Open the complete tour in a browser with WebGL 2 enabled.";
    throw e;
  }
  const {flight,valley}=scene;
  const {chapters,duration}=flight;
  const slider=get("time"),play=get("play");
  let playing=false,time=0,speed=1,last,animation,chapter=-1;
  slider.max=duration;
  function draw(){
    const next=scene.draw(time);
    slider.value=time;
    slider.style.setProperty("--p",time/duration*100+"%");
    const clock=s=>"0:"+String(Math.floor(s)).padStart(2,"0");
    get("clock").innerHTML=clock(time)+"<span> &nbsp;/&nbsp; "+clock(duration)+"</span>";
    if(next!==chapter){
      chapter=next;
      const item=chapters[chapter];
      frame.classList.toggle("at-stall",chapter===chapters.length-1);
      get("notes").querySelector("span").textContent=chapter===chapters.length-1?"Follow the beans":"Field notes";
      get("kicker").textContent=item.place;
      document.querySelector("h1").textContent=item.title;
      [...get("chapters").children].forEach((el,i)=>{
        if(i===next)el.setAttribute("aria-current","step");
        else el.removeAttribute("aria-current");
      });
    }
  }
  function run(playingNext){
    cancelAnimationFrame(animation);
    playing=playingNext;
    if(playing){
      resume();
      if(time>=duration)time=0;
      last=performance.now();
      animation=requestAnimationFrame(tick);
    }
    get("playIcon").setAttribute("d",playing?"M5 4h5v16H5zm9 0h5v16h-5z":"M6 3v18l15-9Z");
    play.setAttribute("aria-label",playing?"Pause":time>=duration?"Replay":"Play");
  }
  function tick(now) {
    if(!playing)return;
    time=Math.min(duration,time+Math.min(.2,Math.max(0,(now-last)/1000))*speed);
    // The range control rounds to its nearest step. End playback in the same
    // frame as the thumb reaches the end, even on high refresh rate screens.
    if(duration-time<Number(slider.step)*.5)time=duration;
    last=now;
    draw();
    if(time>=duration)run(false);
    else animation=requestAnimationFrame(tick);
  }
  function resume() {
    scene.reset();
    get("return").hidden=true;
  }
  function seek(t){
    resume();
    time=Math.min(duration,Math.max(0,t));
    if(!playing)play.setAttribute("aria-label",time>=duration?"Replay":"Play");
    draw();
  }
  const titles=["Valley","Lake Indara","North bank","Market Square","Market Hall","Stall 12"];
  chapters.forEach((c,i)=>{
    const b=document.createElement("button");
    b.textContent=titles[i];
    b.title=c.title;
    b.dataset.no=String(i+1).padStart(2,"0");
    b.onclick=()=>seek(c.time);
    get("chapters").append(b);
    const dot=document.createElement("i");
    dot.style.left=100*c.time/duration+"%";
    get("markers").append(dot);
  });
  get("previous").onclick=()=>seek(chapters[Math.max(0,chapter-1)].time);
  get("next").onclick=()=>seek(chapters[chapter+1]?.time??duration);
  play.onclick=()=>run(!playing);
  get("speed").onclick=e=>{
    speed=speed===1?1.5:speed===1.5?2:speed===2?.5:1;
    e.currentTarget.textContent=speed+"×";
  };
  slider.oninput=()=>{run(false);seek(+slider.value)};
  get("return").onclick=()=>run(true);
  const enter=()=>{run(false);get("return").hidden=false};
  let drag=null;
  canvas.onpointerdown=e=>{
    canvas.setPointerCapture(e.pointerId);
    drag={x:e.clientX,y:e.clientY,moved:false};
  };
  canvas.onpointermove=e=>{
    if(!drag){
      canvas.style.cursor=scene.overBeans(e.offsetX,e.offsetY)?"pointer":"";
      return;
    }
    const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
    if(!drag.moved && Math.abs(dx)+Math.abs(dy)<3) return;
    if(!drag.moved)enter();
    drag={x:e.clientX,y:e.clientY,moved:true};
    scene.pan(dx,dy);draw();
  };
  canvas.onpointerup=e=>{
    if(!drag?.moved) {
      if(frame.hidden)frame.hidden=false;
      else if(scene.overBeans(e.offsetX,e.offsetY))openBook();
      else run(!playing);
    }
    drag=null;
  };
  canvas.onpointercancel=()=>{drag=null};
  canvas.onwheel=e=>{e.preventDefault();enter();scene.zoom(e.deltaY);draw()};
  get("clean").onclick=()=>frame.hidden=true;
  const book=get("book");
  function openBook(){
    run(false);
    const {site,owner,business,stall,consignment:journey}=valley;
    const farm=solmaraCountry.people.find(p=>p.id===journey[0].personId);
    const origin=solmaraCountry.sites.find(s=>s.id===journey[0].siteId);
    get("note").textContent="The beans on Elvessa’s counter came from "+farm.name+"’s farm in "+origin.place+".";
    get("consignment").replaceChildren(...journey.map(event=>{
      const location=solmaraCountry.sites.find(s=>s.id===event.siteId);
      const li=document.createElement("li"), heading=document.createElement("strong");
      const date=new Date(event.date+"T00:00:00Z");
      heading.textContent=date.toLocaleDateString("en-GB",{day:"numeric",month:"short",timeZone:"UTC"})+" · "+location.name;
      li.append(heading,event.event);
      return li;
    }));
    const rows=[["Market",site.name],["Address",stall.address],["Trader",owner.name],["Business",business.name],["Premises",stall.unit+" · "+stall.id],["Operator",site.operatorName]];
    get("records").replaceChildren(...rows.flatMap(row=>row.map((v,i)=>{
      const el=document.createElement(i?"dd":"dt");el.textContent=v;return el;
    })));
    book.showModal();
  }
  get("notes").onclick=openBook;
  get("expand").hidden=!document.fullscreenEnabled;
  get("expand").onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
  document.addEventListener("keydown",e=>{
    if(book.open||e.altKey||e.ctrlKey||e.metaKey)return;
    const k=e.key.toLowerCase();
    if(k==="h") frame.hidden=!frame.hidden;
    if(k==="escape"){frame.hidden=false;resume();draw()}
    if(k===" " && !e.target.closest("button")){e.preventDefault();run(!playing)}
    if(k==="arrowleft"||k==="arrowright"){e.preventDefault();seek(time+(k==="arrowright"?1:-1))}
    if(["w","a","s","d"].includes(k)){
      enter();scene.step((k==="d")-(k==="a"),(k==="s")-(k==="w"));draw();
    }
  });
  window.addEventListener("resize",()=>{scene.resize();draw()});
  document.addEventListener("visibilitychange",()=>{if(document.hidden)run(false)});
  scene.resize();draw();
  canvas.dataset.ready="";
  loading.hidden=true;
})();
