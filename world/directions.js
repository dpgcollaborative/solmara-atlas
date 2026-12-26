// Resolve registered doors via the end of their published walk. A search
// camera can be behind a wall relative to the street, or on another parcel.
// A map marker, by contrast, has no registered approach to append.
globalThis.worldDirections=function(nav,from,to,mode){
  const contact=d=>{
    const point=d.doorId&&d.path?.at(-1);
    return point?{x:point[0],z:point[1]}:d;
  };
  const path=nav.route(contact(from),contact(to),mode);
  if(!path)return null;
  function clear(points){
    for(let i=1;i<points.length;i++){
      const [x,z]=points[i-1],[u,v]=points[i];
      const steps=Math.max(1,Math.ceil(Math.hypot(u-x,v-z)/.15));
      for(let j=0;j<=steps;j++)if(!nav.free(x+(u-x)*j/steps,z+(v-z)*j/steps,mode))return false;
    }
    return true;
  }
  if(!clear(path.points))return null;
  function entry(d,point){
    if(mode!=="walk"||!d.doorId||!d.path||d.path.length<2)return [];
    const tail=d.path.at(-1);
    if(Math.hypot(point[0]-tail[0],point[1]-tail[1])>.5)return [];
    const steps=d.path.slice(1);
    if(!clear([...steps,point]))return [];
    if(point[0]===tail[0]&&point[1]===tail[1])steps.pop();
    return steps;
  }
  const first=entry(from,path.points[0]),last=entry(to,path.points.at(-1));
  return {mode,departure:first.length?"gate":"street",arrival:last.length?"gate":"street",
    path:explorerPath([...first,...path.points,...last.reverse()])};
};
