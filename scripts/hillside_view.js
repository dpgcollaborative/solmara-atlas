// S1 supplement to the field atlas. Keep the single-pad view for the other homes.
let sectionHome;
function terraces(){
  const t=state();
  if(!t.design){sectionHome=null;return singleTerrace()}
  const d=t.design;
  $("title").textContent=t.name+" hillside";
  $("kicker").textContent="Home "+(idx+1)+" of 26  /  "+t.building_id;
  const outside=t.steps?t.steps+" steps":"No steps";
  const old=d.original_cut_m3+d.original_fill_m3,now=t.cut_m3+t.fill_m3;
  const change=d.rear_m>d.entry_m?"up":"down";
  $("details").innerHTML=
    '<div class="eyebrow" style="text-transform:none">'+t.residents+' residents  /  '+outside+' outside</div>'+
    '<h2>A split-level home</h2>'+
    '<p>From the entry, '+d.internal_risers+' internal steps lead '+change+' '+fix(d.interior_m,2)+' m to the rear floor.</p>'+
    row(button("plan","Site plan",true),button("section","Stair section",false))+
    stats(fix(t.max_wall_m,2)+" m","Tallest retaining edge",fix(t.length_m)+" m","Door to gate, in 3D")+
    '<h3>Compared with a single pad</h3>'+
    '<p class="note">The tallest edge falls from '+fix(d.original_wall_m,2)+' m to '+fix(t.max_wall_m,2)+' m. The design moves '+fix(old-now,1)+' m³ less soil and keeps the existing entrance.</p>'+
    '<p class="note">Cut '+fix(t.cut_m3,1)+' m³ · Fill '+fix(t.fill_m3,1)+' m³</p>'+
    '<h3>Journey to hospital</h3><p class="note">'+fix(t.dry)+' min dry · '+fix(t.rainy)+' min in rain. The walk starts at the door and excludes indoor steps.</p>'+
    '<p class="warning">Geometric model only. Check drainage, ground stability and access on site.</p>';
  link(t.place_id,t.door_id,"terraces/terraces.csv","Get all 26 site profiles ↓");
  function display(cut){
    sectionHome=cut?t:null;
    $("plan").setAttribute("aria-pressed",!cut);
    $("section").setAttribute("aria-pressed",cut);
    if(cut)stairSection(t);
    else hillsidePlan(t);
  }
  $("plan").onclick=()=>display(false);
  $("section").onclick=()=>display(sectionHome!==t);
  // The field atlas rebuilds the panel when the viewport crosses a breakpoint.
  display(sectionHome===t);
}

const entryColour="#126a60",rearColour="#465d78",flightColour="#ad481d";
function outdoorRisers(points,path){
  const [x0,y0]=points[0],[x1,y1]=points.at(-1);
  const u=x1-x0,v=y1-y0,l=Math.hypot(u,v);
  let marks="";
  // Only a vertical segment projects to two consecutive identical plan points.
  for(let i=1;i<points.length;i++){
    const [x,y]=points[i],[px,py]=points[i-1];
    if(x===px&&y===py){
      marks+=path([[x-.48*v/l,y+.48*u/l],[x+.48*v/l,y-.48*u/l]],ink,1.3,"none",'class="outdoor-riser"');
    }
  }
  return marks;
}

function hillsidePlan(t){
  const d=t.design;
  map(t,({lines,path,tag,X,Y})=>{
    const [a,b]=d.axis;
    const dx=(b[0]-a[0])/d.span_m,dy=(b[1]-a[1])/d.span_m;
    const at=(s,v=0)=>[a[0]+s*dx-v*dy,a[1]+s*dy+v*dx];
    let art=lines(t.pad,sea,2,"#8acabb",'class="pad"')+
      path(d.entry,entryColour,1.8,"#71b9a3")+path(d.rear,rearColour,1.8,"#92a9bd")+
      lines(t.house,ink,2.4)+path(d.seam,paper,5)+
      path(d.seam,ink,2.6,"none",'class="seam" stroke-dasharray="7 5"');
    // Extend the stair centreline to both edges of the section.
    art+=path(d.axis,ink,1.7,"none",'stroke-dasharray="9 5 2 5"');
    const start=d.stairs[0][0],finish=d.stairs.at(-1)[0];
    const corridor=[[start,.5],[finish,.5],[finish,-.5],[start,-.5],[start,.5]];
    art+=path(corridor.map(p=>at(...p)),flightColour,2,paper,'class="flight"');
    for(let i=1;i<d.stairs.length;i++){
      const s=d.stairs[i][0];
      if(d.stairs[i-1][0]===s)art+=path([at(s,.5),at(s,-.5)],flightColour,1.8);
    }
    if(t.steps)art+=outdoorRisers(t.approach[0],path);
    art+=lines(t.approach,paper,6)+lines(t.approach,blue,3.3);
    // Give the door and gate separate callouts even where the approach is very short.
    const side=X(t.door[0])>480?1:-1,sign=Y(t.gate[1])>Y(t.door[1])?1:-1;
    const labels=[[t.door,"Door",-sign,blue],[t.gate,"Gate",sign,ink]];
    for(const [point,name,offset,color] of labels){
      art+=tag(point,name,side*150,offset*56,color);
    }
    return art;
  });
  caption([["Entry",entryColour],["Rear",rearColour],["Level change",ink,"dash"],
    ["Indoor stair",flightColour],["Door to gate",blue],["Contours · 1 m","#b4925a"]],
    "The stair section follows the centreline of the indoor flight. The contours estimate the original slope from the 100 m elevation grid.");
}

