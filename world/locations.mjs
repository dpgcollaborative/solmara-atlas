// The portal into an engine-neutral tile is the entrance, even if the
// building's centre belongs to a different tile across the crop boundary.
export function locations(plan,trunks,cuts){
  const tileByStructure=new Map();
  for(const tile of plan.tiles)for(const {structureId} of tile.buildings){
    if(tileByStructure.has(structureId))throw Error("Duplicate tile owner for "+structureId);
    tileByStructure.set(structureId,tile.id);
  }
  const doors=Object.fromEntries(plan.doors.map(d=>{
    const {doorId,title,siteId,entrance,address,addressId}=d;
    const {structureId}=d.building;
    const tile=tileByStructure.get(structureId),approach=cuts.get(doorId);
    if(!tile)throw Error("Missing tile for "+structureId);
    if(!approach)throw Error("Missing approach check for "+doorId);
    return [doorId,{title,address,addressId,siteId,entrance,structureId,tile,approach}];
  }));
  const r=plan.data.region;
  return {schema:1,version:plan.data.version,units:"m",axis:"X east, Z south",origin:plan.data.center,
    manifest:r?.manifest_sha256,district:r?.district_sha256,doors,
    illustrativeTrees:trunks.map(({x,z,radius})=>[x,z,radius])};
}
