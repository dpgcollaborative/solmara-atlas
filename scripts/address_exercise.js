// Presentation helpers for the offline register. Nothing here edits a record.
const housingExamples = {
  tower:["ST-0649","D-0649-15062","Navaro · Apartments"],
  fringe:["ST-0649","D-0649-12971","Navaro · Western extension"],
  shops:["ST-0649","D-0649-198873","Navaro · Shop and home"],
  ridge:["ST-0904","D-0904-16574","Orvan · Terrace house"],
  island:["ST-0739","D-0739-101919","Pyr Village · Open sides"],
  coast:["ST-0907","D-0907-16616","Marovel · Raised home"],
  farm:["LC-010202-01","D-010202-01-101059","Felo · Farmhouse"]
};
function elevationFor(id,profile) {
  const panel=$(id);
  const c=panel.getContext("2d");
  c.setTransform(2,0,0,2,0,0);
  window.elevation(c,profile);
}

function showFabric(door,building) {
  const [,, ,use,floors,roof,year,,profile]=building;
  $("fabric").hidden=!profile;
  if (!profile) return;
  const [kind,form,wall,base,finish,detail,roofYear,original,addition,setting]=profile;
  const seed=data.lots[door.b].seed;
  elevationFor("portrait",{kind,form,wall,base,finish,detail,roof,floors,seed,setting});
  $("styleName").textContent=pretty(kind)+" · "+floors+" storey"+(floors===1?"":"s");
  const wallName={sheet:"Sheet cladding",open:"Open sides",woven:"Woven panels",timber:"Timber walls",masonry:"Masonry walls"}[wall];
  const baseName={slab:"Slab",stone:"Stone base",piers:"Piers"}[base];
  const fitting={patched:"Patched sheets",veranda:"Veranda",awning:"Shop awning",tank:"Water tank",vent:"Ridge vent",solar:"Solar panels"}[detail];
  $("form").textContent=pretty(roof)+" · "+pretty(form)+" roof"+(fitting?" · "+fitting:"");
  $("fabricInfo").textContent=wallName+" · "+baseName;
  $("past").replaceChildren();
  const events=[[year,"Built with "+({metal:"sheet metal",concrete:"a concrete slab",tile:"tiles",thatch:"thatch"}[original])+" overhead"]];
  if (addition) events.push([addition,"Side wing added"]);
  if (roofYear>year) events.push([roofYear,original===roof?"Roof renewed":"New "+roof+" roof"]);
  for (const [date,event] of events.sort((a,b)=>a[0]-b[0])) {
    append($("past"),"dt",date);append($("past"),"dd",event);
  }
  $("history").open=false;
  $("historyTitle").textContent="Building history · "+year;
  $("siteVisit").hidden=!data.site;
  $("profileZone").textContent=({city:"City",port:"Port district",island:"Outer island",highland:"Highland",extension:"Urban fringe",suburb:"Peri-urban",farm:"Smallholder area",irrigated:"Irrigated valley",town:"Market town",coastal:"Coastal area"})[setting];
}

