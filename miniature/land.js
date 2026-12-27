// Even/odd scanline fill in the same local grid for shores, fields and radio.
globalThis.solmaraRaster = function ({size,coord,step,project},geometry,visitCell) {
  const {type,coordinates}=geometry;
  for (const polygon of type==="Polygon"?[coordinates]:coordinates) {
    const rings=polygon.map(r=>r.map(project));
    for (let j=0;j<size;j++) {
      const z=coord(j),xs=[];
      for(const ring of rings) for(let i=1;i<ring.length;i++) {
        const [a,b]=ring[i-1],[x,y]=ring[i];
        if ((b>z)!==(y>z)) xs.push(a+(x-a)*(z-b)/(y-b));
      }
      xs.sort((a,b)=>a-b);
      for(let i=0;i<xs.length;i+=2) {
        const left=Math.max(0,Math.ceil((xs[i]-coord(0))/step));
        const right=Math.min(size,Math.ceil((xs[i+1]-coord(0))/step));
        for(let u=left;u<right;u++) visitCell(j*size+u);
      }
    }
  }
};

// Local kilometres, east and south positive. Keep geographic inputs in lon/lat.
globalThis.solmaraLand = function (atlas, samples, gazetteer, reliefModel) {
  const project = ([lon,lat]) => [(lon - 79.6) * 109.45, (-10.4 - lat) * 110.61];
  const step = 0.4, radius = 72, size = 1 + 2 * radius / step;
  const coast = new Float32Array(size * size);
  const surface = new Float32Array(size * size);
  const index = (x,z) => Math.round((x+radius)/step) + size * Math.round((z+radius)/step);
  const coord = i => i*step-radius;

  // Rasterise the actual shorelines including the two inland lakes.
  for (const layer of [atlas.land, atlas.lakes]) {
    for (const f of layer.features) {
      solmaraRaster({size,coord,step,project},f.geometry,k=>{coast[k]=layer===atlas.land?1:0;});
    }
  }

  // Narrow headlands can disappear at 400 m resolution. Preserve the triangle
  // under each named place without moving the place or editing the shoreline.
  const places=(gazetteer || atlas.settlements).features.map(f=>project(f.geometry.coordinates));
  const metres=new Float64Array(surface.length);
  for (const [x,z] of places) {
    const i=(x+radius)/step, j=(z+radius)/step;
    const a=Math.floor(i), b=Math.floor(j), k=a+size*b;
    coast[k+1]=coast[k+size]=1;
    coast[i-a+j-b<=1?k:k+size+1]=1;
  }
  // Signed approximate distance from the coast for beaches and shallows.
  for (let k=0; k<coast.length; k++) coast[k] = coast[k] ? 100 : -100;
  for (const dir of [1,-1]) {
    for (let i=0; i<coast.length; i++) {
      const k = dir === 1 ? i : coast.length-1-i;
      const sign = Math.sign(coast[k]);
      for (const offset of [1,size,size+1,size-1]) {
        const other = coast[k-dir*offset];
        if (other === undefined) continue;
        const distance = sign * other < 0 ? step/2 : Math.abs(other)+step*(offset===1||offset===size ? 1 : Math.SQRT2);
        if (distance < Math.abs(coast[k])) coast[k] = sign*distance;
      }
    }
  }
  // Weighted local interpolation of modelled elevation cells, exaggerated
  // vertically for the miniature. This is display geometry only.
  const bins = new Map();
  const bucket = (x,z) => Math.floor(x/5)+100*Math.floor(z/5);
  for (const [lon,lat,m] of samples) {
    const [x,z]=project([lon,lat]), key=bucket(x,z);
    if (!bins.has(key)) bins.set(key,[]);
    bins.get(key).push([x,z,m]);
  }
  for (let k=0; k<surface.length; k++) {
    if (coast[k]<0) { surface[k]=-0.24; continue; }
    const x=coord(k%size), z=coord(Math.floor(k/size)), key=bucket(x,z);
    let sum=0, weights=0;
    for (const delta of [-101,-100,-99,-1,0,1,99,100,101]) {
      for (const [a,b,h] of bins.get(key+delta) || []) {
        const d2=(x-a)**2+(z-b)**2;
        if (d2>25) continue;
        const w=((1-d2/25)/(0.8+d2))**2;
        sum+=w*h;
        weights+=w;
      }
    }
    const input = weights ? sum/weights : 0;
    metres[k]=input;
    const relief = input * 0.0038 * Math.min(1,coast[k]/2);
    surface[k] = 0.18 + Math.min(0.17,coast[k]*0.26) + relief;
  }

  function interpolate(field,x,z) {
    if (Math.max(Math.abs(x),Math.abs(z)) >= radius) return 0;
    const i=(x+radius)/step, j=(z+radius)/step;
    const a=Math.floor(i), b=Math.floor(j), k=a+size*b;
    const u=i-a, v=j-b;
    // Use the same triangle diagonal as the rendered terrain.
    return Math.max(0, u+v<=1
      ? field[k]*(1-u-v)+field[k+1]*u+field[k+size]*v
      : field[k+size+1]*(u+v-1)+field[k+1]*(1-v)+field[k+size]*(1-u));
  }
  const elevation=(x,z)=>interpolate(metres,x,z);
  const height=(x,z)=>interpolate(surface,x,z);
  const land = (x,z) => Math.max(Math.abs(x),Math.abs(z))<radius && coast[index(x,z)]>0;
  const grid={project, height, land, surface, coast, step, size, coord, metres, index, elevation, places};
  if (reliefModel) {
    reliefModel(grid,samples);
    // The published lines are the result of drainage conditioning. Only
    // use the historic inputs to reproduce that conditioning on reload.
    if (globalThis.solmaraWater) grid.water=solmaraWater(grid,{...atlas,...atlas.derivation});
    for (let k=0;k<surface.length;k++) {
      if (coast[k]>0) surface[k]=.22+.0038*metres[k];
      else if (grid.water?.lakeLevels[k]) surface[k]=.22+.0038*metres[k];
    }
    return grid;
  }
  // Give mountain villages a small bench on the model instead of scattering
  // the houses down a steep hillside. Leave the low plains and ports untouched.
  for (const [x,z] of places) {
    const y=height(x,z);
    if (y<1.6) continue;
    const center=index(x,z);
    for (let a=-3;a<=3;a++) for (let b=-3;b<=3;b++) {
      const k=center+a+b*size;
      const t=Math.max(0,1-(a*a+b*b)/11);
      if (coast[k]>0) surface[k]+=(y-surface[k])*t;
    }
  }
  return grid;
};
