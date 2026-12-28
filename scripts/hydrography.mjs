// Stable on the proposal grid. Reordering the rendered reaches or changing a
// bend within a cell does not change the keys used by crossing records.
export function reachId(grid,line) {
  return `WR-${grid.index(...line[0])}-${grid.index(...line.at(-1))}`;
}

export function hydrography(data,grid) {
  const {size,coord,index,water,metres}=grid;
  if (!water) throw new Error("Hydrography requires the proposed drainage grid");
  const {rivers,seasonal,downstream,area}=water;
  const xy=k=>[coord(k%size),coord(Math.floor(k/size))];
  const geographic=([x,z])=>[79.6+x/109.45,-10.4-z/110.61];
  const nodeId=k=>"WN-"+k;
  const lakeId=l=>"LK-"+l.name.replace(/^Lake /,"").toUpperCase();
  const feature=(type,coordinates,properties)=>({type:"Feature",geometry:{type,coordinates},properties});

  // The receiving sea cell, rather than a surveyed shoreline intersection,
  // identifies each mouth. Two branches can share a mouth at grid resolution.
  function basin(k) {
    const path=new Set();
    while (downstream[k]!==-1) {
      if (path.has(k)) throw new Error("Drainage cycle at cell "+k);
      path.add(k);
      k=downstream[k];
    }
    return "BAS-"+k;
  }

  const nodeCells=new Set(), riverEnds=new Set();
  for (const line of rivers) {
    const end=index(...line.at(-1));
    riverEnds.add(end);
    nodeCells.add(index(...line[0]));
    nodeCells.add(end);
  }

  // Inside each lake use the same flat-cell receiver tree as the area model.
  // Stop joining paths where an earlier inflow already supplies the shared
  // downstream link, and make that junction an explicit node.
  const lakeAt=new Map(), links=new Set();
  for (const lake of water.lakes) {
    for (const k of lake.cells) lakeAt.set(k,lake);
    for (const inlet of lake.cells) {
      if (!riverEnds.has(inlet)) continue;
      let k=inlet;
      while (k!==lake.outlet && !links.has(k)) {
        links.add(k);
        k=downstream[k];
        if (lakeAt.get(k)!==lake) throw new Error("Disconnected outlet for "+lake.name);
      }
      nodeCells.add(k);
    }
  }

  const water_nodes=[...nodeCells].sort((a,b)=>a-b).map(k=>{
    const lake=lakeAt.get(k);
    let kind=riverEnds.has(k) ? "confluence" : "headwater";
    if (lake) kind=k===lake.outlet ? "lake_outlet" : riverEnds.has(k) ? "lake_inlet" : "lake_join";
    if (downstream[k]===-1) kind="mouth";
    return feature("Point",geographic(xy(k)),{
      node_id:nodeId(k),kind,basin_id:basin(k),lake_id:lake ? lakeId(lake) : null,
      cell:k,elevation_m:metres[k],area_km2:area[k],
    });
  });
  const reach=(line,kind,season)=>{
    const a=index(...line[0]),b=index(...line.at(-1));
    const lake=lakeAt.get(a) || lakeAt.get(b);
    let length=0;
    for (let i=1;i<line.length;i++) {
      const [x,z]=line[i-1],[u,v]=line[i];
      length+=Math.hypot(u-x,v-z);
    }
    return feature("LineString",line.map(geographic),{
      reach_id:reachId(grid,line),from_id:nodeId(a),to_id:nodeId(b),
      basin_id:basin(b),lake_id:lake ? lakeId(lake) : null,kind,season,
      from_m:metres[a],to_m:metres[b],drop_m:metres[a]-metres[b],length_km:length,
      // Exclude the area contributed by other branches at the receiving node.
      area_km2:area[index(...line.at(-2))],
    });
  };
  const water_reaches=rivers.map((line,i)=>
    reach(line,"river",seasonal[i] ? "intermittent" : "perennial"));
  for (const k of links) {
    if (!nodeCells.has(k)) continue;
    const line=[xy(k)];
    let q=k;
    do {
      q=downstream[q];
      line.push(xy(q));
    } while (!nodeCells.has(q));
    water_reaches.push(reach(line,"lake_link","perennial"));
  }
  water_reaches.sort((a,b)=>a.properties.reach_id.localeCompare(b.properties.reach_id));

  // Polygon geometry remains the authored WGS84 Atlas source. Only surface
  // level and the connection to the proposed river graph are inferred.
  const lakes=water.lakes.map(l=>{
    const source=data.atlas.lakes.features.find(f=>f.properties.name===l.name);
    return feature("Polygon",structuredClone(source.geometry.coordinates),{
      lake_id:lakeId(l),name:l.name,basin_id:basin(l.outlet),
      level_m:l.level,outlet_id:nodeId(l.outlet),
    });
  });
  return {water_nodes,water_reaches,lakes};
}