// Section coordinates increase from entry to rear for both rising and falling flights.
// The two platforms support the stair. Earthwork stops at the decks, not the treads.
function stairSection(t){
  const d=t.design,n=d.span_m,m=d.seam_m,front=d.entry_m,back=d.rear_m;
  const raw=d.ground,top=Math.max(front,back),bottom=Math.min(front,back);
  const heights=raw.map(p=>p[1]);
  const low=Math.min(...heights,bottom),high=Math.max(top,...heights);
  const scale=Math.min(920/(n+4),377/(high-low));
  const X=x=>480+(x-n/2)*scale,Y=z=>314+((high+low)/2-z)*scale;
  const xy=([x,z])=>fix(X(x),2)+","+fix(Y(z),2);
  const trace=p=>"M"+p.map(xy).join(" ");
  const path=(points,color,w=2,props="")=>'<path d="'+trace(points)+'" fill="none" stroke="'+color+'" stroke-width="'+w+'" '+props+'/>';
  const text=(x,y,msg,cls="",align="middle")=>'<text x="'+x+'" y="'+y+'" class="'+cls+'" text-anchor="'+align+'">'+msg+'</text>';
  const under=p=>trace(p)+" V620 H"+X(p[0][0])+" Z";
  const deck=[[0,front],[m,front],[m,back],[n,back]];
  const earth=under(raw),finished=under(deck);
  const cut="#d99067",fill="#8ecab5",old="#885777",slope="#745637";
  let svg='<svg class="stair" role="img" aria-label="Section through '+safe(t.name)+' hillside home. Entry '+fix(front,2)+' m, rear '+fix(back,2)+' m, '+d.internal_risers+' internal steps." viewBox="0 0 960 620">'+
    '<style>#map .stair text{stroke:none;font:600 16px system-ui;fill:#203e39}#map .stair .level{font:30px Georgia,serif}#map .stair .dim{font:600 15px ui-monospace,monospace}'+
    '@media(max-width:660px){#map .stair text,#map .stair .dim{font-size:27px}#map .stair .level{font-size:36px}}</style>'+
    '<defs><clipPath id="earth"><path d="'+earth+'"/></clipPath>'+
    '<pattern id="soil" width="12" height="12" patternUnits="userSpaceOnUse"><path d="M0 12L12 0" stroke="#70562e" opacity=".18"/></pattern></defs>'+
    '<rect width="960" height="620" fill="#fbf8ee"/>';
  // Same scale on both axes. Grid spacing is one metre.
  for(let z=Math.ceil(low);z<high;z++){
    svg+=path([[-2,z],[n+2,z]],"#e1dfd1",1);
  }
  // Intersect the sampled surface and each fitted level to colour cut and fill.
  svg+='<path d="'+earth+'" fill="#d9cfb3"/>'+
    '<rect x="'+X(0)+'" width="'+(n*scale)+'" height="620" clip-path="url(#earth)" fill="'+cut+'"/>'+
    '<path d="'+finished+'" fill="'+fill+'"/>'+
    '<path d="'+finished+'" fill="#d9cfb3" clip-path="url(#earth)"/>'+
    '<path d="'+earth+'" fill="url(#soil)"/>'+
    path(raw,slope,2.3,'stroke-dasharray="4 5"')+
    path([[m,front],[n,front]],old,3,'stroke-dasharray="12 7"')+
    path([[0,front],[m,front]],entryColour,6)+path([[m,back],[n,back]],rearColour,6)+
    path([[m,front],[m,back]],ink,3.5);
  for(const [s,z] of [[0,front],[n,back]]){
    const i=raw.findIndex(p=>p[0]>=s),[x0,h0]=raw[i-1],[x1,h1]=raw[i];
    svg+=path([[s,z],[s,h0+(h1-h0)*(s-x0)/(x1-x0)]],ink,3);
  }
  svg+=path(d.stairs,paper,8)+path(d.stairs,flightColour,4.2);
  for(let i=1;i<d.stairs.length;i++){
    const a=d.stairs[i-1],b=d.stairs[i];
    if(a[0]===b[0])svg+=path([a,b],flightColour,4.2,'class="rise"');
  }
  for(const [s,z,name,color,side] of [[0,front,"Entry",entryColour,-1],[n,back,"Rear",rearColour,1]]){
    const x=X(s),y=Y(z),anchor=x+side*22;
    svg+='<path d="M'+anchor+' 99 V'+y+' H'+x+'" stroke="'+color+'" fill="none" stroke-width="1.8"/>'+
      '<circle cx="'+x+'" cy="'+y+'" r="6" stroke="'+paper+'" stroke-width="2" fill="'+color+'"/>'+
      text(x,42,name)+text(x,81,fix(z,2)+" m","level");
  }
  svg+=text(480,53,d.internal_risers+" internal steps","dim")+
    text(480,85,fix(d.interior_m,2)+" m "+(back>front?"up":"down"),"dim")+
    '<rect y="526" width="960" height="94" fill="#f3eddd"/>'+
    '<path d="M'+X(0)+' 548v16m0 -8H'+X(n)+'m0 -8v16" fill="none" stroke="'+ink+'" stroke-width="2"/>'+
    text(480,597,fix(n,2)+" m across both platforms","dim");
  $("map").innerHTML=svg+"</svg>";
  caption([["Indoor stair",flightColour],["Original ground",slope,"dash"],["Single pad",old,"dash"],
    ["Cut",cut],["Fill",fill]],
    "Entry to rear through the stair. Both axes use the same scale. The ground is interpolated from the 100 m grid. The dashed purple line shows the earlier rear level.");
}
