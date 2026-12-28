// The manual pilot owns only the current pose. A new stop, recorded shot or
// ground pose carries no momentum and starts with its normal camera.
globalThis.marindiFlightControls=function(plan){
  const half=plan.half??500;
  const {min,max,sin,cos,abs}=Math;
  const clamp=(n,lo,hi)=>min(hi,max(lo,n));
  function step(p,input,dt){
    if(p.mode!=="fly"||dt<=0)return;
    const {forward=0,turn=0,side=0,rise=0,fast=false,brake=false,reduced=false}=input;
    const f=p.flight??={turn:0,side:0,lift:0,bank:0,pitch:0,chase:0};
    // Keep fast turns consistent even if drawing a new tile took a frame.
    const count=Math.ceil(dt*60),h=dt/count;
    function ease(value,target,rate){
      const next=target+(value-target)*Math.exp(-rate*h);
      return abs(target-next)<.015?target:next;
    }
    for(let i=0;i<count;i++){
      const cruise=min(96,24+p.height*.38);
      const thrust=brake?0:forward*cruise*(fast?1.8:1);
      const climb=brake?0:rise*clamp(p.height*.92,23,110);
      const drift=brake?0:side*min(65,cruise*.75);
      p.speed=ease(p.speed,thrust,brake?24:thrust?4.7:8);
      f.side=ease(f.side,drift,brake?24:10);
      f.lift=ease(f.lift,climb,brake?24:9);
      f.turn=ease(f.turn,turn*1.72/(1+abs(p.speed)/160),12);
      const yaw=p.yaw+f.turn*h*.5;
      p.yaw+=f.turn*h;
      p.x=clamp(p.x+h*(sin(yaw)*p.speed+cos(yaw)*f.side),-half,half);
      p.z=clamp(p.z+h*(-cos(yaw)*p.speed+sin(yaw)*f.side),-half,half);
      const altitude=p.height+h*f.lift;
      p.height=clamp(altitude,min(20,p.height),760);
      if(altitude!==p.height)f.lift=0;

      // Reverse, strafing and turning in place remain map controls. The
      // aircraft comes into shot with forward thrust, then glides out.
      const glide=f.chase===1&&!thrust;
      const chase=p.speed>5&&p.height>=20&&(thrust>0||glide);
      f.chase=reduced?0:clamp(f.chase+h*(chase?1.8:-2.3),0,1);
      f.bank=reduced?0:ease(f.bank,-clamp(f.turn*.32+f.side*.003,-.52,.52),8);
      f.pitch=ease(f.pitch,.44*Math.tanh(f.lift/24),7);
    }
    if(!p.speed&&!f.turn&&!f.side&&!f.lift&&!f.chase)delete p.flight;
  }
  return {step};
};

