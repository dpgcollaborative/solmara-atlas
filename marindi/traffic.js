// Market-day motion for the film. Distances are in metres along the actual
// street polylines, with all positions derived from the same playback clock.
globalThis.MarindiTraffic=function(area) {
  const trips=[];
  function trip(points,from,to,kind,paint) {
    const sign=Math.sign(to-from);
    let total=0;
    const sections=[];
    for(let i=1;i<points.length;i++){
      const [x,z]=points[i-1],[a,b]=points[i];
      const length=Math.hypot(a-x,b-z);
      if(!length)continue;
      const yaw=Math.atan2(a-x,b-z);
      sections.push({x,z,begin:total,end:total+length,yaw});
      total+=length;
    }
    function at(t){
      const d=from+(to-from)*t/43;
      const part=sections.find(s=>s.end>=d)??sections.at(-1);
      const u=Math.sin(part.yaw),v=Math.cos(part.yaw);
      const x=part.x+u*(d-part.begin)+v*sign*2.15;
      const z=part.z+v*(d-part.begin)-u*sign*2.15;
      return {x,z,y:area.ground(x,z),yaw:part.yaw+(sign<0?Math.PI:0)};
    }
    trips.push({kind,paint,at});
  }
  const along=(name,...args)=>trip(area.streets[marindiStreets.findIndex(([n])=>n===name)],...args);
  along("River Road",397,698,"bus","#ed8b26");
  along("River Road",734,455,"car","#1d827a");
  along("River Road",977,1255,"van","#fbefd1");
  along("Market Street",650,372,"van","#f6d154");
  along("Market Street",962,1213,"car","#b9392c");
  along("Garden Walk",132,499,"car","#ffe9c2");
  along("School Lane",561,260,"bus","#1e968b");
  along("Clinic Street",380,770,"van","#ce5835");
  along("Civic Avenue",393,110,"car","#d36131");
  along("Quay Lane",21,187,"car","#ffc940");
  for(const {x,z} of area.crossings){
    const d=Math.hypot(x,z);
    if(d<225)continue;
    const path=[[0,0],[x,z]];
    trip(path,d-65,95,"van","#f1b33b");
    trip(path,92,d-74,"car","#167573");
  }
  return trips;
};
