(() => {
  "use strict";
  const get=id=>document.getElementById(id);
  const T=globalThis.THREE;
  const canvas=get("scene");
  if (!canvas.getContext("webgl2",{antialias:true,alpha:true})) {
    get("error").hidden=false;
    return;
  }
  const models={};
  function model(id) {
    return models[id] ??= buildSolmara(id==="proposed"?solmara.atlas:{...solmara.atlas,...solmara.atlas.derivation},solmaraModel(solmara,solmaraHeights,id==="proposed"));
  }
  let country=model("proposed"),layer="physical";
  const {project}=country;
  let height=country.height;
  const viewer=miniatureView(canvas,get("landscape"),country,frame,updateCamera);
  const colours=["#ed561d","#2953d7"];
  let trips=carrowenJourneys("dry",country.terrain.access), elapsed=0, rate=1, playing=false;
  let pose, lastTick, animation, season="dry";
  const slider=get("time");
  const [hx,hz]=project(solmaraDetails.hospital);
  const gazetteer=new Map();
  const names=[...solmara.gazetteer.features].sort((a,b)=>a.properties.name.localeCompare(b.properties.name,"en"));
  const places=document.createElement("optgroup");
  places.label="All named places";
  for(const {properties:p,geometry} of names) {
    gazetteer.set(p.place_id,{...p,xy:project(geometry.coordinates)});
    places.append(new Option(p.name+" · "+p.district_name,p.place_id));
  }
  const reaches=new Map(solmara.atlas.rivers.features.map(f=>[f.properties.reach_id,f]));
  const rivers=new Map(), namesByRiver=document.createElement("optgroup");
  namesByRiver.label="Rivers";
  for(const item of [...solmara.riverIndex].sort((a,b)=>a.name.localeCompare(b.name,"en"))) {
    const id="river-"+item.source_id;
    const sections=item.reaches.map(key=>reaches.get(key));
    const points=sections.flatMap(f=>f.geometry.coordinates.map(project));
    const [west,north]=[0,1].map(i=>Math.min(...points.map(p=>p[i])));
    const [east,south]=[0,1].map(i=>Math.max(...points.map(p=>p[i])));
    const label=points[Math.floor(points.length/2)];
    rivers.set(id,{...item,sections,label,start:points[0],end:points.at(-1),centre:[(west+east)/2,(north+south)/2],
      span:Math.max(4,east-west+3.5),depth:Math.max(5,south-north+4.5)});
    namesByRiver.append(new Option(item.name,id));
  }
  get("area").append(places,namesByRiver);
  function frame(preset,w,h) {
    const phone=w<=760 && h>550;
    const inset=phone?0:h<=550?260:w<=1050||h<=680?290:355;
    const shiftX=inset/2- (phone?0:h<=550?45:24), shiftY=phone?(h<=700?23:64):-21;
    if (preset==="highlands") {
      const area=get("area").value;
      const site=gazetteer.get(area),river=rivers.get(area);
      if(river) {
        const [x,z]=river.centre;
        const narrow=w<=760 && h>550;
        const y=(height(...river.label)+height(x,z))/2;
        return {yaw:0,pitch:1.28,target:[x,y,z],shiftX,shiftY:narrow?83:16,
          scale:Math.min((w-inset-32)/river.span,(h-(narrow?335:135))/(river.depth+1.6))};
      }
      const [x,y,z,azimuth,tilt,span,depth]=site?
        [site.xy[0],height(...site.xy),site.xy[1],.62,.76,14,10]:{
        range:[22,2,1,1.32,.56,78,43],
        top:[0,0,0,0,Math.PI/2,147,130],
        cirque:[31,5.4,.5,1.17,.60,31,23],
        orvan:[42,1.4,11,.58,.72,28,21],
        valley:[-46,.6,-7.2,.36,.95,16,12],
        west:[2.8,.7,21,-.5,1.1,29,25],
        navaro:[52.5,.9,-35,-.3,1.15,30,28]
      }[area];
      const narrowRange=phone&&area==="range";
      return {yaw:narrowRange?.15:azimuth,pitch:narrowRange?.88:tilt,
        scale:Math.min((w-inset)/(narrowRange?46:span),(h-(phone?310:130))/(narrowRange?61:depth)),
        target:[x,y,z],shiftX,shiftY:phone?76:19};
    }
    if (preset==="country") return {yaw:phone?0:1.04,pitch:phone?.79:.54,scale:Math.min((w-inset)/(phone?155:170),(h-(phone?350:100))/110),
      target:[0,0,0],shiftX,shiftY};
    const wide=w>=1100 && h>=680;
    const yaw=phone?.32:1.15, pitch=phone?.88:wide?.51:.62;
    const across=phone?-4:-16, away=phone?18:4;
    return {yaw,pitch,shiftX,shiftY:wide?h*.06:shiftY,
      scale:phone?Math.min(w/32,(h-(h<=700?338:392))/43):
        wide?Math.min((w-inset)/60,h/54):Math.min((w-inset)/53,(h-105)/34),
      target:[hx+across*Math.cos(yaw)+away*Math.sin(yaw),0,hz-across*Math.sin(yaw)+away*Math.cos(yaw)]};
  }

  function box(group,colour,x,y,z,w,h,d) {
    const mesh=new T.Mesh(new T.BoxGeometry(w,h,d),new T.MeshStandardMaterial({color:colour}));
    mesh.position.set(x,y,z);
    group.add(mesh);
    return mesh;
  }
  const hospital=new T.Group();
  hospital.position.set(hx,height(hx,hz),hz);
  hospital.rotation.y=Math.PI/2;
  hospital.scale.setScalar(.85);
  viewer.scene.add(hospital);
  box(hospital,"#c4b998",0,-.2,0,2.1,.65,1.35);
  box(hospital,"#fffee9",0,.49,0,2,.8,1.1);
  box(hospital,"#4f7074",0,.92,0,2.1,.1,1.2);
  box(hospital,"#fffee9",.08,.93,0,.99,.96,.96);
  box(hospital,"#ce3926",.08,1.425,0,.74,.05,.22);
  box(hospital,"#ce3926",.08,1.425,0,.22,.05,.74);
  box(hospital,"#ce3926",.08,1.14,.49,.42,.13,.04);
  box(hospital,"#ce3926",.08,1.14,.49,.13,.42,.04);
  for (const z of [-.54,.54]) box(hospital,"#447785",0,.58,z,1.86,.24,.055);
  for (const z of [-.32,-.1,.12,.34]) box(hospital,"#447785",1,.53,z,.05,.24,.14);
  const boat=new T.Group();
  boat.scale.setScalar(1.46);
  viewer.scene.add(boat);
  box(boat,"#153f70",0,.16,0,.78,.29,1.95);
  box(boat,"#fffcdd",0,.33,0,.82,.16,1.9);
  box(boat,"#f8f6e8",0,.54,.08,.65,.42,1.28);
  box(boat,"#164977",0,.62,.08,.69,.14,1.31);
  box(boat,"#fbfff4",0,.8,.08,.74,.12,1.49);
  box(boat,"#e85f25",0,.99,.45,.28,.35,.28);
  box(boat,"#223849",0,1.17,.45,.28,.05,.28);
  for (const sign of [-1,1]) {
    for (let i=0;i<4;i++) box(boat,"#fffde5",sign*.35,.62,-.52+i*.3,.03,.14,.035);
  }
  const wake=new T.Group();
  boat.add(wake);
  for (const sign of [-1,1]) {
    for (let n=0;n<6;n++) {
      const foam=box(wake,"#c0f9f0",sign*(.42+.115*n),.01,.35+.39*n,.095-n*.009,.02,.46-n*.034);
      foam.rotation.y=sign*.29;
    }
  }
  const walkers=colours.map(colour=>{
    const walker=new T.Group();
    walker.scale.setScalar(1.52);
    viewer.scene.add(walker);
    const head=new T.Mesh(new T.SphereGeometry(.21,12,8),new T.MeshStandardMaterial({color:"#a26542"}));
    head.position.y=1.09;
    walker.add(head);
    box(walker,colour,0,.69,0,.42,.55,.3);
    box(walker,"#ffce67",0,1.26,-.05,.48,.13,.49);
    box(walker,"#29374c",0,.78,.21,.33,.41,.19);
    for(const sign of [-1,1]) {
      box(walker,colour,sign*.25,.69,0,.14,.4,.15);
      box(walker,"#263349",sign*.11,.23,sign*.055,.15,.46,.18);
    }
    return walker;
  });

  function tag(name,style) {
    const label=document.createElement("div");
    label.className="tag "+style;
    label.append(document.createElement("i"),name);
    get("labels").append(label);
    return label;
  }
  const starts=trips.map((t,i)=>{
    const label=tag(t.name,"");
    label.style.setProperty("--paint",colours[i]);
    return label;
  });
  const hospitalLabel=tag("Carrowen","hospital");
  const district=document.createElement("span");
  district.textContent="District Hospital";
  hospitalLabel.append(district);
  const towns=country.settlements.filter(s=>["Navaro","Marindi","Lydessa","Nor Village","Pyr Village"].includes(s.name))
    .map(s=>({...s,label:tag(s.name,"town")}));
  const peaks=solmaraHeights.filter(p=>[2470,3000,2410].includes(p[2]))
    .map(p=>({point:project(p),label:tag(p[2].toLocaleString("en")+" m","peak")}));
  const selected=tag("","village"),riverLabel=tag("","lake");
  const sourceTag=tag("","village headwater"),outletTag=tag("","village receiving");
  const regions={
    range:[],top:["Navaro","Marindi","Nor Village","Pyr Village"],
    cirque:["Telan","Dunur"],orvan:["Orvan","Carrowen Harbour"],
    valley:["Marindi","Lake Indara","Talmera"],west:["Osnor","Lydessa"],
    navaro:["Navaro","Torreval","Serano"]
  };
  const features=solmara.gazetteer.features.filter(f=>Object.values(regions).flat().includes(f.properties.name))
    .map(f=>({name:f.properties.name,point:project(f.geometry.coordinates)}));
  features.push({name:"Lake Indara",point:[-47.4,-7.3]});
  for(const f of features) f.label=tag(f.name,f.name==="Lake Indara"?"lake":"village");
  function place(label,x,z,offset,clearance=0,nudge=0) {
    const [left,top]=viewer.screen(x,height(x,z),z);
    label.style.left=left+"px";
    label.style.top=(top-offset)+"px";
    label.style.setProperty("--leader",Math.max(3,offset-clearance)+"px");
    const margin=label.offsetWidth/2+6;
    const dx=Math.max(margin-left,Math.min(pose.width-margin-left,nudge));
    label.style.setProperty("--nudge",(Math.abs(dx)<margin-8?dx:0)+"px");
  }

  function updateCamera(camera) {
    pose=camera;
    get("north").firstElementChild.style.transform="rotate("+(camera.yaw*180/Math.PI)+"deg)";
    const all=camera.preset==="country", mountains=camera.preset==="highlands";
    for (const id of ["country","routes","highlands"]) get(id).setAttribute("aria-pressed",id===camera.preset);
    document.body.classList.toggle("relief",mountains);
    get("mountains").hidden=!mountains;
    get("tracks").style.display=mountains?"none":"";
    viewer.scene.visible=!mountains;
    const area=get("area").value;
    for (const [i,{point,label}] of peaks.entries()) {
      label.hidden=!mountains || !(area==="range" || area==="cirque"&&i===1);
      if (!label.hidden) place(label,...point,29);
    }
    const site=gazetteer.get(area),river=rivers.get(area);
    riverLabel.hidden=!mountains || !river || !country.terrain.proposed;
    if(!riverLabel.hidden) {
      riverLabel.textContent=river.name;
      place(riverLabel,...river.label,36);
    }
    sourceTag.hidden=outletTag.hidden=riverLabel.hidden || layer!=="drainage";
    if(!sourceTag.hidden) {
      sourceTag.textContent="Source · "+Math.round(river.from_m)+" m";
      outletTag.textContent={mouth:"Sea",confluence:"Confluence",lake_inlet:"Lake inlet"}[river.end_kind];
      place(sourceTag,...river.start,24);
      place(outletTag,...river.end,24);
      // The centre label takes precedence at small scales and after panning.
      const bounds=[get("story"),get("tools"),riverLabel].map(el=>el.getBoundingClientRect());
      for(const label of [sourceTag,outletTag]) {
        const box=label.getBoundingClientRect();
        label.hidden=box.top<4 || box.left<4 || box.right>pose.width-4 || box.bottom>pose.height-6 ||
          bounds.some(b=>box.left<b.right+6 && b.left<box.right+6 && box.top<b.bottom+6 && b.top<box.bottom+6);
        if(!label.hidden) bounds.push(box);
      }
    }
    selected.hidden=!mountains || !site;
    if(!selected.hidden) {
      selected.textContent=site.name;
      place(selected,...site.xy,35);
    }
    for (const {name,point,label} of features) {
      label.hidden=!mountains || !regions[area]?.includes(name);
      if (!label.hidden) place(label,...point,22);
    }
    country.show(mountains?layer:"physical",season==="rainy",camera.pixels);
    const compact=camera.width<=1100 || camera.height<=550;
    district.hidden=compact;
    for (const {x,z,label,name} of towns) {
      label.hidden=!all || (camera.width<=760 && ["Pyr Village","Lydessa"].includes(name));
      if (!label.hidden) place(label,x,z,19);
    }
    starts.forEach((s,i)=>{
      s.hidden=all||mountains;
      const clearance=2*camera.pixels*Math.cos(camera.pitch);
      place(s,...project(trips[i].points[0]),clearance+19,clearance);
    });
    const clearance=1.4*camera.pixels*Math.cos(camera.pitch);
    hospitalLabel.hidden=mountains;
    place(hospitalLabel,hx,hz,clearance+(all||compact?18:48),clearance,all?0:compact?13:32);
    drawRoutes();
  }
  function drawRoutes() {
    const all=pose.preset==="country";
    if(pose.preset==="highlands") {
      const river=rivers.get(get("area").value);
      const shown=river && country.terrain.proposed && layer==="drainage";
      const overlay=get("tracks");
      overlay.style.display=shown?"":"none";
      overlay.replaceChildren();
      if(!shown) return;
      const svg=(tag,attrs)=>{
        const element=document.createElementNS("http://www.w3.org/2000/svg",tag);
        for(const [key,value] of Object.entries(attrs)) element.setAttribute(key,value);
        overlay.append(element);
        return element;
      };
      // The ordered reach line is the flow direction. Stop at lake inlets and
      // restart at outlets instead of drawing a fictional channel over a lake.
      let spacing=65;
      for(const f of river.sections) {
        const line=f.geometry.coordinates.map(p=>project(p));
        const points=line.map(([x,z])=>viewer.screen(x,height(x,z)+.015,z));
        const d=points.map(([x,y],i)=>(i?"L":"M")+x.toFixed(2)+" "+y.toFixed(2)).join("");
        const dormant=f.properties.season==="intermittent" && season==="dry";
        for(const [stroke,width] of [["#fff8df",9],["#006486",5.5]]) {
          const path=svg("path",{d,stroke,"stroke-width":width});
          if(dormant) path.setAttribute("stroke-dasharray","5 10");
        }
        if(!dormant) for(let i=1;i<points.length;i++) {
          const [a,b]=points[i-1],[x,y]=points[i], dx=x-a,dy=y-b;
          const length=Math.hypot(dx,dy);
          while(spacing<length) {
            const u=a+dx*spacing/length,v=b+dy*spacing/length;
            const angle=Math.atan2(dy,dx)*180/Math.PI;
            svg("path",{class:"flow-arrow",d:"M-6 -5 L1 0 L-6 5",stroke:"#004a66",
              "stroke-width":5,transform:"translate("+u+" "+v+") rotate("+angle+")"});
            svg("path",{d:"M-6 -5 L1 0 L-6 5",stroke:"#fff8df","stroke-width":2.5,
              transform:"translate("+u+" "+v+") rotate("+angle+")"});
            spacing+=105;
          }
          spacing-=length;
        }
      }
      for(const [x,z] of [river.start,river.end]) {
        const [cx,cy]=viewer.screen(x,height(x,z)+.015,z);
        svg("circle",{class:"river-end",cx,cy,r:6.5,stroke:"#fff8df",fill:"#075b74","stroke-width":3});
      }
      return;
    }
    let paths="";
    trips.forEach((trip,i)=>{
      // Sample the surface at short intervals before projecting into the overlay.
      const points=trip.points.map(project);
      let path="";
      for (let j=1;j<points.length;j++) {
        const [x,z]=points[j-1], [u,v]=points[j];
        const steps=Math.ceil(Math.hypot(u-x,v-z)*7);
        for(let k=j===1?0:1;k<=steps;k++) {
          const a=x+(u-x)*k/steps,b=z+(v-z)*k/steps;
          const [sx,sy]=viewer.screen(a,height(a,b)+.07,b);
          path+=(path?"L":"M")+sx.toFixed(1)+" "+sy.toFixed(1);
        }
      }
      const width=all?2.3:pose.width<760?3.5:5;
      const [x,z]=points[0], [a,b]=viewer.screen(x,height(x,z),z);
      paths+='<path d="'+path+'" stroke="#fffdf3" stroke-width="'+(width+3)+'"/>'+
        '<path d="'+path+'" stroke="'+colours[i]+'" stroke-width="'+width+'"/>'+
        '<circle cx="'+a+'" cy="'+b+'" r="'+(width+3)+'" fill="'+colours[i]+'" stroke="white" stroke-width="3"/>';
    });
    get("tracks").innerHTML=paths;
  }

  const clock=t=>String(8+Math.floor(t/60)).padStart(2,"0")+":"+String(Math.floor(t)%60).padStart(2,"0");
  const duration=t=>Math.floor(t/60)+"h "+String(t%60).padStart(2,"0")+"m";
  function display() {
    const total=+slider.max;
    slider.value=Math.floor(elapsed);
    slider.style.setProperty("--fill",100*elapsed/total+"%");
    get("clock").value=clock(elapsed);
    slider.setAttribute("aria-valuetext",clock(elapsed));
    get("result").hidden=elapsed<total;
    get("question").hidden=elapsed>=total;
    trips.forEach((trip,i)=>{
      const sample=trip.at(elapsed);
      const [x,z]=project(sample.position);
      const state=sample.state;
      const walker=walkers[i];
      walker.visible=state==="walking"||state==="waiting";
      walker.rotation.y=-sample.heading;
      walker.position.set(x,height(x,z)+.06,z);
      for (const leg of walker.children.slice(4)) {
        const swing=state==="walking"?Math.sin(elapsed*1.6)*Math.sign(leg.position.x):0;
        leg.rotation.x=(leg.position.y<.4?.55:-.44)*swing;
      }
      if (i===1) {
        const sailing=state==="sailing";
        const before=sample.progress<.5;
        const [a,b]=sailing?[x,z]:project(trip.landings[before?0:1]);
        boat.position.set(a+(sailing?0:1.2),.07+(sailing?height(a,b):0),b+(sailing?0:before?-1.35:1.45));
        boat.rotation.y=sailing?-sample.heading:-.6;
        wake.visible=sailing;
      }
      const label=get(trip.mode).querySelector(".stats small");
      label.textContent=elapsed===0?"Arrives "+clock(trip.minutes):
        state==="arrived"?"Arrived "+clock(trip.minutes):
        ({walking:"Walking",waiting:"Waiting",sailing:"Sailing"})[state];
    });
    viewer.paint();
  }
  function play(value) {
    if (value && elapsed>=+slider.max) elapsed=0;
    if (playing===value) return;
    playing=value;
    const button=get("play");
    button.classList.toggle("playing",value);
    button.title=value?"Pause journeys":"Play journeys";
    button.setAttribute("aria-label",button.title);
    if (value) {
      lastTick=performance.now();
      animation=requestAnimationFrame(tick);
    } else cancelAnimationFrame(animation);
  }
  function tick(now) {
    if (!playing) return;
    elapsed=Math.min(+slider.max,elapsed+Math.min(250,now-lastTick)*.012*rate);
    lastTick=now;
    display();
    if (elapsed>=+slider.max) play(false);
    else animation=requestAnimationFrame(tick);
  }
  function setSeason(next) {
    country.show(pose.preset==="highlands"?layer:"physical",next==="rainy",pose.pixels);
    if (season!==next) viewer.rain(next==="rainy");
    season=next;
    trips=carrowenJourneys(season,country.terrain.access);
    for (const id of ["dry","rainy"]) {
      get(id).setAttribute("aria-pressed",id===season);
      get("map-"+id).setAttribute("aria-pressed",id===season);
    }
    updateKey();
    const total=Math.max(...trips.map(t=>t.minutes));
    slider.max=total;
    elapsed=Math.min(total,elapsed);
    const ticks=[0];
    for(let i=120;i<total-60;i+=120) ticks.push(i);
    ticks.push(total);
    get("player").querySelector(".times").innerHTML=ticks.map(n=>
      '<span style="left:'+100*n/total+'%">'+clock(n)+'</span>').join("");
    get("result").innerHTML="The traveller from Pyr Village arrived <b>"+
      duration(trips[0].minutes-trips[1].minutes)+" earlier</b> despite the longer route.";
    trips.forEach(t=>{
      const row=get(t.mode);
      row.querySelector("small").textContent=(t.mode==="foot"?"On foot":"By ferry")+" · "+t.distanceKm.toFixed(1)+" km";
      row.querySelector(".stats b").textContent=duration(t.minutes);
    });
    drawRoutes();
    display();
  }
  function updateKey() {
    const {water,towers,access,proposed}=country.terrain;
    const legend=items=>'<div class="legend">'+items.map(([c,t])=>
      '<span><i style="--swatch:'+c+'"></i>'+t+'</span>').join("")+'</div>';
    const key=get("key");
    get("map-season").hidden=!["drainage","transport"].includes(layer);
    if(layer==="mobile") {
      key.innerHTML=legend([["#287b78","Reliable 4G"],["#edb451","Patchy 4G"],["#aa7359","Calls & SMS"],["#958ba7","No signal"]])+
        (proposed?"<b>"+towers.length+" illustrative masts.</b> Ridges block some paths. ":"<b>26 earlier areas.</b> ")+
        "Grey land is unclassified.";
    } else if(layer==="transport") {
      key.innerHTML=legend([["#913b25","Main road"],["#ffb343","Local road"],["#8c2758","Footpath"],["#deeaf7","Ferry"]])+
        (access?"<b>"+access.crossings.filter(c=>c.kind==="footbridge").length+" footbridges</b> on the fitted trails. ":"Earlier alignments. ")+
        (season==="rainy"?"Osnor to Lydessa is closed to vehicles. Walkers can pass.":"Osnor to Lydessa is open to vehicles.");
    } else if(layer==="drainage") {
      const mouths=water&&new Set(water.rivers.filter((r,i)=>season==="rainy"||!water.seasonal[i])
        .map(r=>country.terrain.index(...r.at(-1))).filter(k=>water.downstream[k]===-1)).size;
      key.innerHTML=water?"<b>"+mouths+" river mouths.</b> "+(season==="rainy"?
        "Seasonal streams now flow, including on Pyr.":"Only perennial channels are shown. Both lakes drain to sea."):
        "The earlier rivers and lakes follow the original map. Some channels end inland.";
    } else {
      const area=get("area").value;
      const descriptions={
        range:"<b>Three peaks and two passes.</b> Five highland villages sit on small terraces, accessible only on foot.",
        cirque:"<b>Two ravines, one outlet.</b> Streams split around a surviving spur and meet below the eastern cliffs.",
        top:"<b>Three volcanic islands.</b> The wetter east gives way to drier farmland beyond the main divide.",
        valley:"<b>Lake Indara.</b> Irrigated fields spread over the drier western plain around Marindi.",
        orvan:"<b>Orvan.</b> A footpath descends to the coast road above Carrowen Harbour.",
        west:"<b>West Coast Road.</b> A narrow strip of land carries the road between the mountains and the sea.",
        navaro:"<b>Navaro.</b> Main roads connect the capital and its port to towns along the eastern coast."
      };
      key.innerHTML=proposed?(descriptions[area]??""):"<b>Earlier relief.</b> The original 1,752 elevation cells form a high plateau across the interior.";
    }
    const river=rivers.get(get("area").value);
    if(river) {
      const summary=document.createElement("div");
      summary.className="site";
      const end={mouth:"sea",confluence:"confluence",lake_inlet:"lake"}[river.end_kind];
      const dry=river.sections.some(f=>f.properties.season==="intermittent") && season==="dry";
      summary.textContent=river.name+" · "+river.length_km.toFixed(2)+" km"+(river.via?" via "+river.via:"")+
        " · "+Math.round(river.from_m)+" m to "+end+" · "+river.basin_id;
      if(layer==="drainage" || layer==="physical") {
        key.replaceChildren();
        key.append(summary);
        key.append(!proposed?"The earlier map shows the original channels. Select Current to trace this river.":
          dry?"Dashes mark seasonal sections. Switch to Rainy to follow the full channel.":
          "Arrows show the direction of flow. "+(river.via?"The course resumes at the lake outlet.":"Follow the river from its source to the "+end+"."));
      } else key.append(summary);
    }
    const here=gazetteer.get(get("area").value);
    if(here) {
      const grid=country.terrain;
      const k=grid.index(...here.xy);
      const levels=["Unclassified","No signal","Calls and SMS","Patchy 4G","Reliable 4G"];
      const h=Math.round(grid.elevation(...here.xy)).toLocaleString("en");
      const summary=document.createElement("div");
      summary.className="site";
      summary.textContent=here.name+" · "+h+" m · "+levels[grid.coverage[k]]+" · "+here.commune_code;
      if(layer==="physical") key.replaceChildren();
      key.append(summary);
    }
  }
  for(const button of get("layers").children) button.onclick=()=>{
    layer=button.id;
    for(const b of get("layers").children) b.setAttribute("aria-pressed",b===button);
    updateKey();
    viewer.setCountry(country);
  };
  get("area").onchange=()=>{
    if(rivers.has(get("area").value)) get("drainage").click();
    updateKey();
    viewer.reset("highlands");
  };
  updateKey();
  for(const id of ["dry","rainy"]) get(id).onclick=get("map-"+id).onclick=()=>setSeason(id);
  for (const id of ["original","proposed"]) get(id).onclick=()=>{
    const next=model(id);
    if (height===next.height) return;
    country=next;
    height=next.height;
    trips=carrowenJourneys(season,country.terrain.access);
    updateKey();
    hospital.position.y=height(hx,hz);
    get("original").setAttribute("aria-pressed",id==="original");
    get("proposed").setAttribute("aria-pressed",id==="proposed");
    viewer.setCountry(next);
    setSeason(season);
    if(pose.preset==="highlands" && gazetteer.has(get("area").value)) viewer.reset("highlands");
  };
  get("play").onclick=()=>play(!playing);
  get("speed").onclick=e=>{
    rate=rate===4?1:rate*2;
    e.currentTarget.textContent=rate+"×";
  };
  get("reset").onclick=()=>{play(false);elapsed=0;display();};
  slider.oninput=()=>{play(false);elapsed=+slider.value;display();};
  get("country").onclick=()=>viewer.reset("country");
  get("highlands").onclick=()=>{play(false);viewer.reset("highlands");};
  get("routes").onclick=()=>viewer.reset("routes");
  get("zoom-in").onclick=()=>viewer.magnify(1.25);
  get("zoom-out").onclick=()=>viewer.magnify(.8);
  get("home").onclick=()=>viewer.reset();
  get("north").onclick=()=>viewer.rotate(-pose.yaw,0);
  get("info").onclick=()=>get("details").showModal();
  document.addEventListener("keydown",event=>{
    if (event.code==="Space" && !event.repeat && pose.preset!=="highlands" && !get("details").open && !event.target.closest("button")) {
      event.preventDefault();
      play(!playing);
    }
  });
  viewer.reset(location.hash==="#highlands"?"highlands":"routes");
  setSeason("dry");
  canvas.dataset.ready="";
})();
