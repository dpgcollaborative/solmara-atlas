// Cache street detail by distance to the tile edge. Level zero is the
// permanent skyline, one adds facades, two adds joinery. Old requests are
// discarded at every frame so a map jump cannot starve the new location.
globalThis.worldStream=function(tiles,change){
  const blocks=tiles.map(tile=>({tile,level:0,distance:Infinity}));
  const status={resident:0,pending:0,loaded:0,evicted:0};
  function set(block,level){
    change(block.tile,level);
    if(!level){status.resident--;status.evicted++}
    else if(!block.level){status.resident++;status.loaded++}
    block.level=level;
  }
  return (x,z,height)=>{
    const queue=[];
    for(const block of blocks){
      const {tile,level}=block;
      const dx=Math.max(0,Math.abs(x-tile.x)-tile.size/2);
      const dz=Math.max(0,Math.abs(z-tile.z)-tile.size/2);
      const d=Math.sqrt(dx*dx+dz*dz+height*height);
      const want=d<(level===2?89:73)?2:d<(level?365:310)?1:0;
      if(want===level)continue;
      if(want<level)set(block,want);
      else{
        block.distance=d;
        block.want=want;
        queue.push(block);
      }
    }
    queue.sort((a,b)=>a.distance-b.distance);
    let used=0;
    for(const block of queue){
      set(block,block.want);
      if(++used===3||block.want===2)break;
    }
    status.pending=queue.length-used;
    return status;
  };
};

// Keep the original, continuous triangles across the banks, roads and walks.
// Each draw shares the vertex buffers but has its own visibility bounds. This
// runs after the planting pass has sampled the continuous valley mesh.
globalThis.worldSurfaceBatches=function(T,group){
  const surfaces=new Set(["Marindi valley","Marindi River","Lanes","Footpaths","Paving","Kerbs","Gravel shoulders"]);
  const point=new T.Vector3();
  for(const mesh of group.children.slice()){
    if(!surfaces.has(mesh.name)||!mesh.geometry.index)continue;
    const source=mesh.geometry,indices=source.index.array,position=source.attributes.position;
    const size=mesh.name==="Marindi valley"?320:640;
    const cells=new Map();
    for(let i=0;i<indices.length;i+=3){
      const a=indices[i],b=indices[i+1],c=indices[i+2];
      const key=Math.floor(position.getX(a)/size)*100+Math.floor(position.getZ(a)/size);
      if(!cells.has(key))cells.set(key,{indices:[],box:new T.Box3()});
      const cell=cells.get(key);
      cell.indices.push(a,b,c);
      for(let j=i;j<i+3;j++)cell.box.expandByPoint(point.fromBufferAttribute(position,indices[j]));
    }
    if(cells.size<2)continue;
    for(const [key,cell] of cells){
      const g=new T.BufferGeometry();
      for(const [name,attribute] of Object.entries(source.attributes))g.setAttribute(name,attribute);
      g.setIndex(cell.indices);
      g.boundingBox=cell.box;
      g.boundingSphere=cell.box.getBoundingSphere(new T.Sphere());
      const part=new T.Mesh(g,mesh.material);
      part.name=mesh.name+" "+key;
      part.receiveShadow=mesh.receiveShadow;
      part.castShadow=mesh.castShadow;
      group.add(part);
    }
    mesh.removeFromParent();
    source.dispose();
  }
};
