// Manual driving only. Use the G2 road tangents for guidance, never to move
// the car. The same swept collision test as walking still owns every metre.
globalThis.marindiDrive=function(nav){
  const {abs,sin,cos,min,max,hypot,atan2,sign,PI}=Math;
  const clamp=(n,lo,hi)=>max(lo,min(hi,n));
  const angle=a=>atan2(sin(a),cos(a));
  const approach=(x,target,rate)=>x+clamp(target-x,-rate,rate);
  const links=new Map(),segments=[],guides=new WeakMap();
  function link([x,z],[u,v]){
    const length=hypot(u-x,v-z);
    if(!length)return;
    const key=x+","+z;
    if(!links.has(key))links.set(key,[]);
    const edge={x,z,length,dx:(u-x)/length,dz:(v-z)/length,yaw:atan2(u-x,z-v),end:u+","+v};
    links.get(key).push(edge);
    segments.push(edge);
  }
  for(const r of nav.roads||[]){
    if(r.width<4 || (r.kind==="lane" && r.name==="Market Square"))continue;
    for(let i=1;i<r.points.length;i++){
      link(r.points[i-1],r.points[i]);
      link(r.points[i],r.points[i-1]);
    }
  }
  const along=(p,e)=>(p.x-e.x)*e.dx+(p.z-e.z)*e.dz;
  function closest(p,heading){
    let best,score=Infinity;
    for(const e of segments){
      const t=clamp(along(p,e),0,e.length);
      const d=(p.x-e.x-e.dx*t)**2+(p.z-e.z-e.dz*t)**2+4*(1-cos(heading-e.yaw));
      if(d<score){best=e;score=d}
    }
    return best;
  }
  // Prefer the straight continuation. A short key or thumb press before
  // a junction reserves a turn without needing to hold it through the bend.
  function branch(e,turn){
    let next,score=Infinity;
    for(const candidate of links.get(e.end)||[]){
      const bend=angle(candidate.yaw-e.yaw);
      if(abs(bend)>2.94)continue;
      const d=abs(bend-turn*1.65);
      if(d<score){next=candidate;score=d}
    }
    return next;
  }
  function guide(p,state,direction,turn){
    const heading=p.yaw+(direction<0?PI:0);
    let g=guides.get(p);
    if(!g || g.direction!==direction || abs(angle(p.yaw-g.yaw))>1.3){
      g={direction,edge:closest(p,heading),yaw:p.yaw};
      guides.set(p,g);
    }
    const drag=angle(p.yaw-g.yaw);
    state.drag=clamp((state.drag||0)+drag,-1,1);
    const intent=turn || (abs(state.drag)>.18?sign(state.drag):0);
    let edge=g.edge;
    if(!edge)return {error:0,limit:20};
    let remaining=edge.length-along(p,edge);
    if(remaining<max(13,abs(p.speed)*1.5) && intent)g.choice=intent*direction;
    let next=branch(edge,g.choice||0);
    if(next && remaining<1.6){
      if(links.get(edge.end).length>2)g.choice=0;
      g.edge=edge=next;
      remaining=edge.length-along(p,edge);
      next=branch(edge,g.choice||0);
    }
    // Aim a few metres ahead along the selected street. The right-hand
    // offset fades at sharp bends so we can take either inside corner.
    const look=3.7+min(2,abs(p.speed)*.12);
    let target=edge,t=along(p,edge)+look,corner=20,fade=1,choice=g.choice;
    // Some approach legs in the square are less than two metres long.
    // Preview a braking distance across these, including the next exit.
    for(let i=0;next && remaining<31 && i<8;i++){
      if(abs(angle(next.yaw-edge.yaw))>.42){
        corner=min(corner,Math.sqrt(20+15*max(0,remaining-4)));
        fade=min(fade,max(0,remaining/7));
      }
      if(remaining<look){target=next;t=look-remaining}
      if(links.get(edge.end).length>2)choice=0;
      edge=next;
      remaining+=edge.length;
      next=branch(edge,choice||0);
    }
    // Leave room to reverse at the end of a spur. The crop and obstacles
    // are still enforced by nav.move even if a road continues beyond them.
    if(!next)corner=min(corner,Math.sqrt(15*max(0,remaining-.5)));
    const offset=direction*(.64+state.steer*.97)*fade;
    const x=target.x+t*target.dx-offset*target.dz;
    const z=target.z+t*target.dz+offset*target.dx;
    const error=angle(atan2(x-p.x,p.z-z)-heading);
    return {error,limit:min(corner,20/(1+6*error*error))};
  }
  function tick(p,state,input,dt){
    const {forward=0,turn=0,fast=false,brake=false}=input;
    const direction=sign(p.speed||forward||1);
    const {error,limit}=guide(p,state,direction,turn);
    state.drag=approach(state.drag,0,dt*.63);
    state.steer=approach(state.steer,clamp(turn+state.drag,-1,1),dt*5);
    const stopping=brake || forward*p.speed<0;
    const target=stopping?0:forward*min(limit,forward<0?5:fast?20:12);
    const rate=stopping?17:!forward?4.7:abs(p.speed)>abs(target)?10:5.7;
    state.braking=stopping || (!!forward && abs(p.speed)>abs(target)+1);
    p.speed=approach(p.speed,target,rate*dt);
    if(p.speed){
      const yawRate=min(2.15,abs(p.speed)*.43+.75);
      const rotation=clamp(error*4.8,-yawRate,yawRate);
      p.yaw+=rotation*dt;
      // The axle spacing is 2.68 m. Show the guided bend as well as manual input.
      state.wheel=clamp(Math.atan(2.68*rotation/p.speed),-.35,.35);
      const d=p.speed*dt;
      const q=nav.move(p.x,p.z,d*sin(p.yaw),-d*cos(p.yaw),"drive");
      const travelled=hypot(q.x-p.x,q.z-p.z);
      if(travelled<abs(d)*.15)p.speed=0;
      state.roll+=direction*travelled/.345;
      p.x=q.x;p.z=q.z;
    }
    state.reverse=p.speed<0;
    if(!p.speed)state.wheel=.35*state.steer;
    guides.get(p).yaw=p.yaw;
  }
  function step(p,input,dt){
    if(p.mode!=="drive")return;
    const state=p.driving??={steer:0,roll:0,braking:false,reverse:false};
    state.reduced=!!input.reduced;
    const count=Math.ceil(dt/.025);
    for(let i=0;i<count;i++)tick(p,state,input,dt/count);
  }
  return {step};
};

