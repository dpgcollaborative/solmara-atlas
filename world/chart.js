// North is negative Z. Paint the survey once in metres, then move a window
// over it. Symbols and lettering stay in CSS pixels at every zoom level.
globalThis.worldChart=function(plan){
  const {data,doors}=plan;
  const ink="#183f36",paper="#fffbed",teal="#216c6e",gold="#eab340";
  const sans="system-ui,sans-serif",serif="Georgia,serif",tau=2*Math.PI;
  const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
  const half=plan.half??500,spanMetres=half*2;
  const extent=half+300,density=Math.min(1.5,1600/extent);
  let base;
  function line(c,points,closed=false){
    c.beginPath();c.moveTo(...points[0]);
    for(let i=1;i<points.length;i++)c.lineTo(...points[i]);
    if(closed)c.closePath();
  }
  function fill(c,color){c.fillStyle=color;c.fill();}
  function stroke(c,color,width){c.strokeStyle=color;c.lineWidth=width;c.stroke();}
  function dot(c,x,y,r,color,border,width=1.4){
    c.beginPath();c.arc(x,y,r,0,tau);fill(c,color);
    if(border)stroke(c,border,width);
  }
  function label(c,text,x,y,font,color=ink,angle=0,halo=paper){
    c.save();c.translate(x,y);c.rotate(angle);
    c.font=font;c.textAlign="center";c.textBaseline="middle";
    c.lineWidth=3.6;c.strokeStyle=halo;c.strokeText(text,0,0);
    c.fillStyle=color;c.fillText(text,0,0);
    c.restore();
  }

  function survey(canvas){
    base=canvas.ownerDocument.createElement("canvas");
    base.width=base.height=extent*2*density;
    const c=base.getContext("2d");
    c.setTransform(density,0,0,density,base.width/2,base.height/2);
    c.lineJoin=c.lineCap="round";
    c.fillStyle="#ede5cd";c.fillRect(-extent,-extent,2*extent,2*extent);
    const river=[[extent,data.river[0][1]],...data.river,[-extent,data.river.at(-1)[1]]];
    line(c,river);stroke(c,"#d4dcbc",132);stroke(c,"#b6cba3",83);
    // Muted clusters denote the planted margins, not individual surveyed trees.
    let seed=547439;
    const rand=()=>(seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296;
    function grove(x,z,spread){
      dot(c,x,z,spread*1.1,"#a4bf873d");
      for(let j=0;j<12;j++){
        const a=rand()*tau,d=rand()*spread;
        dot(c,x+Math.cos(a)*d,z+Math.sin(a)*d,3+rand()*7,j%3?"#8bae7359":"#73996759");
      }
    }
    for(let i=0;i<620*half/500;i++)grove((rand()-.5)*(spanMetres+400),(rand()-.5)*(spanMetres+400),6+rand()*20);
    for(let i=1;i<river.length;i++){
      const [x,z]=river[i-1],[u,v]=river[i];
      for(let a=u;a<x;a+=12)grove(a,z+(v-z)*(a-x)/(u-x)+(rand()<.5?1:-1)*(26+rand()*17),16);
    }
    // Ink the secondary network first so lanes never paint through a bridge.
    const trails=data.roads.filter(r=>r.width<4 && r.kind!=="street_link");
    for(const edge of [true,false])for(const road of trails){
      line(c,road.points);
      stroke(c,edge?"#cabc9f":"#fff7df",road.width+(edge?1.9:.65));
    }
    const marked=new Set();
    for(const b of data.buildings)for(const d of b.addresses){
      if(!d.path?.length)continue;
      if(!data.region){line(c,d.path);stroke(c,"#fff9e6d9",1.3);continue}
      c.beginPath();c.moveTo(...d.path[0]);
      for(let i=1;i<d.path.length;i++){
        const key=d.path[i-1]+"/"+d.path[i];
        if(marked.has(key)){c.moveTo(...d.path[i]);continue}
        marked.add(key);c.lineTo(...d.path[i]);
      }
      stroke(c,"#fff9e6d9",1.3);
    }
    line(c,river);
    stroke(c,"#fff2cb",34);stroke(c,"#68aaa1",31);stroke(c,"#398584",26);stroke(c,teal,19);
    c.setLineDash([12,36,32,63]);stroke(c,"#93cabb9c",1.25);c.setLineDash([]);
    c.fillStyle="#e1ba77";c.fillRect(-41,-45,82,114);
    const streets=data.roads.filter(r=>r.width>=4 && r.kind!=="street_link");
    for(const edge of [true,false])for(const road of streets){
      line(c,road.points);
      stroke(c,edge?"#b69c76":road.kind==="alignment"?"#fff1c4":"#fffdf3",
        road.width+(edge?5:1.75));
    }
    for(const {x,z,yaw,width} of data.bridges){
      const dx=22*Math.tan(yaw);
      line(c,[[x-dx,z-22],[x+dx,z+22]]);
      stroke(c,"#795f46",width+5);stroke(c,"#ffedbd",width+1.5);
    }
    const roofs=["#c5ad8f","#cab795","#cb9e7d","#bba588","#d5b796","#c89e84"];
    for(const [i,b] of data.buildings.entries()){
      c.save();c.translate(1,1.9);line(c,b.ring,true);fill(c,"#83684452");c.restore();
      line(c,b.ring,true);
      fill(c,b.siteId?"#a6593d":roofs[i%roofs.length]);stroke(c,"#88674673",.79);
    }
    // Keep contextual development visible beneath a wash outside the playable square.
    c.fillStyle="#fff6e2a1";
    for(const side of [-1,1]){
      c.fillRect(side<0?-extent:half,-extent,extent-half,extent*2);
      c.fillRect(-half,side<0?-extent:half,spanMetres,extent-half);
    }
    c.setLineDash([10,8]);c.lineWidth=1.3;c.strokeStyle="#8c7955a8";c.strokeRect(-half,-half,spanMetres,spanMetres);
  }

  const landmarks=[
    ["MK-001","Market Hall","#af632f","hall"],["HF-002","District Hospital","#ae503b","health"],
    ["SC-002","Riverside Primary","#596f48","school"],["SC-003","Marindi Secondary","#596f48","school"],
    ["SC-001","Marindi Primary","#596f48","school"],
    ["HC-001","Health Centre","#b15c4a","health"],["PS-002","Civil Registry","#77634a","hall"],
    ["BK-001","Bank","#856b3d","hall"],["SW-001","Welfare Office","#766448","hall"]
  ].map(([id,name,color,kind])=>({door:doors.find(d=>d.siteId===id),name,color,kind})).filter(l=>l.door);
  landmarks.splice(1,0,{door:data.home,name:"Orchard Lane",color:"#326c56",kind:"home"});

  function badge(c,x,y,r,{color,kind}){
    c.save();c.translate(x,y);
    c.shadowColor="#4d371f59";c.shadowBlur=3;c.shadowOffsetY=1;
    dot(c,0,0,r,color,paper,1.55);
    c.shadowColor="transparent";
    c.scale(r/8,r/8);
    if(kind==="health"){
      c.fillStyle=paper;c.fillRect(-1.3,-4.5,2.6,9);c.fillRect(-4.5,-1.3,9,2.6);
    }else if(kind==="school"){
      line(c,[[-5,-3],[-1,-2],[0,-1],[1,-2],[5,-3],[5,3],[1,3.8],[0,4.6],[-1,3.8],[-5,3]],true);
      fill(c,paper);line(c,[[0,-1],[0,4]]);stroke(c,color,1);
    }else{
      line(c,[[-5,-1],[0,-5],[5,-1]],true);fill(c,paper);
      c.fillStyle=paper;
      if(kind==="home"){
        c.fillRect(-3.4,-1,6.8,5);c.fillStyle=color;c.fillRect(-1,1,2,3);
      }else{
        for(let i=-1;i<=1;i++)c.fillRect(i*3-.67,0,1.34,3.2);
        c.fillRect(-4.7,3.4,9.4,1.2);
      }
    }
    c.restore();
  }

  function annotate(c,w,h,xy,s,full,player,target){
    const small=!full && w<140,margin=5;
    const northX=w-(full?21:15),northY=full?24:17;
    const metres=full?(s>=2?25:s>1?50:s>.20?100:500):s>.65?25:s>.36?50:100;
    const bar=metres*s,left=full?17:11,bottom=h-(full?15:10);
    const taken=[[...player,13,13],[northX,northY,14,18]];
    if(!small)taken.push([left+bar/2,bottom-5,bar/2+6,15]);
    if(target)taken.push([...target,10,12]);
    function fits(x,y,rx,ry){
      if(x-rx<margin || y-ry<margin || x+rx>w-margin || y+ry>h-margin)return false;
      if(taken.some(([a,b,u,v])=>Math.abs(a-x)<u+rx && Math.abs(b-y)<v+ry))return false;
      taken.push([x,y,rx,ry]);return true;
    }
    if(!small){
      const [u,v]=xy([full&&data.region?-935:50,242.62]);
      const font="italic bold "+(full && w>=450?14:11)+"px "+serif;
      c.font=font;
      if(fits(u,v,c.measureText(data.riverName).width/2+2,8))label(c,data.riverName,u,v,font,"#164f55",0,"#d5ebe0");
    }
    for(const place of landmarks){
      const {door,name}=place,[x,y]=xy([door.x,door.z]);
      const r=full?(h>400?9:7.6):6.5;
      const pin=fits(x,y,r+2,r+2);
      if(pin)badge(c,x,y,r,place);
      if(small || (!full && !pin))continue;
      const major=place.kind==="home" || name==="Market Hall";
      const fs=full?(h>400?12:10):9;
      const font=major?"bold "+(fs+1)+"px "+serif:"600 "+fs+"px "+sans;
      c.font=font;
      const a=c.measureText(name).width/2+1,b=fs*.62+1,gap=pin?r+4:16;
      for(const [u,v] of [[x+gap+a,y],[x-gap-a,y],[x,y+gap+b],[x,y-gap-b]]){
        if(!fits(u,v,a,b))continue;
        label(c,name,u,v,font);
        break;
      }
    }
    if(full && h>=300){
      const font="600 "+(h>400?11:10)+"px "+sans;
      for(const [name,x,z,a] of [["Market Street",-175,-152,-.071],["River Road",255,-16,-.067],
        ["Island Road",386,326,.7],["Salvet coast road",-226,394,-1.05]]){
        const [u,v]=xy([x,z]);c.font=font;
        const d=c.measureText(name).width/2;
        if(fits(u,v,d*Math.abs(Math.cos(a))+6,d*Math.abs(Math.sin(a))+6))
          label(c,name,u,v,font,"#70624a",a,"#fff9e9");
      }
    }
    if(!small){
      line(c,[[left,bottom-3],[left,bottom],[left+bar,bottom],[left+bar,bottom-3]]);
      stroke(c,paper,4);stroke(c,ink,1.7);
      label(c,metres+" m",left+bar/2,bottom-9,"600 "+(full?10:9)+"px "+sans);
    }
    const x=northX,y=northY;
    label(c,"N",x,y-6,"bold "+(full?11:9)+"px "+sans);
    line(c,[[x,y],[x+4,y+11],[x,y+8],[x-4,y+11]],true);
    stroke(c,paper,2.4);fill(c,ink);
    line(c,[[x,y],[x,y+8],[x+4,y+11]],true);fill(c,"#a77b32");
  }

  function pointer(c,[x,y],yaw,r){
    c.save();c.translate(x,y);c.rotate(yaw);
    const glow=c.createRadialGradient(0,0,r,0,0,r*4.8);
    glow.addColorStop(0,"#ffef9edb");glow.addColorStop(1,"#fff8c200");
    c.beginPath();c.moveTo(0,0);c.arc(0,0,r*4.8,-2.16,-.98);c.closePath();fill(c,glow);
    c.shadowColor="#42371c8c";c.shadowOffsetY=1;c.shadowBlur=4;
    line(c,[[0,-1.26*r],[.84*r,r],[0,.61*r],[-.84*r,r]],true);
    stroke(c,"#ffffff",5);c.shadowColor="transparent";
    fill(c,gold);stroke(c,"#7f5019",1.25);
    line(c,[[0,-r],[0,.54*r],[.71*r,.88*r]],true);fill(c,"#d8912e");
    c.restore();
  }

  return function draw(canvas,pose,path=null,full=false,destination=null,focus){
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(!w || !h)return;
    if(!base)survey(canvas);
    const dpi=clamp(globalThis.devicePixelRatio || 1,1,3);
    if(canvas.width!==Math.round(w*dpi))canvas.width=Math.round(w*dpi);
    if(canvas.height!==Math.round(h*dpi))canvas.height=Math.round(h*dpi);
    const c=canvas.getContext("2d");
    c.setTransform(canvas.width/w,0,0,canvas.height/h,0,0);
    c.lineCap=c.lineJoin="round";
    const span=pose.mode==="fly"?clamp(225+pose.height*.74,245,555):pose.mode==="drive"?346:212;
    const zoom=focus?.zoom??1;
    const s=full?zoom*(Math.min(w,h)-26)/spanMetres:w/span;
    const limit=half-half/zoom;
    const cx=full?clamp(focus?.x??0,-limit,limit):pose.x,cz=full?clamp(focus?.z??0,-limit,limit):pose.z;
    const xy=([x,z])=>[w/2+(x-cx)*s,h/2+(z-cz)*s];
    c.fillStyle="#eee5cd";c.fillRect(0,0,w,h);
    c.drawImage(base,(extent+cx-w/(2*s))*density,(extent+cz-h/(2*s))*density,
      w/s*density,h/s*density,0,0,w,h);
    const player=xy([pose.x,pose.z]),target=destination && xy([destination.x,destination.z]);
    const points=path?.points||path;
    if(points?.length>1){
      c.save();
      const [x,y]=xy([-half,-half]);
      c.beginPath();c.rect(x,y,s*spanMetres,s*spanMetres);c.clip();
      line(c,points.map(xy));stroke(c,paper,full?6:4.5);stroke(c,ink,full?3.6:2.6);
      c.setLineDash([3,5]);stroke(c,"#f8cb66",1.45);
      c.restore();
    }
    annotate(c,w,h,xy,s,full,player,target);
    if(target){
      dot(c,...target,full?7:5,"#b74b2c",paper,2);
      dot(c,...target,2,paper);
    }
    pointer(c,player,pose.yaw,full?10:w<140?6:8);
    return function pick(clientX,clientY){
      if(typeof clientX==="object")({clientX,clientY}=clientX);
      const rect=canvas.getBoundingClientRect();
      return {x:clamp(cx+((clientX-rect.left)/rect.width-.5)*w/s,-half,half),
        z:clamp(cz+((clientY-rect.top)/rect.height-.5)*h/s,-half,half)};
    };
  };
};
