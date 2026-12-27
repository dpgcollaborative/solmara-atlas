// Plan coordinates in km east and south of (79.6, -10.4), heights in metres.
// The coarse Atlas field still defines the plains, western hills and low coasts.
// These control lines define the divides, not the paths of individual streams.
globalThis.volcanicRelief = function (grid,samples) {
  const {size,coord,coast,metres,index,project,places,elevation}=grid;
  const smooth=t=>t<=0?0:t>=1?1:t*t*(3-2*t);
  const peaks=samples.filter(p=>[2470,3000,2410].includes(p[2])).map(p=>{
    const k=index(...project(p));
    return [coord(k%size),coord(Math.floor(k/size)),p[2]];
  });
  const [north,central,south]=peaks;
  const divides=[
    // Northern shield, with a divide curving west above Fenyr.
    [160,[3,-26,990],[10,-27,1430],[15,-24,1320],[20,-25,1760],north,[33,-26,1870],[36,-31,920]],
    [190,[15,-24,1320],[10,-17,1550],[4,-16,1160],[-5,-12,680]],
    [210,north,[30,-17,1720],[26,-13,1020]],
    [175,north,[36,-19,1410],[41,-15,730]],
    // Eroded central massif. Two horns enclose an east-facing amphitheatre.
    [235,[26,-13,1020],[22,-9,1940],central,[30,-6,2260],[35,-4,1820],[40,-1,810]],
    [230,central,[23,1,2270],[27,6,1940],[33,7,1530],[37,5,1090]],
    [185,central,[17,-4,2020],[12,-8,1580],[6,-7,1230],[1,-10,830]],
    [200,[17,-4,2020],[13,1,1650],[8,3,1210],[3,2,670]],
    [210,[23,1,2270],[18,8,1380],[19,12,850]],
    // Older, deeply split southern backbone and the Orvan spur.
    [155,[19,12,850],[13,15,1550],[10,20,1740],south,[20,24,1760],[26,21,1450],[33,22,1040]],
    [178,south,[19,30,1620],[18,36,1170],[12,44,660],[14,50,370]],
    [185,[19,30,1620],[24,28,1430],[30,31,1130]],
    [176,[26,21,1450],[29,16,1280],[34,13,1490],[39,12,1030],[43,9,520]]
  ];
  const segments=[];
  for (const [slope,...ridge] of divides) {
    for(let i=1;i<ridge.length;i++) {
      const [a,b,h]=ridge[i-1],[x,z,m]=ridge[i];
      const u=x-a,v=z-b;
      segments.push({a,b,h,u,v,r:1/(u*u+v*v),rise:m-h,slope});
    }
  }

  // Coherent distortion at multiple scales keeps spurs continuous across the
  // junctions. With no per-frame randomness the same grid can be exported.
  function noise(x,z) {
    const a=Math.floor(x),b=Math.floor(z),u=smooth(x-a),v=smooth(z-b);
    function hash(i,j) {
      let n=Math.imul(i,374761393)+Math.imul(j,668265263);
      n=Math.imul(n^(n>>>13),1274126177);
      return (n^(n>>>16))/2147483648;
    }
    return (hash(a,b)*(1-u)+hash(a+1,b)*u)*(1-v)
      +(hash(a,b+1)*(1-u)+hash(a+1,b+1)*u)*v;
  }

  for (let k=0;k<metres.length;k++) {
    if (coast[k]<=0) continue;
    const x=coord(k%size),z=coord(Math.floor(k/size)),old=metres[k];
    const blend=smooth((x+27)/16)*smooth((old-100)/750);
    const edge=Math.min(1,coast[k]/2);
    // Both lakes occupy low ground. Their banks do not taper to sea level.
    const lake=(Math.hypot(x-11,z+40.5)<4 || Math.hypot(x+47,z+7.4)<2.5);
    let h=old;
    if (blend>0) {
      const distance=Math.min(...peaks.map(([a,b])=>Math.hypot(x-a,z-b)));
      const warp=smooth(distance/3.5);
      const east=x+warp*(1.55*noise(x/5,z/5)+.46*noise(x/2,z/2));
      const southward=z+warp*(1.44*noise(z/6,x/6)+.47*noise(z/2,x/2));
      let crest=0;
      for (const {a,b,h,u,v,r,rise,slope} of segments) {
        const dx=east-a,dz=southward-b;
        const t=Math.max(0,Math.min(1,(dx*u+dz*v)*r));
        const d=Math.hypot(dx-u*t,dz-v*t);
        crest=Math.max(crest,h+rise*t-slope*d);
      }
      const foothills=old*(.34+.09*noise(x/7,z/7));
      const spur=warp*(105*noise(x/3,z/3)+59*noise(x/1.6,z/1.6)+26*noise(x/.85,z/.85));
      const valley=Math.max(foothills,crest)+spur*smooth(old/900);
      h=old+(valley-old)*blend;

      // A collapsed flank, incised through the eastern rim. The floor drops
      // towards a narrow outlet. Leave a second, smaller ravine to the west.
      const bend=z-.22-.115*(x-30)-.58*noise(x/2.5,8)-.57*Math.sin(.82*x);
      const rim=Math.hypot((x-30.8)/4.8,bend/4.15)+.09*noise(x/1.5,z/1.5);
      const throat=smooth((x-29)/3)*smooth((47-x)/6)*smooth((2-Math.abs(bend))/1.85);
      const bowl=smooth((1.13-rim)/.43);
      // A remnant of the original divide splits the headwater ravines.
      const fin=380*smooth((32-x)/4.8)*smooth((1.45-Math.abs(z-.16-.095*(x-27)-.26*noise(x/2,3)))/1.45);
      const floor=800-43*(x-28)+62*Math.abs(bend)+.56*spur+fin;
      h-=Math.max(0,h-floor)*Math.max(bowl,throat);
      const gorge=Math.abs(z+12+.08*x-2.1*Math.sin(.42*x)-.87*noise(x/2.8,2)-.22*noise(x,4));
      h-=Math.max(0,h-300-22*x)*smooth((19-x)/6)*smooth((2.8-gorge)/2.75)*blend;
    }
    if(x<-59 && z>2) {
      // Nor's five original centroids cannot resolve the spine above the port.
      const ridge=168-46*Math.abs(x+61.7+.58*(z-5))-38*Math.abs(z-5.3);
      h=Math.max(h,ridge+14*noise(x/.86,z/.86));
    }
    metres[k]=Math.max(1,h*(lake?1:edge));
  }

  // Gentle terraces use the *new* local ground, with a feathered margin.
  // Never transplant old elevations onto a newly cut valley floor.
  const unbenched=metres.slice();
  const weights=new Float32Array(metres.length);
  const centres=places.map(([x,z])=>[x,z,elevation(x,z)]);
  for (const [x,z,h] of centres) {
    const center=index(x,z);
    for(let j=-4;j<=4;j++) for(let i=-4;i<=4;i++) {
      const k=center+i+j*size;
      if(coast[k]<=0) continue;
      const d=Math.hypot(coord(k%size)-x,coord(Math.floor(k/size))-z);
      const cliff=smooth((Math.abs(unbenched[k]-h)-200)/120);
      const w=.85*smooth((1.45-d)/1.12)+.1*cliff*smooth((1-d)/.45);
      if (w<=weights[k]) continue;
      weights[k]=w;
      metres[k]=unbenched[k]+w*(h-unbenched[k]);
    }
  }
};