// The Sunbird, a short-field two-seater. The propeller and the rest of the
// airframe are separate batches, in metres with the nose along local -Z.
globalThis.marindiPlane=function(T,kit,scene){
  const plane=new T.Group(),prop=new T.Group();
  plane.name="Sunbird";prop.name="Propeller";
  const gold="#ffb02b",red="#d74525",cream="#fff1cd",teal="#096462";
  const tyre="#292b2d",glass="#214660",metal="#a9c1bc";
  const beam=(...args)=>kit.beam(plane,...args);
  const ball=(...args)=>kit.sphere(plane,...args);
  const drum=(c,y,z,a,b,length)=>kit.cylinder(plane,c,0,y,z,a,b,length,20).rotation.x=Math.PI/2;
  // Loft elliptical sections along the spine or a wing. Adjacent sections
  // share an outline so bands of paint wrap right round the leading edge.
  function skin(colour,rings,side=0){
    const xyz=[],index=[],n=16;
    for(const [along,y,offset,radius,depth] of rings){
      const start=xyz.length/3;
      for(let j=0;j<n;j++){
        const a=j*2*Math.PI/n,u=radius*Math.cos(a);
        // Rotate the section a quarter turn around Y for each wing. Rotating
        // both axes together preserves outward winding on both sides.
        xyz.push(side?side*along:offset+u,y+depth*Math.sin(a),side?offset-side*u:along);
        if(start){
          const k=start+j,l=start+(j+1)%n;
          index.push(k-n,l-n,k,k,l-n,l);
        }
      }
    }
    const geometry=new T.BufferGeometry();
    geometry.setAttribute("position",new T.Float32BufferAttribute(xyz,3));
    geometry.setIndex(index);
    geometry.computeVertexNormals();
    kit.mesh(plane,colour,geometry);
  }
  skin(teal,[[-2,.04,0,.54,.54],[-1.28,0,0,.66,.65],[.36,0,0,.7,.68],
    [1.32,.02,0,.55,.49],[3.86,.24,0,.14,.17],[4.12,.24,0,0,0]]);
  drum(red,.04,-2.16,.57,.57,.47);
  drum(cream,.04,-1.92,.58,.58,.12);
  drum(tyre,.04,-2.40,.49,.49,.06);
  ball(glass,0,.47,-.29,.657,.59,1.28,18);
  ball("#598498",0,.56,.05,.61,.49,1.04,18);
  for(const s of [-1,1]){
    const wing=(colour,...rings)=>skin(colour,rings,s);
    const section=(x,y,r,d)=>[x,y,-.55+x*.038,r,d];
    const root=section(0,1.04,.92,.13),outer=section(3.43,1.19,.76,.104);
    const stripe=section(3.78,1.21,.74,.1),cap=section(4.29,1.23,.7,.093);
    wing(gold,root,outer);
    wing(cream,outer,stripe);
    wing(teal,stripe,cap);
    wing(red,cap,section(4.69,1.26,.62,.082),section(4.88,1.27,.39,.06),section(4.95,1.28,0,0));
    ball(s===1?"#46cf99":"#f44e35",4.87*s,1.27,-.63,.085,.066,.135);
    beam(metal,[s*.5,-.35,-.2],[s*3.23,1.16,-.76],.067);
    beam(cream,[s*.55,.08,.56],[s*.44,1,.04],.078);
    beam(cream,[s*.58,.05,-1.11],[s*.4,1,-1.06],.078);
    beam(cream,[s*.63,-.03,.82],[s*.144,.24,3.8],.066);
    beam(teal,[s*.39,-.35,.17],[s*.98,-1.03,-.74],.12);
    beam(metal,[s*.38,-.37,-1.13],[s*.98,-1.03,-.74],.094);
    kit.cylinder(plane,tyre,s*1.02,-1.07,-.74,.34,.34,.25,18).rotation.z=Math.PI/2;
    ball(gold,s*1.15,-1.07,-.74,.041,.19,.19);
    ball(red,s*1.43,.34,3.49,.31,.06,.37);
    ball(gold,s*.69,.34,3.49,.85,.084,.496);
    kit.sphere(prop,tyre,0,s*.65,0,.093,.65,.054);
    kit.sphere(prop,gold,0,s*1.2,0,.055,.121,.043);
  }
  ball(red,0,.74,3.75,.094,.92,.49).rotation.x=.32;
  beam(cream,[0,.82,3.28],[0,1.14,4.23],.195,.12);
  ball(tyre,0,-.077,3.65,.084,.158,.158);
  ball(gold,0,.04,-2.53,.237,.237,.32);
  prop.position.set(0,.04,-2.49);
  kit.finish(plane);plane.add(kit.finish(prop));
  // The moving craft must not leave a stationary shadow in the cached map.
  plane.traverse(o=>{o.castShadow=o.receiveShadow=false});
  plane.visible=false;
  scene.add(plane);
  const boom=new T.Vector3();
  return function update(p,camera,t){
    const f=p.flight;
    const chase=p.mode==="fly"&&f?f.chase:0;
    plane.visible=chase>.42;
    if(!chase)return;
    plane.position.copy(camera.position);
    plane.rotation.set(f.pitch,-p.yaw,f.bank,"YXZ");
    prop.rotation.z=t*31;
    const q=chase*chase*(3-2*chase);
    const look=Math.max(-.48,Math.min(.08,p.pitch))*.55-.08+f.pitch*.34;
    camera.rotation.set(p.pitch+(look-p.pitch)*q,-p.yaw+f.turn*q*.09,f.bank*q*.09,"YXZ");
    // Let the plane climb into the shot from below, even at full bank.
    // Looking skyward must never lower the chase camera towards the roofs.
    const tan=Math.tan(camera.fov*Math.PI/360);
    const span=5/Math.min(.405,.56*camera.aspect);
    boom.set(0,span*q*(.41+1.1*(1-q)),span*q/tan).applyQuaternion(camera.quaternion);
    boom.y=Math.max(0,boom.y);
    camera.position.add(boom);
    boom.set(0,-span*(1-q),0).applyQuaternion(camera.quaternion);
    plane.position.add(boom);
  };
};
