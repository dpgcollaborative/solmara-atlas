// Build without Three.js so analysis, exports and the viewer see identical data.
globalThis.solmaraModel=function(data,samples,proposed) {
  const {gazetteer}=data;
  const atlas={...data.atlas,...data.atlas.derivation};
  const context={...data.context,...data.comparison?.context};
  const grid=solmaraLand(atlas,samples,gazetteer,proposed?volcanicRelief:undefined);
  const access=proposed?solmaraAccess(grid,atlas,grid.water):undefined;
  const radio=solmaraSignal(grid,context,access?.roads);
  const coverage=proposed?radio.proposed:radio.authored;
  const towers=proposed?radio.towers:[];
  const {size,step,coast,metres}=grid;
  // Rasterise the regional farm blocks. Keep exposed slopes, channels and
  // open water clear even where a coarse boundary straddles the shore.
  const fields=new Uint8Array(coast.length);
  for(const [f,feature] of atlas.farmland.features.entries()) {
    solmaraRaster(grid,feature.geometry,k=>{
      const grade=Math.hypot(metres[k+1]-metres[k-1],metres[k+size]-metres[k-size])/(2000*step);
      if(coast[k]>0 && metres[k]<300 && grade<.12 && !grid.water?.channel[k])
        fields[k]=1+f%5;
    });
  }
  return {...grid,access,coverage,towers,fields,classes:radio.classes,proposed};
};
