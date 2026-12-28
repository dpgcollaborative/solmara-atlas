// Static scene instances are separate from the Atlas objects that own roads,
// walls and access. Keep the GLB's materials and all artist-authored pivots.
globalThis.worldScenery=function(T,scene,entries){
  const models={},grids=new Map(),layers=[],group=new T.Group();
  const stats={placements:0,counts:{},draws:0,visible:0,triangles:0,levels:{street:0,district:0,aerial:0}};
  const time={value:0},gust={value:1};
  const {min,max,ceil,floor}=Math;
  const frustum=new T.Frustum(),vp=new T.Matrix4(),sphere=new T.Sphere();
  const transform=new T.Matrix4(),composed=new T.Matrix4(),color=new T.Color();
  group.name="Street details";
  for(const {id,variant,lod,scene:root} of entries){
    const model=models[id]??={variants:[]};
    const asset=model.variants[variant]??={triangles:{}};
    const bucket=asset[lod]={parts:[],visible:[],lod,triangles:0,id,variant};
    root.updateMatrixWorld(true);
    root.traverseVisible(o=>{
      if(!o.isMesh)return;
      if(o.isSkinnedMesh||o.morphTargetInfluences||o.isInstancedMesh||Array.isArray(o.material))
        throw Error('Expected static scenery for '+id);
      bucket.triangles+=(o.geometry.index?.count||o.geometry.attributes.position.count)/3;
      bucket.parts.push({geometry:o.geometry,material:o.material,matrix:o.matrixWorld.clone()});
    });
    if(!bucket.parts.length)throw Error('Empty scenery mesh for '+id);
    asset.triangles[lod]=bucket.triangles;
    layers.push(bucket);
    if(lod==="street"){
      const box=new T.Box3().setFromObject(root,true);
      asset.min=box.min.toArray();asset.max=box.max.toArray();
      asset.center=box.getCenter(new T.Vector3());
      asset.radius=box.getSize(new T.Vector3()).length()/2;
      if(variant===0||!model.min)Object.assign(model,{min:asset.min,max:asset.max});
    }
  }
  for(const [id,m] of Object.entries(models))for(const a of m.variants){
    if(a&&(!a.street||!a.district||!a.aerial))throw Error("Missing levels for "+id);
  }
  scene.add(group);

  function place(id,x,y,z,yaw,sx=1,sy=1,sz=1,options={}){
    const {variant=0,near=35,far=140,aerial=min(90,far),tint=0xffffff,sway=0,castShadow=true}=options;
    const asset=models[id]?.variants[variant];
    if(!asset)throw Error('Missing variant '+id+"/"+variant);
    if(![x,y,z,yaw,sx,sy,sz,near,far,aerial,sway].every(Number.isFinite)||min(sx,sy,sz)<=0)
      throw Error('Invalid scenery transform for '+id);
    const k=ceil(far/64),grid=grids.get(k)??new Map();
    grids.set(k,grid);
    const cell=floor(x/64)*10000+floor(z/64);
    if(!grid.has(cell))grid.set(cell,[]);
    const cos=Math.cos(yaw),sin=Math.sin(yaw);
    const c=asset.center;
    grid.get(cell).push({x,y,z,sx,sy,sz,cos,sin,asset,
      cx:x+c.x*sx*cos+c.z*sz*sin,cy:y+c.y*sy,cz:z+c.z*sz*cos-c.x*sx*sin,
      radius:(asset.radius+sway)*max(sx,sy,sz),near:near*near,far:far*far,aerial:aerial*aerial,tint});
    for(const level of [asset.street,asset.district,asset.aerial]){
      level.sway=sway;
      level.top=asset.max[1];
      level.shadows=castShadow;
    }
    stats.counts[id]=(stats.counts[id]||0)+1;
    stats.placements++;
  }

  // A low-frequency gust travels across the street. Root vertices stay fixed.
  function movingMaterial(material,layer){
    if(!layer.sway)return material;
    const m=material.clone();
    m.onBeforeCompile=shader=>{
      Object.assign(shader.uniforms,{mTime:time,mGust:gust,mTop:{value:max(.12,layer.top)},mSway:{value:layer.sway}});
      shader.vertexShader="uniform float mTime,mGust,mTop,mSway;\n"+shader.vertexShader.replace(
        "#include <begin_vertex>",`
        #include <begin_vertex>
        vec2 grove=instanceMatrix[3].xz;
        float phase=dot(grove,vec2(.109,.21));
        float flutter=sin(mTime*2.7+.23*position.y+phase*2.8);
        float wind=.69*sin(phase+mTime*1.57)+.26*flutter;
        float tip=smoothstep(.04,1.,position.y/mTop);
        transformed.xz+=vec2(wind,.23*flutter)*tip*mGust*mSway;`);
    };
    m.customProgramCacheKey=()=>"valley-wind";
    return m;
  }
  function draw(layer){
    const n=layer.visible.length;
    if(!n){
      for(const part of layer.parts)if(part.mesh)part.mesh.visible=false;
      return;
    }
    stats.levels[layer.lod]+=n;
    stats.visible+=n;
    stats.triangles+=n*layer.triangles;
    stats.draws+=layer.parts.length;
    for(const part of layer.parts){
      if(!part.mesh||part.mesh.instanceMatrix.count<n){
        if(part.mesh){group.remove(part.mesh);part.mesh.dispose()}
        const size=max(8,2**ceil(Math.log2(n)));
        part.finish??=movingMaterial(part.material,layer);
        const mesh=part.mesh=new T.InstancedMesh(part.geometry,part.finish,size);
        mesh.name=layer.id+"/"+layer.variant+"/"+layer.lod;
        mesh.instanceMatrix.setUsage(T.DynamicDrawUsage);
        mesh.frustumCulled=false;
        mesh.receiveShadow=true;
        mesh.castShadow=layer.shadows&&layer.lod!=="aerial"&&!part.material.transparent;
        group.add(mesh);
      }
      const mesh=part.mesh;
      mesh.count=n;mesh.visible=true;
      for(let j=0;j<n;j++){
        const a=layer.visible[j];
        transform.set(a.sx*a.cos,0,a.sz*a.sin,a.x,0,a.sy,0,a.y,-a.sx*a.sin,0,a.sz*a.cos,a.z,0,0,0,1);
        mesh.setMatrixAt(j,composed.multiplyMatrices(transform,part.matrix));
        mesh.setColorAt(j,color.setHex(a.tint));
      }
      mesh.instanceMatrix.needsUpdate=mesh.instanceColor.needsUpdate=true;
    }
  }
  function update(p,t,camera,wet=false,still=false){
    time.value=t;gust.value=still?0:wet?1.55:1;
    if(camera){
      camera.updateMatrixWorld();
      frustum.setFromProjectionMatrix(vp.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse));
    }
    for(const l of layers)l.visible.length=0;
    stats.visible=stats.draws=stats.triangles=0;
    stats.levels.street=stats.levels.district=stats.levels.aerial=0;
    const i=floor(p.x/64),j=floor(p.z/64),height=p.height**2;
    for(const [k,grid] of grids){
      if(p.height>=k*64)continue;
      for(let x=i-k;x<=i+k;x++)for(let z=j-k;z<=j+k;z++){
        const items=grid.get(x*10000+z);
        if(!items)continue;
        for(const a of items){
          const d=(p.x-a.x)**2+(p.z-a.z)**2+height;
          if(d>=a.far)continue;
          if(camera){
            sphere.center.set(a.cx,a.cy,a.cz);
            // Keep just-offscreen occluders in the sun shadow pass.
            sphere.radius=a.radius+(d<2500?6:1);
            if(!frustum.intersectsSphere(sphere))continue;
          }
          const level=d<a.near?a.asset.street:d<a.aerial?a.asset.district:a.asset.aerial;
          level.visible.push(a);
        }
      }
    }
    for(const layer of layers)draw(layer);
  }
  return {place,models,update,stats};
};
