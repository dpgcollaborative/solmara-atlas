// Portable controls and camera paths. Positions are local metres, yaw clockwise
// from north, pitch positive above the horizontal. Playback time is illustrative.
globalThis.worldTravel=function(plan,nav,surface){
  const {sin,cos,atan2,hypot,min,max,PI}=Math;
  const clamp=(n,lo,hi)=>min(hi,max(lo,n)),ease=n=>clamp(n,0,1)**2*(3-2*clamp(n,0,1));
  const lane=orchardWalk(orchardRoute(plan.orchard));
  const flight=MarindiFlight(),bridge=plan.data.bridges.find(b=>b.name==="Island Road");
  const walk=(x,z,yaw,pitch=0,fov=61)=>({x,z,yaw,pitch,fov,mode:"walk",height:1.62,speed:0});
  function door(d){
    if(d.siteId==="AT-002")return walk(16.49,6.75,-PI/2,-.08);
    if(d.siteId==="MK-001")return walk(-.1,27.5,0,.14);
    if(d.doorId==="D-0516-10584")return {...walk(0,0,0),...lane.spot(1)};
    if(d.doorId==="D-0516-10571")return {...walk(0,0,0),...lane.spot(5)};
    const {x,z,building:b}=d;
    const centre=k=>b.ring.reduce((s,p)=>s+p[k],0)/b.ring.length;
    const [u,v]=d.gate||[x+x-centre(0),z+z-centre(1)];
    const yaw=atan2(x-u,v-z);
    for(const r of [5.6,4,2.7,1.5,8,11])for(const a of [0,.5,-.5,1,-1,1.55,-1.55,2.4,-2.4]){
      const px=x-r*sin(yaw+a),pz=z+r*cos(yaw+a);
      if(nav.free(px,pz,"walk")&&(!nav.sight||nav.sight(px,pz,x,z)))return walk(px,pz,yaw+a,.12);
    }
    const p=nav.snap(x,z,"walk");
    if(!p)throw Error("No safe camera for "+d.doorId);
    return walk(p.x,p.z,atan2(x-p.x,p.z-z),.08);
  }
  const b=bridge;
  const half=plan.half??500,extended=!!plan.data.region;
  const stops={
    air:{...walk(388,377,-.834,-.335,52),height:85,mode:"fly"},
    orchard:{...walk(0,0,0),...lane.spot(0)},
    bridge:walk(b.x+sin(b.yaw)*13-cos(b.yaw)*5.07,b.z+cos(b.yaw)*13+sin(b.yaw)*5.07,-b.yaw+.1,-.027,58),
    square:walk(-1.35,37.5,.052,.134,57),
    stall:walk(.02,-5.43,0,-.013,44),
    home:{...walk(0,0,0),...lane.spot(1)},
    west:walk(-139.41,242.62,.52,-.035)
  };
  const approach=stops.air;
  const lead=extended?17:0;
  if(extended){
    stops.river=approach;
    stops.air={...walk(1373,906,-1.103,-.383,54),mode:"fly",height:177};
    stops.bend={...walk(878,632,-1.142,-.245,54),mode:"fly",height:46};
  }
  function interpolate(a,b,f){
    const t=ease(f),p={...b};
    for(const k of ["x","z","pitch","height","fov"])p[k]=a[k]+(b[k]-a[k])*t;
    p.yaw=a.yaw+atan2(sin(b.yaw-a.yaw),cos(b.yaw-a.yaw))*t;
    return p;
  }
  // Match a travelling camera high above the two banks to the original
  // tracking shot through the open south entrance of the market.
  const key=(t,p)=>[t,p.x,p.height+surface.ground(p.x,p.z),p.z,p.yaw,p.pitch,p.fov];
  const arc=[key(0,approach),[4,171,125,373,-.735,-.365,50],
    [7,-41,101,311,-.22,-.355,51],[10,-144,94,247,atan2(138,247),atan2(-90,hypot(138,247)),51]];
  if(extended)arc.unshift(key(-lead,stops.air),[-12,1098,112,720,-1.168,-.278,51],
    key(-8,stops.bend),[-4,628,57,514,-1.043,-.232,54]);
  function fly(seconds){
    if(seconds===0)return {...stops.air};
    const t=seconds-lead;
    if(t<10){
      const i=arc.findIndex(p=>p[0]>t)-1;
      const a=arc[i],c=arc[i+1],q=(t-a[0])/(c[0]-a[0]);
      const row=a.map((v,k)=>{
        const u=(arc[i-1]||a)[k],w=(arc[i+2]||c)[k];
        return v+(c[k]-v)*ease(q)+.5*q*(1-q)*((1-q)*(c[k]-u)-q*(w-v));
      });
      const [,x,h,z,yaw,pitch,fov]=row;
      return {...walk(x,z,yaw,pitch,fov),mode:"fly",height:h-surface.ground(x,z)};
    }
    const {eye:[x,y,z],look:[u,v,w],fov}=flight.at(t+6);
    return {...walk(x,z,atan2(u-x,z-w),atan2(v-y,hypot(x-u,z-w)),fov),
      height:y-surface.ground(x,z),mode:y>2.1?"fly":"walk"};
  }
  function tour(name,custom){
    if(name==="flight")return {name,duration:37+lead,lead,at:fly};
    if(name==="orchard")return {name,duration:65,path:lanePath(),at:t=>({...walk(0,0,0),...lane.pose(200*t/65)})};
    const path=custom||nav.paths[name],foot=name==="walk",bike=name==="ride"||name==="hospital";
    if(!path)throw Error("No connected route for "+name);
    if(name==="hospital")return hospitalArrival(path);
    const duration=path.length/(foot?8:bike?10:13);
    const at=t=>{
      const m=min(path.length,t*path.length/duration);
      const p=path.at(m),a=path.at(m-(foot?2:4)),b=path.at(m+(foot?3.2:7));
      const yaw=atan2(b.x-a.x,a.z-b.z);
      const mode=foot?"walk":bike?"bike":"drive";
      const shot={...walk(p.x,p.z,yaw,foot?.018:bike?-.105:-.192,foot?62:64),mode,speed:foot?1.5:bike?5:10};
      if(mode==="drive"){
        // The vehicle follows the right-hand lane like the other actors.
        // Atlas travel distances still use the published centreline.
        const side=1.48;
        const x=p.x+cos(yaw)*side,z=p.z+sin(yaw)*side;
        if(nav.free(x,z,"drive"))Object.assign(shot,{x,z});
      }
      if(foot&&!custom&&m>path.length-16)shot.yaw=yaw*(1-ease((m-path.length+16)/15));
      if(foot&&!custom&&t>duration){
        const {height}=shot;
        const v=clamp((t-duration)/10,0,1);
        return {...interpolate(shot,stops.stall,v),height,z:18-23.43*(1-(1-v)**1.39)};
      }
      return shot;
    };
    return {name,path,duration:duration+(foot&&!custom?10:0),at,
      metres:t=>path.length*clamp(t/duration,0,1)};
  }
  function hospitalArrival(path){
    const door=plan.doors.find(d=>d.siteId==="HF-002");
    const end=door.path.at(-1),start=path.at(path.length);
    if(hypot(start.x-end[0],start.z-end[1])>.05)throw Error("Review Hospital Road contact");
    const walkIn=explorerPath([[start.x,start.z],...door.path.slice(1,-1).reverse()]);
    for(let m=0;m<walkIn.length+.1;m+=.1){
      const p=walkIn.at(m);
      if(!nav.free(p.x,p.z,"walk"))throw Error("Review hospital walk");
    }
    const bike=tour("ride",path),brake=bike.duration-1.2,park=bike.duration+1.2;
    const depart=park+.65,duration=depart+walkIn.length/1.53;
    const bikeTime=t=>t<=brake?t:brake+1.2*(1-(1-clamp((t-brake)/2.4,0,1))**2);
    const steps=t=>walkIn.length*clamp((t-depart)/(duration-depart),0,1);
    const turn=(a,b,f)=>a+atan2(sin(b-a),cos(b-a))*ease(f);
    const stopped=bike.at(bike.duration);
    function at(t){
      if(t<brake)return bike.at(t);
      const p=bike.at(bikeTime(t));
      const u=ease((t-brake-1.3)/1.6),distance=steps(t);
      const q=walkIn.at(distance),look=walkIn.at(distance+3.1);
      const [x,z]=door.path[0];
      const bearing=atan2(look.x-q.x,q.z-look.z);
      const yaw=turn(bearing,atan2(x-q.x,q.z-z),(distance-walkIn.length+4.4)/3.2);
      p.yaw=turn(stopped.yaw,yaw,(t-park+.81)/1.92);
      const gate=ease((distance-walkIn.length+5.25)/5.25);
      p.pitch+=.135*u+.042*gate;p.fov+=10*gate-3*u;
      p.speed*=1-clamp((t-brake)/2.4,0,1);
      p.dismount=ease((t-park+.29)/.74);
      if(t>=park+.45)Object.assign(p,{mode:"walk",x:q.x,z:q.z,speed:t>depart&&t<duration?1.53:0});
      return p;
    }
    return {name:"hospital",duration,at,park,
      path:explorerPath([...path.points,...walkIn.points.slice(1)]),
      metres:t=>bike.metres(bikeTime(t))+steps(t)};
  }
  function lanePath(){return orchardRoute(plan.orchard).route}
  const drive=globalThis.marindiDrive?.(nav,plan),air=globalThis.marindiFlightControls?.(plan,nav);
  function step(p,input,dt){
    if(drive&&p.mode==="drive")return drive.step(p,input,dt);
    if(air&&p.mode==="fly")return air.step(p,input,dt);
    const {forward=0,turn=0,side=0,rise=0,fast=false,brake=false}=input;
    const fly=p.mode==="fly",vehicle=p.mode==="drive"||p.mode==="bike",bike=p.mode==="bike";
    if(vehicle){
      const push=brake?0:forward*(bike?fast?10:6:fast?20:12);
      const rate=dt*(brake?18:!forward?5:bike?3.4:5.5);
      p.speed+=clamp(push-p.speed,-rate,rate);
    }else p.speed=forward*(fly?Math.max(14,p.height*.65)*(fast?2:1):fast?5:2.2);
    p.yaw+=turn*dt*(vehicle?clamp(p.speed*.6,-1,1)*(bike?1.62:1.1):1.66);
    const sx=side*(vehicle?0:fly?max(12,p.height*.54):fast?4.7:2);
    const dx=dt*(sin(p.yaw)*p.speed+cos(p.yaw)*sx),dz=dt*(-cos(p.yaw)*p.speed+sin(p.yaw)*sx);
    if(fly){
      p.x=clamp(p.x+dx,-half,half);p.z=clamp(p.z+dz,-half,half);
      if(rise)p.height=clamp(p.height+rise*dt*max(24,p.height*.97),min(p.height,20),760);
    }else if(dx||dz){
      const q=nav.move(p.x,p.z,dx,dz,p.mode);
      // A bicycle's first frame at 60 Hz covers less than one millimetre.
      if(hypot(q.x-p.x,q.z-p.z)<1e-8)p.speed=0;
      p.x=q.x;p.z=q.z;
    }
  }
  function landing(p,mode){
    const near=nav.snap(p.x,p.z,mode);
    if(near||p.mode!=="fly")return near;
    // A landing is a change of viewpoint. Only the flight camera can
    // start over water. Never use this shortcut in a ground route.
    let best;
    for(const road of nav.roads){
      const point=road.path.nearest(p.x,p.z);
      if(best&&point.distance>=best.distance)continue;
      if(nav.free(point.x,point.z,mode))best=point;
    }
    return best?{x:best.x,z:best.z,yaw:best.yaw}:null;
  }
  return {stops,tour,step,door,landing};
};
