// Refine the drawn waterline against the Atlas polygons. The drainage model
// keeps its 400 m cells and the islands retain their original survey vertices.
globalThis.solmaraShore=function(atlas,grid) {
  const {size,step,coord,coast,index,height,water,project}=grid;
  const patches=new Set(), bands=new Map(), cells=new Map();
  const tile=(x,z)=>Math.floor(x)+256*Math.floor(z);
  function put(map,key,edge) {
    if(!map.has(key)) map.set(key,[]);
    map.get(key).push(edge);
  }
  function ring(feature,level) {
    const points=feature.geometry.coordinates[0].map(project);
    for(let i=1;i<points.length;i++) {
      const [x,z]=points[i-1],[u,v]=points[i],dx=u-x,dz=v-z;
      const length2=dx*dx+dz*dz;
      if(!length2) continue;
      const edge={x,z,dx,dz,length2,level};
      const west=Math.min(x,u),east=Math.max(x,u),north=Math.min(z,v),south=Math.max(z,v);
      for(let j=Math.floor(north);j<=Math.floor(south);j++) put(bands,j,edge);
      for(let j=Math.floor(north-1);j<=Math.floor(south+1);j++) {
        for(let a=Math.floor(west-1);a<=Math.floor(east+1);a++) put(cells,tile(a,j),edge);
      }
      // Mark a narrow strip only. The rest of the country uses the original
      // terrain triangles, including precisely the same diagonal at the seam.
      const count=Math.ceil(Math.sqrt(length2)/(step*.4));
      for(let j=0;j<=count;j++) {
        const a=Math.floor((x+dx*j/count-coord(0))/step);
        const b=Math.floor((z+dz*j/count-coord(0))/step);
        for(let r=b-1;r<=b+1;r++) for(let c=a-1;c<=a+1;c++) patches.add(r*size+c);
      }
    }
  }
  for(const f of atlas.land.features) ring(f,0);
  for(const [i,f] of atlas.lakes.features.entries()) ring(f,.22+.0038*water.lakes[i].level);

  function sample(x,z) {
    const k=index(x,z), original=height(x,z);
    const near=cells.get(tile(x,z));
    if(!near) return {distance:coast[k],level:0,y:original};
    let d2=Infinity,level=0;
    for(const e of near) {
      const a=x-e.x,b=z-e.z;
      const t=Math.max(0,Math.min(1,(a*e.dx+b*e.dz)/e.length2));
      const d=(a-t*e.dx)**2+(b-t*e.dz)**2;
      if(d<d2) {d2=d;level=e.level;}
    }
    let inside=false;
    for(const e of bands.get(Math.floor(z))??[]) {
      if((e.z>z)!==(e.z+e.dz>z) && x<e.x+e.dx*(z-e.z)/e.dz) inside=!inside;
    }
    const distance=(inside?1:-1)*Math.sqrt(d2);
    // Intersect a gently sloping beach with a level plane. Taper back to the
    // unmodified mesh within one cell, retaining a low bank around each lake.
    const blend=Math.max(0,Math.min(1,(distance-.07)/.23));
    const beach=level+(level?.10:1.04)*Math.max(-.25,distance);
    const y=distance>=.30 ? original : beach+(Math.max(level+.001,original)-beach)*blend;
    // Beyond a lake outlet the downstream terrain can be below lake level.
    // Lower the hidden part of the water plane under that dry ground.
    if(distance>.001) level=Math.min(level,y-.0001);
    return {distance,level,y};
  }
  return {patches,sample};
};
