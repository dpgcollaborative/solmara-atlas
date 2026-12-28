// A trail belongs to one play session. Launch poses are optional shortcuts,
// and are separate from the targets so that every stamp needs active play.
globalThis.worldDiscovery=function(plan,nav,travel){
  const {atan2,cos,sin,hypot,min,max}=Math;
  const {stops}=travel;
  const bridge=plan.data.bridges.find(b=>b.name==="Island Road");
  const bend=stops.bend||stops.air;
  const river={...explorerPath(plan.data.river).nearest(bend.x,bend.z),height:bend.height};
  const {crossing,walk}=nav.paths;
  // Match the right-hand lane used by the Island Road tour.
  function lane(m){
    const {x,z,yaw}=crossing.at(m);
    return {x:x+1.48*cos(yaw),z:z+1.48*sin(yaw)};
  }
  const bank=lane(crossing.nearest(bridge.x,bridge.z).along+68);
  const school=nav.roads.find(r=>r.id==="NE-e272906fd4ad7ed1");
  const [x,z]=walk.points[1],corner={x,z};
  const home=plan.doors.find(d=>d.doorId==="D-0516-10584");
  const hall=plan.doors.find(d=>d.siteId==="MK-001");
  const bearing=(p,q)=>atan2(q.x-p.x,p.z-q.z);
  const starts=[];
  function stamp(id,title,action,mode,start,target,radius,pitch){
    const {x,z}=target;
    starts.push({mode,x:start.x,z:start.z,yaw:bearing(start,target),pitch,speed:0,
      height:mode==="fly"?start.height:1.62,fov:mode==="drive"?64:60});
    return Object.freeze({id,title,action,mode,x,z,radius});
  }
  const stamps=Object.freeze([
    stamp("river",plan.data.riverName,"Fly over the bridge to catch the ring.","fly",river,bridge,23,-.14),
    stamp("island","Island Road","Drive across the bridge to the far bank.","drive",lane(0),bank,4,-.17),
    stamp("school",school.name,"Pedal up to the Orchard turn.","bike",school.path.at(42),corner,3,-.08),
    stamp("orchard",home.title,"Walk to the house by the mango tree.","walk",corner,stops.home,1.65,.025),
    stamp("market","Market Square","Find the big doors on the south side.","walk",nav.snap(0,69,"walk"),hall,1.8,.07),
    stamp("stall","Stall 12","Walk down the aisle to meet Elvessa.","walk",hall,stops.stall,1.2,0)
  ]);
  const limit={fly:186,drive:21,bike:11,walk:7}; // Includes full thrust and sideways drift.
  let earned=0,active=false,previous=null,metres=0;
  function start(){active=true;previous=null;metres=0}
  function stop(){active=false}
  function reset(){earned=0;start()}
  function nearby(){
    if(!starts[earned])return null;
    start();
    const p={...starts[earned]};
    previous={...p};
    return p;
  }
  function status(p){
    const next=active&&stamps[earned];
    let target=null;
    if(next){
      const angle=bearing(p,next)-p.yaw;
      target={...next,distance:hypot(next.x-p.x,next.z-p.z),direction:atan2(sin(angle),cos(angle))};
    }
    return {active,stamps,earned,total:stamps.length,done:earned===stamps.length,target,event:null};
  }
  function update(p,dt,manual){
    const next=active&&stamps[earned];
    let event=null;
    if(next){
      if(manual&&previous&&previous.mode===next.mode&&p.mode===next.mode&&dt>0){
        const dx=p.x-previous.x,dz=p.z-previous.z;
        const step=hypot(dx,dz);
        // Reject discontinuities, including a bookmark jump in the same mode.
        if(step>limit[p.mode]*dt)metres=0;
        else if(step>0){
          metres+=step;
          // Even a fast flight can cross the whole ring between frames.
          const x=next.x-previous.x,z=next.z-previous.z;
          const f=max(0,min(1,(x*dx+z*dz)/(step*step)));
          if(metres>=next.radius&&hypot(x-f*dx,z-f*dz)<=next.radius){
            event=next;earned++;metres=0;
          }
        }
      }else metres=0;
      previous=manual?{x:p.x,z:p.z,mode:p.mode}:null;
    }
    return {...status(p),event};
  }
  return {start,stop,reset,nearby,update,status};
};

// One reusable gold hoop and a sea-glass rim. The sky ring follows cruising
// height so the same horizontal route works with keyboard or touch controls.
globalThis.worldDiscoveryMarker=function(T,surface){
  const group=new T.Group();
  group.name="Marindi trail";
  group.visible=false;
  function mesh(geometry,color){
    const m=new T.Mesh(geometry,new T.MeshBasicMaterial({color,toneMapped:false}));
    group.add(m);
    return m;
  }
  mesh(new T.TorusGeometry(1.075,.032,6,56),"#14e0ce");
  mesh(new T.TorusGeometry(1,.052,8,56),"#ffbf35");
  const glint=mesh(new T.OctahedronGeometry(.17),"#fff5b9");
  glint.scale.y=1.48;
  function update(target,p,t){
    group.visible=!!target;
    if(!target)return;
    const {x,z,mode,radius}=target;
    const height=mode==="fly"?(p.mode==="fly"?p.height:46):mode==="walk"?1.25:1.06;
    group.position.set(x,surface.ground(x,z)+height,z);
    group.rotation.y=Math.atan2(p.x-x,p.z-z);
    group.scale.setScalar(radius);
    glint.position.y=1.16+.04*Math.sin(t*2.7);
    glint.rotation.y=t*1.7;
  }
  return {group,update};
};
