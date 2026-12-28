// Illustrative traffic in the wider crop. All motion uses the same local
// metres and simulation clock as the guided journeys, including on replay.
globalThis.worldCorridor=function(T,kit,plan,surface,nav,residents){
  const group=new T.Group(),traffic=[],people=[];
  group.name="Outer streets";
  if(!plan.data.region)return {group,update(){}};
  const {min,max,sin,cos,hypot,PI}=Math;
  const ease=(x,a,b)=>T.MathUtils.smoothstep(x,a,b);
  // Both of these reaches progress strictly east. Join the pieces at the
  // actual shared nodes, including the cut between the old and new bakes.
  function street(name,kind){
    const legs=[];
    for(const r of nav.roads){
      if(r.name!==name || r.kind!==kind)continue;
      for(let i=1;i<r.points.length;i++){
        const a=r.points[i-1],b=r.points[i];
        if(kind==="alignment" && (a[1]<0 || b[1]<0))continue;
        legs.push(a[0]<b[0]?[a,b]:[b,a]);
      }
    }
    legs.sort((a,b)=>a[0][0]-b[0][0]);
    const points=[legs[0][0]],distance=[0];
    for(const [a,b] of legs){
      if(a[0]!==points.at(-1)[0] || a[1]!==points.at(-1)[1])throw Error("Disconnected "+name);
      distance.push(distance.at(-1)+hypot(b[0]-a[0],b[1]-a[1]));
      points.push(b);
    }
    const path=explorerPath(points);
    function along(x){
      const i=points.findIndex(p=>p[0]>=x);
      if(i<1)return i===0?0:path.length;
      const t=(x-points[i-1][0])/(points[i][0]-points[i-1][0]);
      return distance[i-1]+t*(distance[i]-distance[i-1]);
    }
    return {path,along};
  }
  const island=street("Island Road","alignment"),hospital=street("Hospital Road","street");
  let patch;
  function addPaint(model,materials){
    model.traverse(o=>{
      if(!o.isMesh)return;
      o.material=o.material.clone();
      materials.push({m:o.material,opacity:o.material.opacity,transparent:o.material.transparent});
    });
  }
  function vehicle(road,kind,paint,phase,speed,lane){
    const bike=kind==="Courier";
    const model=bike?residents?.getObjectByName("Courier")?.clone():MarindiVehicle(kit,{kind,paint});
    if(!model)return;
    if(!patch)patch=model.children.find(m=>m.material?.transparent);
    if(bike){
      const shade=patch.clone();
      shade.scale.set(.85,1,2.1);
      model.add(shade);
    }
    if(kind==="bus")kit.sign(model,"ISLAND ROAD",0,2.49,4.52,1.56,.26,{bg:"#193934",ink:"#ffcc66"});
    const wheels=model.children.filter(c=>c.name==="Wheel");
    const start=road===island?road.along(560):10;
    const end=road===island?road.along(1493):road.path.length-10;
    // Keep fades private to each passing vehicle. The kit shares materials
    // with parked cars and the original courier back in Orchard Lane.
    const materials=[];
    addPaint(model,materials);
    model.visible=false;
    group.add(model);
    traffic.push({model,road,start,end,lane,phase,speed,materials,wheels,
      radius:bike?.43:kind==="bus"?1.28:1.14,half:bike?1:kind==="bus"?4.8:2.5});
  }
  // Opposite the guided car on the valley approach. Common speed keeps
  // the headway between successive buses, vans and the scooter constant.
  vehicle(island,"van","#f4cd83",126,10.4,2.08);
  vehicle(island,"Courier",null,372,10.4,2.68);
  vehicle(island,"car","#289789",624,10.4,2.08);
  vehicle(island,"van","#c36143",850,10.4,2.08);
  vehicle(island,"bus","#dfa02e",1084,10.4,2.08);
  vehicle(hospital,"van","#91b7ad",118,7.3,-1.69);
  vehicle(hospital,"car","#cf7247",510,7.3,-1.69);
  vehicle(hospital,"Courier",null,535,6.7,1.92);

  // Unbroken sidewalk runs between dropped kerbs. Turn in a small arc
  // across the slab so people never step off the kerb at the end of a run.
  function walk(road,side,from,to,seed){
    const start=road.along(from),length=road.along(to)-start;
    const actor=MarindiPerson(kit,{seed,walk:true}),model=actor.group;
    const shade=patch.clone();
    shade.scale.set(.66,1,.75);
    shade.position.y=.008;
    model.add(shade);
    model.name="Walker";
    model.visible=false;
    group.add(model);
    people.push({actor,model,path:road.path,start,length,offset:side*(road===island?5.3:3.8),
      phase:length*((seed*.721)%2),speed:1.02+.047*(seed%6)});
  }
  for(const [i,[side,x,end]] of [
    [-1,611,646],[1,651,699],[-1,690,754],[1,794,826],[-1,859,886],
    [-1,907,932],[1,948,1007],[-1,1024,1083],[1,1104,1147],
    [-1,1194,1210],[1,1244,1293],[-1,1361,1423]
  ].entries())walk(island,side,x,end,31+i);
  for(const [i,[side,x,end]] of [
    [-1,307,336],[-1,376,401],[1,412,430],[-1,451,473],
    [1,495,526],[-1,501,541],[1,581,603],[-1,632,677]
  ].entries())walk(hospital,side,x,end,56+i);
  group.traverse(o=>{if(o.isMesh)o.castShadow=false});

  function update(t,p,wet){
    const far=p.height>130?560:wet?195:275;
    for(const {model,road,start,end,lane,phase,speed,materials,wheels,radius,half} of traffic){
      const d=(phase+t*speed)%(end-start),dir=Math.sign(lane);
      const s=dir>0?start+d:end-d;
      const point=road.path.at(s),dx=p.x-point.x,dz=p.z-point.z;
      model.visible=false;
      if(dx*dx+dz*dz>far*far)continue;
      const a=road.path.at(s-4),b=road.path.at(s+4),yaw=Math.atan2(b.x-a.x,a.z-b.z);
      const u=sin(yaw),v=cos(yaw),x=point.x+v*lane,z=point.z+u*lane;
      // Yield visibility if a free-steering player moves into this lane.
      const across=Math.abs(dx*v+dz*u-lane),along=Math.abs(dx*u-dz*v);
      const width=radius+(p.mode==="drive"?1.14:.46);
      const clear=p.mode==="fly"?1:max(ease(across,width,width+.08),ease(along,half+3,half+11));
      const alpha=min(clear,ease(min(d,end-start-d),2,28),1-ease(hypot(dx,dz),far-42,far));
      if(alpha<=0 || !nav.free(x,z,"drive"))continue;
      for(const {m,opacity,transparent} of materials){
        m.opacity=alpha*opacity;
        const blend=transparent||alpha<1;
        if(m.transparent!==blend){
          m.transparent=blend;
          m.needsUpdate=true;
        }
      }
      const rise=surface.ground(x+u*half,z-v*half)-surface.ground(x-u*half,z+v*half);
      model.visible=true;
      model.position.set(x,surface.ground(x,z)+(road===island?.034:.02),z);
      model.rotation.set(-Math.atan2(dir*rise,2*half),dir>0?PI-yaw:-yaw,0,"YXZ");
      for(const wheel of wheels)wheel.rotation.x=d/.244;
    }
    for(const {actor,model,path,start,length,offset,phase,speed} of people){
      model.visible=false;
      if(p.height>95)continue;
      const mid=path.at(start+length/2);
      if(hypot(mid.x-p.x,mid.z-p.z)>90+length/2)continue;
      // Slow to half stride for the turn without reversing in place.
      const lap=length+.38*PI,d=(phase+t*speed)%(2*lap),leg=d%lap,dir=d<lap?1:-1;
      const q=path.at(start+(dir>0?min(leg,length):max(length-leg,0)));
      const turn=max(0,leg-length)/.38;
      const yaw=q.yaw+(dir>0?0:PI)-turn;
      const x=q.x+offset*cos(q.yaw)+.19*cos(yaw),z=q.z+offset*sin(q.yaw)+.19*sin(yaw);
      const distance=hypot(x-p.x,z-p.z);
      if(distance>90 || (p.mode!=="fly"&&distance<.85) || !nav.free(x,z,"walk"))continue;
      model.visible=true;
      model.position.set(x,surface.ground(x,z)+.183,z);
      model.rotation.y=PI-yaw;
      actor.update(t*speed);
    }
  }
  function installFreight(fit){
    for(const entry of traffic){
      if(entry.model.name!=="van")continue;
      const body=fit(entry.model);
      addPaint(body,entry.materials);
      entry.radius=1.2;
      entry.half=2.61;
    }
  }
  return {group,update,installFreight};
};
