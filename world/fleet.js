// Optional metre-scale vehicle skins, +Y up, +Z forward. Keep route ownership,
// visibility, road contact and shadows on the original scene objects.
globalThis.worldFleet=function(T,car,life,models={},corridor){
  const actors=[];
  function mount(host,source){
    const model=source===models.pickup||source===models.lorry?models.cloneRig(source):source.clone();
    const shadow=host.children.find(o=>o.isMesh&&!o.material.transparent)?.castShadow;
    const fallback=new T.Group();
    fallback.visible=false;
    // The existing controller still animates its lights. Hide their parent
    // instead of fighting the controller for visibility each frame.
    for(const child of [...host.children]){
      if(!child.material?.transparent)fallback.add(child);
    }
    model.traverse(o=>{
      if(!o.isMesh)return;
      o.castShadow=!!shadow&&!o.material.transparent;
      o.receiveShadow=!o.material.transparent;
    });
    host.add(fallback,model);
    return model;
  }

  // Some cars have a single indexed body with vertex-coloured lenses. Reuse
  // those triangles as light covers, leaving the shared paint data untouched.
  function lamps(model){
    const lights=[];
    model.traverse(o=>{
      if(!o.isMesh)return;
      const {attributes:{position,color},index}=o.geometry;
      if(!color||!index)return;
      const box=new T.Box3().setFromBufferAttribute(position);
      if(box.min.z>=0 || box.max.z<=0 || box.min.y<-.01)return;
      const size=box.getSize(new T.Vector3());
      function lens(i){
        const x=Math.abs(position.getX(i)),y=position.getY(i),z=position.getZ(i);
        if(z>box.min.z+.12*size.z || x<.22*size.x || y<.3*size.y || y>.72*size.y)return;
        const r=color.getX(i),g=color.getY(i),b=color.getZ(i);
        if(r>.09 && r>4*Math.max(g,b))return "braking";
        if(r>.65 && g>.55 && b>.4)return "reverse";
      }
      const faces={braking:[],reverse:[]};
      for(let i=0;i<index.count;i+=3){
        const a=index.getX(i),b=index.getX(i+1),c=index.getX(i+2),kind=lens(a);
        if(kind && kind===lens(b) && kind===lens(c))faces[kind].push(a,b,c);
      }
      if(!faces.braking.length)return;
      for(const [kind,indices] of Object.entries(faces)){
        if(!indices.length)continue;
        const geometry=new T.BufferGeometry();
        geometry.setAttribute("position",position);
        geometry.setIndex(indices);
        const material=new T.MeshBasicMaterial({color:kind==="reverse"?0xffffff:0xff2010,
          polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1,toneMapped:false});
        const light=new T.Mesh(geometry,material);
        light.name=kind==="reverse"?"Reverse lenses":"Brake lenses";
        light.visible=false;
        lights.push({o,kind,light});
      }
    });
    for(const {o,light} of lights)o.add(light);
    return lights;
  }

  // A district model may batch all tyres into one mesh. Partition the
  // index only when each triangle belongs to a single wheel.
  function splitGear(gear){
    if(!gear?.isMesh || !gear.geometry.index)return;
    const {index,attributes}=gear.geometry,pos=attributes.position;
    const name=i=>(pos.getZ(i)>0?"front":"rear")+(pos.getX(i)>0?"Left":"Right");
    const groups=new Map();
    for(let i=0;i<index.count;i+=3){
      const a=index.getX(i),b=index.getX(i+1),c=index.getX(i+2),key=name(a);
      if(name(b)!==key || name(c)!==key)return;
      if(!groups.has(key))groups.set(key,[]);
      groups.get(key).push(a,b,c);
    }
    if(groups.size!==4)return;
    const point=new T.Vector3();
    for(const [key,indices] of groups){
      const wheel=new T.Group(),box=new T.Box3(),geometry=new T.BufferGeometry();
      for(const i of indices)box.expandByPoint(point.fromBufferAttribute(pos,i));
      box.getCenter(wheel.position);
      wheel.name=key;
      for(const [name,value] of Object.entries(attributes))geometry.setAttribute(name,value);
      geometry.setIndex(indices);
      const mesh=new T.Mesh(geometry,gear.material);
      mesh.position.copy(wheel.position).negate();
      mesh.receiveShadow=true;
      wheel.add(mesh);
      gear.parent.add(wheel);
    }
    gear.visible=false;
  }

  // Preserve mirrored rest orientations. Roll around the car's X axis
  // before steering around its upright Y axis.
  const rotation=new T.Euler(0,0,0,"YXZ"),q=new T.Quaternion(),m=new T.Matrix4();
  function wheels(model){
    splitGear(model.getObjectByName("runningGear"));
    const hubs=[];
    for(const name of ["frontLeft","frontRight","rearLeft","rearRight"]){
      const hub=model.getObjectByName(name);
      if(hub?.position.y>0)hubs.push({hub,rest:hub.quaternion.clone(),front:name.startsWith("front")});
    }
    // Lorry front wheels are children of steering bones. Their own
    // origin is zero so measure tyre radius at the parent in that case.
    for(const name of ["FrontPlus","FrontMinus","RearPlus","RearMinus"]){
      const hub=model.getObjectByName(name);
      if(!hub?.isBone)continue;
      const radius=hub.position.y||hub.parent.position.y;
      if(radius>0)hubs.push({hub,radius,rest:hub.quaternion.clone()});
    }
    const instances=model.getObjectByName("Wheels");
    if(instances?.isInstancedMesh)for(let i=0;i<instances.count;i++){
      const hub=new T.Object3D();
      instances.getMatrixAt(i,m);
      m.decompose(hub.position,hub.quaternion,hub.scale);
      if(hub.position.y>0)hubs.push({hub,rest:hub.quaternion.clone(),front:hub.position.z>0,i});
    }
    return (distance,steer)=>{
      for(const {hub,rest,front,i,radius} of hubs){
        rotation.set(distance/(radius??hub.position.y),front?-steer:0,0,"YXZ");
        hub.quaternion.copy(q.setFromEuler(rotation)).multiply(rest);
        if(i!==undefined){
          hub.updateMatrix();
          instances.setMatrixAt(i,hub.matrix);
        }
      }
      if(instances?.isInstancedMesh)instances.instanceMatrix.needsUpdate=true;
    };
  }
  function fit(host,source,player=false){
    if(!source)return;
    const model=mount(host,source);
    const lights=player?lamps(model):[];
    const spin=wheels(model);
    const last=new T.Vector3();
    let rolling=0,previous;
    actors.push((p,t)=>{
      if(!host.visible || (player && p.mode!=="drive")){previous=undefined;return}
      const drive=player&&p.driving;
      for(const {light,kind} of lights)light.visible=!!drive?.[kind];
      if(drive){
        // Manual roll is measured in radians on the default tyre.
        rolling=drive.roll*.345;
      }else if(previous!==undefined && t!==previous){
        const distance=host.position.distanceTo(last);
        if(distance<8)rolling+=Math.sign(t-previous)*distance;
      }
      spin(rolling,drive?.wheel||0);
      previous=t;
      last.copy(host.position);
    });
    return model;
  }
  fit(car,models?.driver,true);
  let index=0;
  const delivery=host=>fit(host,index++%2?models.lorry:models.pickup);
  for(const host of life.group.getObjectByName("Road traffic")?.children||[]){
    if(host.name==="car")fit(host,models?.compact);
    if(host.name==="bus")fit(host,models?.bus);
    if(host.name==="van")delivery(host);
  }
  if(models?.pickup&&models?.lorry)corridor?.installFreight?.(delivery);
  return (p,t)=>{for(const update of actors)update(p,t)};
};
