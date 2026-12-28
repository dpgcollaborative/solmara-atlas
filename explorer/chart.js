// Both local maps use the same metre grid as the street view. Keep the
// expensive background separate from the moving bearing and route.
globalThis.explorerChart=function(data,nav){
  const views=new WeakMap(), ink="#183f38", paper="#fffaf0", coral="#df532f", teal="#116c68";
  const serif="Georgia, serif", sans="system-ui, sans-serif";

  function path(c,points,close=false){
    c.beginPath();
    c.moveTo(...points[0]);
    for(let i=1;i<points.length;i++)c.lineTo(...points[i]);
    if(close)c.closePath();
  }
  function stroke(c,color,width){
    c.strokeStyle=color;c.lineWidth=width;c.stroke();
  }
  function fill(c,color){
    c.fillStyle=color;c.fill();
  }
  function dot(c,x,y,r,color,border=paper,width=1.5){
    c.beginPath();c.arc(x,y,r,0,Math.PI*2);fill(c,color);
    if(width)stroke(c,border,width);
  }
  function label(c,text,x,y,font,color=ink,align="center",halo=paper,angle=0){
    c.save();c.translate(x,y);c.rotate(angle);
    c.font=font;c.textAlign=align;c.textBaseline="middle";
    if(halo){c.lineWidth=3.5;c.strokeStyle=halo;c.strokeText(text,0,0);}
    c.fillStyle=color;c.fillText(text,0,0);c.restore();
  }
  function frame(canvas,style,door){
    const w=canvas.clientWidth,h=canvas.clientHeight,mini=style==="mini";
    const size=Math.min(w,h);
    let cx=0,cz=0,scale=size/(mini?1060:1030);
    if(door){
      const bounds=[...door.building.ring,door.gate,...(door.path||[])];
      if(door.id===data.home.addressId)bounds.push(data.home.stop);
      const xs=bounds.map(p=>p[0]),zs=bounds.map(p=>p[1]);
      const l=Math.min(...xs),r=Math.max(...xs),t=Math.min(...zs),b=Math.max(...zs);
      cx=(l+r)/2;cz=(t+b)/2;
      scale=Math.min((w-74)/(r-l),(h-80)/(b-t),w/42,h/32);
    }
    const xy=([x,z])=>[w/2+(x-cx)*scale,h/2+(z-cz)*scale];
    return {w,h,size,mini,scale,xy,style,cx,cz,door};
  }
  function point(canvas,clientX,clientY){
    const {w,h,scale,cx,cz}=views.get(canvas);
    const rect=canvas.getBoundingClientRect();
    return {x:cx+((clientX-rect.left)/rect.width-.5)*w/scale,
      z:cz+((clientY-rect.top)/rect.height-.5)*h/scale};
  }

  // Fine, unlabelled contours from the 25 m terrain. Draw each triangle
  // independently so that a saddle cannot join the wrong pair of edges.
  function contours(c,{xy}){
    const {x,z,step,cols,rows,heights}=data.terrain;
    c.beginPath();
    function triangle(a,b,d){
      for(let h=2*Math.ceil(Math.min(a[2],b[2],d[2])/2);h<Math.max(a[2],b[2],d[2]);h+=2){
        let start=true;
        for(const [p,q] of [[a,b],[b,d],[d,a]]){
          if((p[2]>h)===(q[2]>h))continue;
          const t=(h-p[2])/(q[2]-p[2]);
          const pt=xy([p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])]);
          if(start)c.moveTo(...pt);else c.lineTo(...pt);
          start=false;
        }
      }
    }
    const points=heights.map((v,k)=>[x+(k%cols)*step,z+Math.floor(k/cols)*step,v]);
    for(let j=1;j<rows;j++)for(let i=1;i<cols;i++){
      const k=j*cols+i;
      triangle(points[k-cols-1],points[k-cols],points[k]);
      triangle(points[k-cols-1],points[k-1],points[k]);
    }
    stroke(c,"#a49d773f",.85);
  }

  function geography(c,f){
    const {w,h,mini,scale:s,xy,door,cx,cz}=f;
    function visible(points){
      return !door || !(points.every(p=>p[0]<cx-w/(2*s)-6) || points.every(p=>p[0]>cx+w/(2*s)+6) ||
        points.every(p=>p[1]<cz-h/(2*s)-6) || points.every(p=>p[1]>cz+h/(2*s)+6));
    }
    c.lineJoin=c.lineCap="round";
    c.fillStyle="#ecebd8";c.fillRect(0,0,w,h);
    const river=data.river.map(xy);
    path(c,river);
    stroke(c,"#dde6c6",141*s);stroke(c,"#c5d8b3",79*s);
    if(!mini&&!door)contours(c,f);
    // The obstacle list also contains street lamps. Only paint tree crowns.
    for(const {x,z,radius} of nav.obstacles){
      if(radius<.5)continue;
      const [u,v]=xy([x,z]),r=s*(door?1.4+radius:4+radius*8);
      if(u<-2*r||u>w+2*r||v<-2*r||v>h+2*r)continue;
      dot(c,u,v,r*1.35,"#89ae723b",null,0);
      dot(c,u,v,r,"#709c6557",null,0);
    }
    path(c,river);
    stroke(c,"#e9dfbc",37*s);stroke(c,"#72acaa",31*s);stroke(c,"#8acac8",27*s);
    stroke(c,"#b7e0d9",17*s);
    const roads=data.roads.filter(r=>visible(r.points)&&(!door||r.kind!=="approach"))
      .map(r=>({points:r.points.map(xy),width:r.width}));
    const square=nav.roads[0].points.map(xy);
    path(c,square,true);fill(c,"#efcf97");
    roads.push({points:square,width:10});
    for(const edge of [true,false])for(const {points,width} of roads){
      const trail=width<4;
      if(edge && trail)continue;
      path(c,points);
      const pixels=Math.max(width*s,mini?1.35:2.4);
      if(door&&trail){
        stroke(c,"#faf6e9",pixels);
        c.setLineDash([2,4]);stroke(c,"#b19b7d",1.3);c.setLineDash([]);
        continue;
      }
      if(trail)c.setLineDash(mini?[1,1]:[2,2.4]);
      stroke(c,edge?"#aea88f":trail?"#b39773":width>=8?"#fff1c6":"#fffdf6",
        trail?pixels*.55:pixels+(edge?(mini?1:1.75):0));
      if(trail)c.setLineDash([]);
    }
    if(door){
      path(c,square,true);fill(c,"#f1dfb8");stroke(c,"#fff9e7",10*s);
    }
    for(const bridge of data.bridges){
      const {x,z,yaw,width}=bridge,dx=23*Math.tan(yaw);
      path(c,[xy([x-dx,z-23]),xy([x+dx,z+23])]);
      stroke(c,"#806f53",width*s+2);stroke(c,"#fff4cf",Math.max(1,width*s));
    }
    const roofs=["#d69d7d","#c28a69","#d4b298","#c59d85","#d4a681","#bda797"];
    for(const [i,b] of data.buildings.entries()){
      if(!visible(b.ring))continue;
      path(c,b.ring.map(xy),true);
      if(!mini){
        c.save();
        c.shadowOffsetY=1;c.shadowBlur=1;c.shadowColor="#734f3440";
      }
      fill(c,door?"#d7c5ad":b.siteId?"#a8583e":roofs[i%roofs.length]);
      if(!mini){c.restore();stroke(c,"#895f475a",.55);}
    }
    if(door)return;
    if(!mini)lettering(c,f);
    const [hx,hy]=xy([data.home.x,data.home.z]);
    dot(c,hx,hy,mini?3.6:5,teal);
    dot(c,w/2,h/2,mini?3.5:5.5,"#b9682e");
    if(mini){
      label(c,"N",w/2,11,"bold 10px "+sans);
      if(w>=130)label(c,"Marindi River",...xy([2,245]),"italic 9px "+serif,"#175762","center","#c9ebe1");
    }else{
      const a=w-24,b=29;
      dot(c,a,b,18,paper,"#bfbda6",1);
      label(c,"N",a,b-8,"bold 10px "+sans);
      path(c,[[a,b-2],[a+5,b+11],[a,b+8],[a-5,b+11]],true);fill(c,ink);
      const dx=100*s,y=h-15;
      path(c,[[16,y],[16+dx,y]]);stroke(c,paper,6);stroke(c,ink,3);
      path(c,[[16,y],[16+dx/2,y]]);stroke(c,paper,1.5);
      label(c,"100 m",16+dx/2,y-10,"600 10px "+sans);
    }
  }

  function lettering(c,{xy,size}){
    const large=size>=470,fs=Math.max(10,Math.min(13,size*.023));
    const street=(name,x,z,angle)=>label(c,name,...xy([x,z]),"500 "+fs+"px "+sans,
      "#525b4b","center","#fffdf1",angle);
    street("Market Street",-78,-157,-.08);
    street("River Road",254,-17,-.065);
    street("Island Road",large?165:197,large?139:166,.70);
    street("Salvet coast road",-219,381,-1.05);
    if(large){
      street("Garden Walk",-254,-62,-1.50);
      street("Civic Avenue",305,-104,-1.51);
      street("School Lane",-435,-48,-1.47);
      street("Market Walk",-65,-282,1.53);
      street("North Bank Walk",-317,58,-.06);
    }
    label(c,"Marindi River",...xy([44,243]),"italic bold "+(large?16:12)+"px "+serif,
      "#175465","center","#bce3d8");
    const places={"SC-001":"Marindi Primary","HC-001":"Health Centre","BK-001":"Bank",
      "PS-007":"Permits","ID-002":"ID Centre","SW-001":"Welfare","PS-002":"Civil Registry"};
    for(const b of data.buildings){
      const text=places[b.siteId];
      if(!text || (!large && !["SC-001","HC-001","PS-002"].includes(b.siteId)))continue;
      const [x,y]=xy(b.entrance);
      dot(c,x,y,3.8,ink);
      label(c,text,x+7,y,"650 "+fs+"px "+sans,ink,"left");
    }
    const font="bold "+(large?16:12)+"px "+serif;
    const [a,b]=xy([data.home.x,data.home.z]);
    label(c,"Orchard Lane",a+9,b-11,font,teal,"left");
    label(c,"Market Hall",...xy([large?0:-34,large?99:118]),font);
  }

  function overlays(c,f,state){
    const {w,h,xy,scale:s,mini}=f;
    c.lineJoin=c.lineCap="round";
    if(state.trip || state.localPath?.length){
      c.save();c.beginPath();c.rect(w/2-500*s,h/2-500*s,1000*s,1000*s);c.clip();
      path(c,(state.localPath?.length?state.localPath:data.journeys[state.trip].points).map(xy));
      stroke(c,paper,mini?4:7);stroke(c,teal,mini?2:4);
      c.restore();
    }
    const [u,v]=xy([nav.bridge.x,nav.bridge.z]);
    dot(c,u,v,mini?3.5:5,state.closed?"#b53222":ink);
    if(state.closed){
      path(c,[[u-2.5,v],[u+2.5,v]]);stroke(c,paper,1.8);
    }
    if(!mini){
      const status=state.closed?"Bridge closed":"Island Road bridge";
      label(c,status,u-6,v+17,"bold 11px "+sans,state.closed?"#a73423":ink,"right");
    }
    if(state.selected){
      const [x,y]=xy([state.selected.x,state.selected.z]);
      dot(c,x,y,mini?5:8,"#fdb44f",ink,2);
      if(!mini){
        const font="bold 12px "+sans;
        c.font=font;
        const margin=Math.min(w/2,c.measureText(state.selected.title).width/2+8);
        const cx=Math.max(margin,Math.min(w-margin,x)),cy=y<42?y+30:y-30;
        c.fillStyle=ink;c.fillRect(cx-margin,cy-11,margin*2,22);
        label(c,state.selected.title,cx,cy,font,paper,"center",null);
      }
    }
    let [x,y]=xy([state.x,state.z]);
    if(mini){
      const k=Math.min(1,(Math.min(w,h)/2-10)/Math.hypot(x-w/2,y-h/2));
      x=w/2+(x-w/2)*k;y=h/2+(y-h/2)*k;
    }
    c.save();c.translate(x,y);c.rotate(state.yaw);
    const r=mini?8:11;
    c.shadowColor="#253a3688";c.shadowBlur=3;c.shadowOffsetY=1;
    path(c,[[0,-r*1.28],[r*.83,r],[0,r*.63],[-r*.83,r]],true);
    fill(c,coral);stroke(c,paper,2);
    c.restore();
  }

  function approach(c,f){
    const {door,xy,w,h,scale}=f;
    geography(c,f);
    const ring=door.building.ring.map(xy),line=(door.path||[]).map(xy);
    const start=xy([door.x,door.z]),gate=xy(door.gate),end=line.at(-1);
    const meeting=door.id===data.home.addressId?xy(data.home.stop):null;
    path(c,ring,true);fill(c,"#dfa181");stroke(c,"#87482f",1.6);
    if(end){path(c,line);stroke(c,paper,7);stroke(c,teal,3.8);}

    // At long scales the door and gate can be fractions of a pixel apart.
    // Leave the walk true to scale and move only the gate symbol.
    const fixed=[start,end,meeting].filter(Boolean);
    const distance=([x,y],[u,v])=>Math.hypot(u-x,v-y);
    let mark=gate;
    if(fixed.some(p=>distance(gate,p)<18)){
      const candidates=Array.from({length:12},(_,i)=>[
        gate[0]+22*Math.cos(i*Math.PI/6),gate[1]+22*Math.sin(i*Math.PI/6)]);
      const trace=end&&explorerPath(line);
      const score=p=>Math.min(p[0],w-p[0],p[1],h-p[1],...fixed.map(q=>distance(p,q)),
        trace?trace.nearest(...p).distance:Infinity);
      mark=candidates.reduce((a,b)=>score(b)>score(a)?b:a);
      path(c,[gate,mark]);stroke(c,paper,3.5);stroke(c,ink,1.3);
    }
    const [x,y]=mark;
    path(c,[[x,y-7],[x+7,y],[x,y+7],[x-7,y]],true);
    fill(c,"#e5a331");stroke(c,ink,1.5);
    if(end){
      const [u,v]=end;
      path(c,[[u-6,v-6],[u+6,v-6],[u+6,v+6],[u-6,v+6]],true);
      fill(c,teal);stroke(c,paper,2);
    }
    dot(c,...start,6.6,coral,paper,2);
    if(meeting){
      dot(c,...meeting,7,"#306ca0",paper,1.8);
      dot(c,...meeting,3.6,paper,null,0);
    }

    // Name the public line at the actual end of the walk. A trail can
    // be closer than the nearest driveable street.
    const road=end&&[nav.roads[0],...data.roads].find(r=>r.name&&r.kind!=="approach" &&
      (r.path||explorerPath(r.points)).nearest(...door.path.at(-1)).distance<.5);
    if(road){
      const [u,v]=end;
      const font="600 11px "+sans;
      c.font=font;
      const dx=c.measureText(road.name).width/2+10;
      const ax=Math.max(dx,Math.min(w-dx,u));
      const ay=[v-20,v+20].find(py=>py>10&&py<h-27&&
        !(py<43&&ax+dx>w-40)&&[...fixed,mark,...line].every(([px,pz])=>Math.abs(pz-py)>14||Math.abs(px-ax)>dx));
      if(ay)label(c,road.name,ax,ay,font);
    }
    dot(c,w-20,21,15,paper,"#bfbda6",1);
    label(c,"N",w-20,15,"bold 10px "+sans);
    path(c,[[w-20,20],[w-15,31],[w-20,28],[w-25,31]],true);fill(c,ink);
    const m=[1,2,5,10,20,50,100,200].findLast(n=>n*scale<70)||1;
    const dx=m*scale;
    path(c,[[14,h-16],[14,h-12],[14+dx,h-12],[14+dx,h-16]]);
    stroke(c,paper,5);stroke(c,ink,2);
    label(c,m+" m",14+dx/2,h-23,"600 10px "+sans);
  }

  // The regional view fits both uncut itineraries with one isotropic scale.
  function regional(c,{w,h},state){
    const {open,closed,wetOpen,wetClosed}=data.journeys;
    const direct=state.wet?wetOpen:open,detour=state.wet?wetClosed:closed;
    const all=[...direct.points,...detour.points];
    const xs=all.map(p=>p[0]),zs=all.map(p=>p[1]);
    const l=Math.min(...xs),r=Math.max(...xs),t=Math.min(...zs),b=Math.max(...zs);
    const scale=Math.min((w-142)/(r-l),(h-36)/(b-t));
    const xy=([x,z])=>[w/2+(x-(l+r)/2)*scale,h/2-8+(z-(t+b)/2)*scale];
    c.lineJoin=c.lineCap="round";
    c.fillStyle="#f3f1df";c.fillRect(0,0,w,h);
    c.beginPath();
    for(let k=-15000;k<15000;k+=5000){
      const [x,y]=xy([k,k]);
      if(x>0 && x<w){c.moveTo(x,0);c.lineTo(x,h);}
      if(y>0 && y<h){c.moveTo(0,y);c.lineTo(w,y);}
    }
    stroke(c,"#dfdfcd",1);
    const active=state.closed?detour:direct;
    for(const trip of [direct,detour]){
      const on=active===trip;
      path(c,trip.points.map(xy));stroke(c,paper,6);
      c.setLineDash(on?[]:[4,3]);stroke(c,on?teal:"#939f8f",on?3.5:2.25);c.setLineDash([]);
    }
    const [mx,my]=xy(direct.points.at(-1)),[vx,vy]=xy(direct.points[0]);
    const [east,mid]=xy(detour.points.find(p=>p[0]===r));
    const [south,low]=xy(direct.points.find(p=>p[1]===b));
    function distance(trip,leader){
      const on=trip===active,[x,y]=leader.at(-1);
      path(c,leader);stroke(c,"#89947e",1);
      label(c,(trip.metres/1000).toFixed(1)+" km",x+5,y,
        (on?"bold ":"")+"12px "+sans,on?teal:"#59695f","left");
    }
    distance(detour,[[east,mid],[east+14,mid]]);
    distance(direct,[[south,low],[south+7,low+13],[vx+4,low+13]]);
    const font="bold 14px "+serif;
    dot(c,mx,my,4.7,state.closed?"#b33325":ink);
    dot(c,vx,vy,4.7,ink);
    label(c,"Marindi",mx-9,my,font,ink,"right");
    label(c,"Varen",vx+9,vy,font,ink,"left");
    label(c,state.closed?"Bridge closed":"Bridge open",mx-9,my+14,"600 10px "+sans,
      state.closed?"#b33325":teal,"right");
  }

  function draw(canvas,state,style){
    if(!canvas.clientWidth || !canvas.clientHeight)return;
    const ratio=globalThis.devicePixelRatio||1;
    let f=views.get(canvas);
    const door=style==="approach"?state.selected:null;
    if(!f || f.door!==door || f.style!==style || f.w!==canvas.clientWidth || f.h!==canvas.clientHeight || f.ratio!==ratio){
      f=frame(canvas,style,door);f.ratio=ratio;views.set(canvas,f);
      canvas.width=Math.round(f.w*ratio);canvas.height=Math.round(f.h*ratio);
      if(door){
        const c=canvas.getContext("2d");c.setTransform(ratio,0,0,ratio,0,0);
        approach(c,f);
      }
      if(!door && style!=="route" && canvas.ownerDocument){
        const base=canvas.ownerDocument.createElement("canvas");
        base.width=canvas.width;base.height=canvas.height;
        const ctx=base.getContext("2d");ctx.setTransform(ratio,0,0,ratio,0,0);
        geography(ctx,f);f.base=base;
      }
    }
    if(door)return;
    const c=canvas.getContext("2d");
    c.setTransform(ratio,0,0,ratio,0,0);
    if(style==="route")return regional(c,f,state);
    c.save();c.beginPath();c.rect(0,0,f.w,f.h);c.clip();
    if(f.base)c.drawImage(f.base,0,0,f.w,f.h);else geography(c,f);
    overlays(c,f,state);c.restore();
  }
  return {draw,point};
};