const shelters={
  tent:["Family tent","A fabric flysheet over a ridge frame with guy lines. The drawing shows a 4 × 4 m pad."],
  tarp:["Sheeted frame","A tarpaulin secured over poles with battens and ties. This uses a lighter kit than a complete tent."],
  core:["Transitional shelter","A timber frame with a sheet-metal roof replaces the emergency cover on the same pad."],
  water:["Water point","A shared tank and tap stand near the entrance to the site."],
  wash:["Wash facilities","A shared block at the far end of the footpath. The layout makes no assumption about service capacity."]
};
const phaseNames={baseline:"Before the storm",initial:"Emergency shelter",recovery:"Rebuilding",closed:"Site closed"};
let exercise=false, activePads=[], returnAddress=null;
function focusSite() {
  const box=bounds([...data.site.outline,...data.site.path]);
  const fitX=(width-125)/Math.max(14,box.right-box.left);
  const fitY=(height-140)/Math.max(14,box.top-box.bottom);
  zoom=Math.min(19,fitX,fitY);
  cx=(box.left+box.right)/2+18/zoom;
  cy=(box.top+box.bottom)/2+10/zoom;
  changeMode("exercise");
}
function leaveSite() {
  exercise=false;activePads=[];returnAddress=null;
  $("exercise").hidden=$("exerciseBadge").hidden=true;
}
function startSite(phase) {
  if (selected) returnAddress=[selected,$("unit").value];
  exercise=true;selected=null;
  $("record").hidden=$("mail").hidden=$("key").hidden=true;
  $("exercise").hidden=$("exerciseBadge").hidden=false;
  $("siteName").textContent=place.name;
  $("phase").replaceChildren(...Object.entries(data.site.phases).map(([k,date])=>option(date+" · "+phaseNames[k],k)));
  $("phase").value=Object.hasOwn(phaseNames,phase)?phase:"initial";
  showStatus("");
  setPhase();
  focusSite();
  $("panel").scrollTop=0;
}
function setPhase() {
  const phase=$("phase").value;
  const site=data.site;
  activePads=site.pads.map(([id,first,next,ring],i)=>({id,ring,i,kind:phase==="initial"?first:phase==="recovery"?next:"removed"})).filter(p=>p.kind!=="removed");
  const count=activePads.filter(p=>!["water","wash"].includes(p.kind)).length;
  $("siteCount").textContent=count+" shelter"+(count===1?"":"s")+(count?" · 1 water point · 1 wash block":"");
  $("siteStatus").textContent=({
    baseline:"Open ground in the January register. Advance the date to compare a temporary site with the surrounding homes.",
    initial:"A fictional storm prompts a short stay near a local approach. Other households may stay with relatives or use existing buildings.",
    recovery:"Some pads have been cleared. The remaining shelters have timber frames and sheet roofs. A roof alone cannot tell you whether a stay is temporary.",
    closed:"The site has been cleared. This says nothing about where a particular household lives."
  })[phase];
  $("exerciseBadge").textContent="Exercise · "+site.phases[phase];
  $("pad").replaceChildren(...activePads.map(p=>option(String(p.i+1).padStart(2,"0")+" · "+shelters[p.kind][0],p.id)));
  $("padPanel").hidden=!count;
  if(count) $("pad").selectedIndex=1;
  history.replaceState(null,"","#"+place.id+"/shelter/"+phase);
  showPad();
}
function showPad() {
  const pad=activePads[$("pad").selectedIndex];
  if (pad) {
    const setting=data.buildings.find(b=>b[8])?.[8][9];
    elevationFor("padView",{kind:pad.kind,seed:noise(pad.i,2),setting});
    $("padNote").textContent=shelters[pad.kind][1];
  }
  redraw();
}
function sitePick(u,v) {
  const x=cx+(u-width/2)/zoom,y=cy-(v-height/2)/zoom;
  return activePads.find(p=>inside(x,y,p.ring));
}
function drawSite() {
  if(!exercise || !activePads.length) return;
  const site=data.site;
  ctx.save();
  trace(site.outline,true);paint("#e9d8b8");stroke("#926e46",1.3,[5,3]);
  trace(site.path);stroke("#b49b77",2*zoom);stroke("#fff1d2",1.7*zoom);
  for (const p of activePads) {
    const [x,y,a,b]=p.ring,mx=(x+a)/2,my=(y+b)/2;
    const [u,v,w,h]=site.path;
    const t=Math.max(0,Math.min(1,((mx-u)*(w-u)+(my-v)*(h-v))/((w-u)**2+(h-v)**2)));
    trace([mx,my,u+t*(w-u),v+t*(h-v)]);stroke("#fff1d2",zoom);
    ctx.save();ctx.translate(.35*zoom,.53*zoom);
    trace(p.ring,true);paint("#62452f36");ctx.restore();
    window.drawShelter(ctx,X,Y,zoom,p.ring,p.kind,noise(p.i,2));
    if(p.id===$("pad").value) {
      trace(p.ring,true);stroke("#fff",5);stroke(blue,2.4);
    }
    if(zoom>=6) {
      const px=X((x+p.ring[4])/2), py=Y((y+p.ring[5])/2);
      circle(px,py,8,p.id===$("pad").value?blue:"#304d47",paper,1);
      ctx.font='600 10px "Avenir Next",sans-serif';ctx.textAlign="center";ctx.textBaseline="middle";
      ctx.fillStyle=paper;ctx.fillText(String(p.i+1),px,py);
    }
  }
  ctx.restore();
}