// The standard car batches its wheel cylinders into the body. Collect them
// at construction time instead, keeping the shared traffic model untouched.
globalThis.marindiCarBody=function(T,kit,paint){
  const wheels=new T.Group(),axles=new Map();
  function cylinder(parent,color,x,y,z,...args){
    const key=Math.sign(x)+","+z;
    if(!axles.has(key)){
      const wheel=new T.Group();
      wheel.position.set(x,y,z);
      wheel.name=z>0?"Front wheel":"Rear wheel";
      wheels.add(wheel);
      axles.set(key,wheel);
    }
    const wheel=axles.get(key);
    return kit.cylinder(wheel,color,x-wheel.position.x,0,0,...args);
  }
  const car=MarindiVehicle({...kit,cylinder},{kind:"car",paint});
  for(const wheel of wheels.children)kit.finish(wheel);
  wheels.name="Wheels";
  car.add(wheels);
  return car;
};

globalThis.marindiCarView=function(T,kit,car,nav,surface){
  const tail=car.getObjectByName("Tail lights").children[0].material;
  const original=tail.color.clone();
  const reverse=new T.Group(),white=new T.MeshBasicMaterial({color:"#ffffff"});
  for(const s of [-1,1])kit.box(reverse,white,s*.461,.743,-2.195,.089,.133,.012);
  reverse.name="Reverse lights";
  car.add(reverse);
  const red=new T.MeshBasicMaterial({color:"#ff2b0d"});
  const strip=kit.box(car,red,0,1.545,-1.13,.6,.055,.04);
  strip.name="Brake strip";
  const wheels=car.getObjectByName("Wheels").children;
  let previous,driver,reach=7.65,yaw,back=0;
  return function(p,camera,t){
    const s=p.driving;
    strip.visible=!!s?.braking;
    reverse.visible=!!s?.reverse;
    tail.color.copy(s?.braking?red.color:original);
    if(s&&!s.braking)tail.color.multiplyScalar(.24);
    for(const wheel of wheels){
      const turn=wheel.position.z>0&&s?-(s.wheel??.35*s.steer):0;
      wheel.rotation.set(s?.roll||0,turn,0,"YXZ");
    }
    if(!s){driver=undefined;return}
    if(driver!==s){driver=s;previous=t;yaw=p.yaw;reach=7.65;back=0}
    const dt=Math.max(0,Math.min(.1,t-previous));
    previous=t;
    // Keep left/right consistent while backing. Lift the view over the roof
    // and give the driver more road below the rear bumper.
    back+=(+s.reverse-back)*(1-Math.exp(-dt*5));
    const delta=p.yaw-yaw;
    yaw=s.reduced?p.yaw:yaw+Math.atan2(Math.sin(delta),Math.cos(delta))*(1-Math.exp(-dt*8));
    const dx=Math.sin(yaw),dz=-Math.cos(yaw),speed=s.reduced?0:Math.abs(p.speed);
    const ideal=7.65+speed*.07+(s.reduced?0:back);
    reach+=(ideal-reach)*(1-Math.exp(-dt*3));
    for(let d=1;d<reach+.25;d+=.32){
      const x=p.x-dx*d,z=p.z-dz*d;
      if(!nav.free(x,z,"walk")&&!surface.water(x,z)){
        reach=Math.max(.5,d-.45);break;
      }
    }
    const tight=Math.max(0,1-reach/7.65);
    const height=3.21+2.7*back+2.1*tight;
    camera.position.set(p.x-dx*reach,surface.ground(p.x,p.z)+height,p.z-dz*reach);
    camera.rotation.set(p.pitch-.33*back-.99*tight,-yaw,0,"YXZ");
    camera.fov=Math.min(97,camera.fov+speed*.25+8*tight);
    camera.updateProjectionMatrix();
  };
};
