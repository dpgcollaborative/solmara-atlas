// Clip only the animation. All map distances and times come from Atlas journeys.
// The regional graph stops at MK-001. At street scale we use its perimeter.
globalThis.explorerJourneys = function(data,nav) {
  function local(trip){
    const full=explorerPath(trip.points);
    const points=[];
    let inside=false;
    for(let d=0;d<full.length;d+=1){
      const sample=full.at(d);
      const side=trip.mode==="drive"?2.08:0;
      const x=sample.x+Math.cos(sample.yaw)*side,z=sample.z+Math.sin(sample.yaw)*side;
      if(!nav.inside(x,z))continue;
      if(Math.abs(x)<41 && z>-45 && z<69)break;
      if(!inside || d%3===0)points.push([x,z]);
      inside=true;
    }
    if(!points.length)throw Error("Journey does not reach the district");
    if(trip.mode==="walk"){
      // Market Walk meets the back of the market. Follow the west pavement
      // and use the south crossing to reach the central aisle.
      if(points.at(-1)[1]<-40)points.push([-18,-45],[-38,-45],[-41,-42]);
      points.push([-41,66],[-38,69],[-3,69],[0,66],[0,29]);
    }
    return explorerPath(points);
  }
  return Object.fromEntries(Object.entries(data.journeys).map(([name,trip])=>[name,local(trip)]));
};

// Join the original film as it crosses the river. Stay inside the high
// resolution square, even while the opening view looks out to the mountains.
globalThis.explorerTour=function(start,surface) {
  const flight=MarindiFlight(),begin=13;
  const mix=(a,b,t)=>a+(b-a)*t;
  const join=6.5;
  const landing=flight.at(begin+join).eye;
  const before=flight.at(begin+join-.01).eye;
  function at(seconds,aspect) {
    const time=seconds+begin;
    const {eye,look,fov,chapter}=flight.at(time,aspect);
    const dx=look[0]-eye[0],dz=look[2]-eye[2];
    const u=Math.min(1,seconds/join),w=u*u*(3-2*u);
    function track(from,axis){
      if(seconds>=join)return eye[axis];
      const velocity=(landing[axis]-before[axis])/.01;
      return mix(from,landing[axis],w)+velocity*join*u*u*(u-1);
    }
    const x=track(start.x,0),z=track(start.z,2);
    const yaw=mix(start.yaw,Math.atan2(dx,-dz),w);
    const pitch=mix(start.pitch,Math.atan2(look[1]-eye[1],Math.hypot(dx,dz)),w);
    const height=track(start.height+surface.ground(start.x,start.z),1)-surface.ground(x,z);
    const frameFov=mix(aspect>1?60:79,fov+Math.max(0,time-34)*.94,w);
    const {title,place}=flight.chapters[chapter];
    return {x,z,height,yaw,pitch,frameFov,title,caption:place};
  }
  return {length:flight.duration-begin,at};
};
