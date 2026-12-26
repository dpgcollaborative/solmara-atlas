globalThis.orchardWalk=function(s){
  const {route,stops}=s;
  const {sin,cos,hypot,atan2}=Math;
  const opening={x:-449.64,z:-165.42,pitch:.037,yaw:1.482,height:1.56,fov:54};
  const inside=(x,z)=>route.nearest(x,z).distance<23;
  function move(p,forward,side){
    const steps=Math.max(1,Math.ceil(hypot(forward,side)/.17));
    const dx=(forward*sin(p.yaw)+side*cos(p.yaw))/steps,dz=(-forward*cos(p.yaw)+side*sin(p.yaw))/steps;
    function enter(x,z){
      if(!inside(x,z) || !s.clear(x,z))return false;
      p.x=x;p.z=z;return true;
    }
    for(let i=0;i<steps;i++){
      if(enter(p.x+dx,p.z+dz))continue;
      if(Math.abs(dx)>1e-8 && enter(p.x+dx,p.z))continue;
      if(Math.abs(dz)>1e-8 && enter(p.x,p.z+dz))continue;
      return false;
    }
    return true;
  }
  const clamp=x=>Math.max(0,Math.min(1,x));
  const ease=x=>clamp(x)**2*(3-2*clamp(x));
  function pose(m){
    const {x,z}=route.at(m),a=route.at(m-2.9),b=route.at(m+4.4);
    let yaw=atan2(b.x-a.x,a.z-b.z);
    const look=(start,end,tx,tz,weight)=>{
      const strength=weight*ease((m-start)/5)*ease((end-m)/5);
      const turn=atan2(tx-x,z-tz)-yaw;
      yaw+=atan2(sin(turn),cos(turn))*strength;
    };
    look(13,36,-438.36,-168.74,.34);
    look(48,64,-418.61,-163.3,.19);
    look(80,100,-447,-149,.23);
    look(184,210,-471.79,-188,1);
    const finish=ease((m-193)/7);
    return {x,z,yaw,pitch:.022-.252*finish,height:1.56,fov:56+20*finish};
  }
  function spot(i,portrait=false){
    const p=pose(stops[i].metres);
    if(i===0)return {...opening,yaw:opening.yaw-(portrait?.127:0)};
    return Object.assign(p,[
      {},{x:-440.22,z:-164.27,yaw:portrait?.157:.023,pitch:.053,fov:portrait?65:59},
      {yaw:.065,pitch:.045},{yaw:-1.264,pitch:.026},
      {yaw:.275,pitch:.026},{x:-476.68,z:-182.96,yaw:.794,pitch:.08,fov:55}
    ][i]);
  }
  return {opening,pose,move,inside,spot};
};
