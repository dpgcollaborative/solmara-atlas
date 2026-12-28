// The straight workshop modules sit on level ground. Project their finishes
// onto the existing graded strips once, keeping the original mitres, dropped
// kerbs and crossing gaps. No second layer of geometry or paint.
globalThis.worldRoadDetail=function({T,kit,surface,models}){
  const stats={slabs:0,kerbs:0};
  const source=id=>models?.[id]?.variants?.[0]?.street?.parts;
  const bay=source("land-footway"),cast=source("land-kerb");
  if(!bay || !cast)return {stats};
  const strips=name=>surface.group.children.filter(m=>m.name===name || m.name.startsWith(name+" "));
  const paving=strips("Paving"),edges=strips("Kerbs");
  if(!paving.length || !edges.length)return {stats};
  const top=paving[0].geometry.attributes.uv,side=edges[0].geometry.attributes.uv;
  if(top.count%4 || side.count!==top.count*2)throw Error("Review the paving and kerb strip layout");

  // A 3.60 m repeat at 240 samples per metre. Keep the 180 mm nosing and
  // crop the 3 m walk to its street-side courses, including the dark inlay.
  const height=864,random=kit.random(3126),{min,max,ceil,floor}=Math;
  function sheet(width){
    const rgba=new Uint8ClampedArray(width*height*4);
    const depth=new Float32Array(width*height).fill(-Infinity);
    function project(parts,from,to,front=false){
      const p=new T.Vector3(),c=new T.Color();
      for(const {geometry,matrix} of parts){
        const {position,color}=geometry.attributes,index=geometry.index;
        const vertices=Array.from({length:position.count},(_,i)=>{
          p.fromBufferAttribute(position,i).applyMatrix4(matrix);
          c.fromBufferAttribute(color,i).convertLinearToSRGB();
          const u=front?1-p.y/.18:parts===bay?(1.5-p.z)/1.62:(.09-p.z)/.18;
          return {x:from+u*(to-from),y:(p.x+1.8)*240,z:front?p.z:p.y,r:c.r,g:c.g,b:c.b};
        });
        // Orthographic colour and depth at each covered texel. Closest
        // faces win over the underside, sand bed and closed end caps.
        const at=i=>vertices[index?index.getX(i):i];
        for(let i=0;i<(index||position).count;i+=3){
          const a=at(i),b=at(i+1),d=at(i+2);
          const ux=b.x-a.x,uy=b.y-a.y,vx=d.x-a.x,vy=d.y-a.y;
          const area=ux*vy-vx*uy;
          if(!area)continue;
          const left=max(from,floor(min(a.x,b.x,d.x))),right=min(to,ceil(max(a.x,b.x,d.x)));
          const start=max(0,floor(min(a.y,b.y,d.y))),end=min(height,ceil(max(a.y,b.y,d.y)));
          for(let y=start;y<end;y++)for(let x=left;x<right;x++){
            const px=x+.5-a.x,py=y+.5-a.y;
            const v=(px*vy-py*vx)/area,w=(py*ux-px*uy)/area,u=1-v-w;
            if(min(u,v,w)<-1e-6)continue;
            const k=y*width+x,z=u*a.z+v*b.z+w*d.z;
            if(z<depth[k])continue;
            depth[k]=z;
            const grain=24*(random()+random()-1);
            rgba[k*4]=255*(u*a.r+v*b.r+w*d.r)+grain;
            rgba[k*4+1]=255*(u*a.g+v*b.g+w*d.g)+grain;
            rgba[k*4+2]=255*(u*a.b+v*b.b+w*d.b)+grain;
            rgba[k*4+3]=255;
          }
        }
      }
    }
    function finish(meshes){
      const map=new T.DataTexture(new Uint8Array(rgba.buffer),width,height);
      map.colorSpace=T.SRGBColorSpace;
      map.wrapT=T.RepeatWrapping;
      map.repeat.y=1.62/3.6;
      map.generateMipmaps=true;
      map.magFilter=T.LinearFilter;
      map.minFilter=T.LinearMipmapLinearFilter;
      map.anisotropy=4;
      map.needsUpdate=true;
      const material=meshes[0].material.clone();
      material.color.setHex(0xffffff);
      material.map=material.bumpMap=map;
      for(const m of meshes)m.material=material;
    }
    return {project,finish};
  }
  const deck=sheet(408),wall=sheet(64);
  deck.project(cast,0,44);
  deck.project(bay,44,408);
  wall.project(cast,0,64,true);
  deck.finish(paving);wall.finish(edges);

  // The regional renderer shares one vertex buffer across the spatial
  // batches. Match both faces to the top edge's phase and winding.
  const uv=side.clone();
  for(let i=0;i<top.count;i+=4)for(let j=0;j<4;j++){
    const v=top.getY(i+j);
    uv.setXY(i*2+j,1-j%2,v);
    uv.setXY(i*2+j+4,j%2,v);
  }
  for(const m of edges)m.geometry.setAttribute("uv",uv);
  stats.slabs=top.count/4;
  stats.kerbs=side.count/4;
  return {stats};
};
