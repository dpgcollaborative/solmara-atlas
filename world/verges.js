// Illustrative street furniture. Keep the route graph and the obstacle list
// independent so the host can register these posts alongside its other props.
globalThis.worldVerges=function(T,kit,plan,surface,nav,lighting){
  const {data}=plan,{sin,cos,hypot,abs,min,max}=Math;
  const ground=lighting?.ground??surface.ground,reach=lighting?.reach??2.14;
  const group=new T.Group(),posts=[],spans=[],obstacles=[];
  const stats={poles:0,signs:0,spans:0,draws:0,triangles:0};
  const roads=nav.roads.filter(r=>r.name && r.width>=4 && (r.kind==="street"||r.kind==="alignment"));
  const region=data.region,half=region?.half??500;
  // Index the same roofs and tree roots that were used by the scene. The
  // overhead corridor needs more clearance than a person walking beneath it.
  const cells=new Map(),footings=new Map();
  function key(x,z){return Math.floor(x/20)*10000+Math.floor(z/20);}
  function block(l,t,r,b,hit,index=cells){
    for(let i=l;i<=r+20;i+=20)for(let j=t;j<=b+20;j+=20){
      const k=key(i,j);
      if(!index.has(k))index.set(k,[]);
      index.get(k).push(hit);
    }
  }
  for(const {ring,siteId} of data.buildings){
    const xs=ring.map(p=>p[0]),zs=ring.map(p=>p[1]),l=min(...xs)-1.4,r=max(...xs)+1.4;
    const t=min(...zs)-1.4,b=max(...zs)+1.4;
    block(l,t,r,b,(x,z)=>l<x&&x<r&&t<z&&z<b);
    if(region && siteId==="HF-002"){
      block(503,-852,563,-821,(x,z)=>x>503 && x<563 && z> -852 && z< -821);
    }
  }
  for(const p of [...nav.obstacles,...plan.mounts]){
    const radius=p.radius?max(4.1,p.radius*9.5):3.1;
    block(p.x-radius,p.z-radius,p.x+radius,p.z+radius,(x,z)=>(x-p.x)**2+(z-p.z)**2<radius**2);
  }
  // Only pole bases must avoid path crossings. Index individual segments
  // instead of scanning the entire register for every candidate post.
  function reserve([x,z],[a,b],pad,name,kerb){
    const dx=a-x,dz=b-z,d=dx*dx+dz*dz||1;
    block(min(x,a)-pad,min(z,b)-pad,max(x,a)+pad,max(z,b)+pad,(u,v,road)=>{
      const t=max(0,min(1,((u-x)*dx+(v-z)*dz)/d));
      const r=kerb && name===road.name?kerb:pad;
      return (u-x-dx*t)**2+(v-z-dz*t)**2<r*r;
    },footings);
  }
  for(const {name,width,path} of nav.roads){
    for(let i=1;i<path.points.length;i++)reserve(path.points[i-1],path.points[i],
      width/2+(width<4?.73:6),name,width>=4?width/2+2:0);
  }
  for(const {x,z,gate,path} of plan.doors){
    reserve([x,z],[x,z],3.2);
    if(gate)reserve(gate,gate,2.1);
    if(path)for(let i=1;i<path.length;i++)reserve(path[i-1],path[i],1.53);
  }
  function clear(x,z){
    if(abs(x)>half-4 || abs(z)>half-4 || (abs(x)<57 && z> -62 && z<84) || hypot(x+450,z+164)<124)return false;
    if(surface.sampleBank(x,z)<33 || surface.water(x,z))return false;
    return !cells.get(key(x,z))?.some(hit=>hit(x,z));
  }
  function allowed(x,z,road){
    if(!clear(x,z) || surface.onPath(x,z,.85))return false;
    return !footings.get(key(x,z))?.some(hit=>hit(x,z,road));
  }
  function link(a,b){
    const d=hypot(a.x-b.x,a.z-b.z);
    if(d>46 || a.side!==b.side)return;
    const sag=.38+.82*(d/46)**2;
    for(let i=0;i<d;i++){
      const u=i/d,x=a.x+(b.x-a.x)*u,z=a.z+(b.z-a.z)*u;
      if(!clear(x,z) || a.y+(b.y-a.y)*u+8.15-sag*4*u*(1-u)-surface.ground(x,z)<6.55)return;
    }
    spans.push({a,b,d,sag});
    a.live=b.live=true;
  }
  for(const road of roads){
    const {path,name,width}=road;
    if(path.length<22 || name==="Market Square")continue;
    const n=max(1,Math.round(path.length/31));
    let previous;
    const side=name.charCodeAt(0)%2===0?-1:1;
    for(let i=0;i<n;i++){
      const along=path.length*(i+.5)/n;
      // Try the same verge first. Shift along it to avoid a driveway before
      // changing sides, and never sling a line across the carriageway.
      let post;
      for(const s of [side,-side]){
        for(const offset of [0,-3,3,-6,6,-9,9]){
          const t=along+offset;
          if(t<9 || t>path.length-9)continue;
          const p=path.at(t),r=s*(width/2+2.32);
          const x=p.x+cos(p.yaw)*r,z=p.z+sin(p.yaw)*r;
          if(!allowed(x,z,road))continue;
          post={x,z,y:ground(x,z),yaw:(s>0?Math.PI:0)-p.yaw,side:s,name};
          break;
        }
        if(post)break;
      }
      if(!post)continue;
      if(previous)link(previous,post);
      if(!previous && name.length<=19 && !posts.some(p=>p.sign && hypot(p.x-post.x,p.z-post.z)<100)){
        post.sign=true;
      }
      posts.push(post);
      reserve([post.x,post.z],[post.x,post.z],18);
      obstacles.push({x:post.x,z:post.z,radius:.4});
      previous=post;
    }
  }
  const signed=posts.filter(p=>p.sign);
  Object.assign(stats,{poles:posts.length,spans:spans.length,signs:signed.length});
  const matrix=new T.Matrix4(),iron=0x46534e,metal=0x788079;
  // Local +X reaches back over the footway. Only paired posts get an upper
  // crossarm and ceramic insulators. Standalone lamps end at their bracket.
  function postGeometry(live,near){
    const g=new T.Group(),h=live?8.23:lighting?6.22:5.98;
    kit.cylinder(g,0x94846c,0,h*.5-.09,0,lighting?(live?.086:.108):.098,.175,h+.18,near?8:5);
    if(!near){
      if(!lighting){
        kit.beam(g,metal,[0,5.83,0],[1.97,6.53,0],.1);
        kit.box(g,iron,2.14,6.52,0,.86,.14,.35);
      }
      if(live)kit.box(g,iron,0,8.14,0,1.59,.13,.117);
      return kit.finish(g).children[0];
    }
    kit.cylinder(g,0x635e51,0,.26,0,.19,.23,.69,8);
    for(const [y,color] of [[.66,iron],[.83,0xebca6d],[.96,iron],[5.3,iron],[5.88,iron]]){
      if(lighting && y>5)continue;
      const r=y>5?.135:.179;
      kit.cylinder(g,color,0,y,0,r,r,y>5?.064:.126,7);
    }
    if(!lighting){
      kit.beam(g,metal,[0,5.83,0],[1.64,6.53,0],.082);
      kit.beam(g,iron,[0,5.32,0],[1.24,6.36,0],.052);
      kit.box(g,iron,1.81,6.53,0,.46,.085,.09);
      kit.sphere(g,iron,2.14,6.52,0,.455,.12,.199,7);
    }
    kit.box(g,metal,.17,1.73,0,.157,.407,.22);
    kit.box(g,0xddd8bc,.253,1.79,0,.016,.119,.149);
    for(let j=0;j<3;j++)kit.box(g,iron,.254,1.59+.035*j,0,.012,.017,.127);
    if(live){
      kit.box(g,iron,0,7.99,0,1.59,.096,.117);
      for(const s of [-1,1]){
        kit.beam(g,metal,[0,7.57,0],[s*.52,7.98,0],.047);
        kit.cylinder(g,0xddd8b9,s*.65,8.12,0,.051,.069,.22,6);
        kit.cylinder(g,0x8daba0,s*.65,8.16,0,.06,.092,.063,6);
      }
    }
    return kit.finish(g).children[0];
  }
  function add(name,mesh){
    mesh.name=name;group.add(mesh);
    return mesh;
  }
  function batch(name,geometry,material,list,shadow){
    if(!list.length)return;
    const mesh=new T.InstancedMesh(geometry,material,list.length);
    list.forEach((p,i)=>{
      matrix.makeRotationY(p.yaw).setPosition(p.x,p.y,p.z);
      mesh.setMatrixAt(i,matrix);
    });
    mesh.computeBoundingSphere();
    mesh.receiveShadow=mesh.castShadow=shadow;
    return add(name,mesh);
  }
  const poleBatches=[];
  for(const live of [true,false]){
    if(live && lighting?.wireEye)continue;
    const list=posts.filter(p=>!!p.live===live);
    if(!list.length)continue;
    const name=live?"Utility poles":"Street lamps";
    const fine=postGeometry(live,true),plain=postGeometry(live,false);
    const near=batch(name,fine.geometry,fine.material,list,true);
    const far=batch(name+" in the distance",plain.geometry,plain.material,list,false);
    poleBatches.push({list,near,far});
  }
  const lens=new T.MeshStandardMaterial({color:0xe9e3ce,emissive:0xffc476,emissiveIntensity:0});
  const bulb=new T.SphereGeometry(1,7,4);
  if(lighting)bulb.scale(.177,.012,.113).translate(reach,6.445,0);
  else bulb.scale(.418,.083,.176).translate(reach,6.455,0);
  const lenses=batch("Lamp lenses",bulb,lens,posts,false);

  // The sag is measured from the line joining the actual insulator heights.
  // Continuous four-sided jackets avoid seams between successive segments.
  const cable=new T.MeshBasicMaterial({color:0x282b28,side:T.DoubleSide});
  let wire;
  const wireEye=lighting?.wireEye??((p,s)=>[p.x+s*.65*cos(p.yaw),p.z-s*.65*sin(p.yaw)]);
  const jacket=lighting?.wireEye ? .006 : .021;
  function cables(links){
    if(wire){
      group.remove(wire);wire.geometry.dispose();wire=null;
    }
    if(!links.length)return;
    const xyz=[],index=[];
    for(const {a,b,d,sag} of links){
      const n=Math.ceil(d/2);
      for(const s of [-1,1]){
        const [x,z]=wireEye(a,s),[endX,endZ]=wireEye(b,s);
        const dx=endX-x,dz=endZ-z;
        for(let j=0;j<=n;j++){
          const t=j/n,u=x+t*dx,v=z+t*dz,h=a.y+t*(b.y-a.y)+8.23-4*t*(1-t)*sag;
          for(let k=0;k<4;k++){
            const r=jacket*cos(k*Math.PI/2),i=xyz.length/3,m=k===3?i-3:i+1;
            xyz.push(u+dz/d*r,h+jacket*sin(k*Math.PI/2),v-dx/d*r);
            if(j)index.push(i-4,m-4,m,i-4,m,i);
          }
        }
      }
    }
    const geometry=new T.BufferGeometry();
    geometry.setAttribute("position",new T.Float32BufferAttribute(xyz,3));
    geometry.setIndex(index);
    wire=add("Overhead lines",new T.Mesh(geometry,cable));
  }
  if(!region)cables(spans);

  // Put both faces of each nameplate into a single draw. The back face gets
  // its own winding and UVs to keep the lettering readable from either side.
  function signs(){
    const names=[...new Set(signed.map(p=>p.name))];
    const canvas=document.createElement("canvas");
    const rows=min(36,names.length),cols=Math.ceil(names.length/rows);
    canvas.width=512*cols;canvas.height=112*rows;
    const ctx=canvas.getContext("2d");
    ctx.fillStyle="#174840";ctx.fillRect(0,0,canvas.width,canvas.height);
    ctx.textAlign="center";ctx.textBaseline="middle";
    ctx.font="bold 60px system-ui, sans-serif";ctx.lineWidth=4;
    ctx.fillStyle=ctx.strokeStyle="#fff6d8";
    names.forEach((name,i)=>{
      const x=Math.floor(i/rows)*512,y=(i%rows)*112;
      ctx.strokeRect(x+6,y+6,500,100);
      ctx.fillText(name,x+256,y+56,472);
    });
    const map=new T.CanvasTexture(canvas);
    map.colorSpace=T.SRGBColorSpace;map.anisotropy=4;
    const pos=[],uv=[],faces=[];
    for(const p of signed){
      const i=names.indexOf(p.name),w=.33+.059*p.name.length;
      for(const s of [-1,1]){
        const j=pos.length/3;
        for(const t of [0,1])for(const u of [0,1]){
          const x=s*(2*u-1)*w,z=.19*s;
          pos.push(p.x+cos(p.yaw)*x+sin(p.yaw)*z,p.y+2.66+.431*t,p.z-sin(p.yaw)*x+cos(p.yaw)*z);
          uv.push((Math.floor(i/rows)+u)/cols,1-(i%rows+1-t)/rows);
        }
        faces.push(j,j+1,j+2,j+2,j+1,j+3);
      }
    }
    const g=new T.BufferGeometry();
    g.setAttribute("position",new T.Float32BufferAttribute(pos,3));
    g.setAttribute("uv",new T.Float32BufferAttribute(uv,2));
    g.setIndex(faces);
    return add("Street names",new T.Mesh(g,new T.MeshBasicMaterial({map})));
  }
  const plates=signed.length && typeof document!=="undefined"?signs():null;

  // One additive sprite batch supplies the soft dusk halos without adding a
  // separate light or shadow camera to every pole.
  const pixels=new Uint8Array(64*64*4);
  for(let i=0;i<4096;i++){
    const d=hypot(i%64-31.5,Math.floor(i/64)-31.5)/32;
    pixels.set([255,255,255,255*max(0,1-d)**3],i*4);
  }
  const glow=new T.DataTexture(pixels,64,64);
  glow.magFilter=T.LinearFilter;glow.needsUpdate=true;
  const g=new T.BufferGeometry();
  g.setAttribute("position",new T.Float32BufferAttribute(posts.flatMap(p=>[
    p.x+reach*cos(p.yaw),p.y+6.45,p.z-reach*sin(p.yaw)]),3));
  const halos=add("Evening lights",new T.Points(g,new T.PointsMaterial({map:glow,color:0xffc273,
    depthWrite:false,transparent:true,blending:T.AdditiveBlending,size:3.74})));
  // Keep the soft reflected pool on the street grade. It shares the halo
  // falloff texture and needs no per-lamp shadow map.
  const pools=region && posts.length?add("Pavement light",new T.InstancedMesh(
    new T.PlaneGeometry(6.7,9.3).rotateX(-Math.PI/2),new T.MeshBasicMaterial({
      map:glow,color:0xffac55,transparent:true,depthWrite:false,blending:T.AdditiveBlending
    }),posts.length)):null;
  if(pools)pools.frustumCulled=false;
  let prevX=Infinity,prevZ=Infinity,prevH=Infinity;
  const plateFaces=plates?.geometry.index.array.slice();
  function localFixtures(x,z){
    // Keep bulb, halo, crossarm and wire together along the moving boundary.
    // Rebuild the wire batch only if an actual span enters or leaves.
    let changed=false,count=0;
    if(pools)pools.count=0;
    for(const p of posts){
      const distance=hypot(p.x-x,p.z-z),active=distance<440;
      if(active!==p.active && p.live)changed=true;
      p.active=active;
      if(!active)continue;
      matrix.makeRotationY(p.yaw).setPosition(p.x,p.y,p.z);
      lenses.setMatrixAt(count,matrix);
      g.attributes.position.setXYZ(count++,p.x+reach*cos(p.yaw),p.y+6.45,p.z-reach*sin(p.yaw));
      if(distance<197){
        const u=cos(p.yaw),v=-sin(p.yaw),a=p.x+u*3.82,b=p.z+v*3.82;
        const {ground}=surface;
        matrix.setPosition(a,ground(a,b)+.052,b);
        matrix.elements[1]=(ground(a+u,b+v)-ground(a-u,b-v))*.5;
        matrix.elements[9]=(ground(a-v,b+u)-ground(a+v,b-u))*.5;
        pools.setMatrixAt(pools.count++,matrix);
      }
    }
    if(pools)pools.instanceMatrix.needsUpdate=true;
    if(lenses){lenses.count=count;lenses.instanceMatrix.needsUpdate=true;}
    g.setDrawRange(0,count);
    g.attributes.position.needsUpdate=true;
    g.computeBoundingSphere();
    if(plates){
      const geometry=plates.geometry;
      let n=0;
      for(let i=0;i<signed.length;i++)if(signed[i].active){
        geometry.index.array.set(plateFaces.subarray(12*i,12*i+12),n);
        n+=12;
      }
      geometry.index.needsUpdate=true;geometry.setDrawRange(0,n);
    }
    if(changed)cables(spans.filter(s=>s.a.active && s.b.active));
  }
  function update(x,z,height,t,dusk){
    // Keep the simple shafts beyond the last visible custom lamp. Leave
    // the local signs, wires and light pools on their original budget.
    const local=height<175;
    group.visible=local || !!lighting && height<lighting.far+15;
    stats.draws=stats.triangles=0;
    if(!group.visible)return;
    // Both batches reserve enough room for every pole. Only repartition
    // when the eye has travelled a few metres, without reallocating buffers.
    if(hypot(x-prevX,z-prevZ,height-prevH)>9){
      prevX=x;prevZ=z;prevH=height;
      if(region)localFixtures(x,z);
      for(const {list,near,far} of poleBatches){
        near.count=far.count=0;
        for(const p of list){
          const d=hypot(p.x-x,p.z-z,height);
          if(region && (lighting?d>lighting.far+15:!p.active))continue;
          const mesh=d<139?near:far;
          matrix.makeRotationY(p.yaw).setPosition(p.x,p.y,p.z);
          mesh.setMatrixAt(mesh.count++,matrix);
        }
        near.instanceMatrix.needsUpdate=far.instanceMatrix.needsUpdate=true;
      }
    }
    if(plates)plates.visible=height<47;
    if(wire)wire.visible=local;
    if(lighting && !local)dusk=0;
    lens.emissiveIntensity=3.7*dusk;
    if(lighting && lenses)lenses.visible=dusk>0;
    halos.visible=dusk>0;
    halos.material.opacity=.86*dusk;
    if(pools){
      pools.visible=dusk>0;
      pools.material.opacity=.52*dusk;
    }
    for(const mesh of group.children){
      if(!mesh.visible || mesh.count===0)continue;
      stats.draws++;
      if(mesh.isMesh)stats.triangles+=min(mesh.geometry.drawRange.count,mesh.geometry.index?.count??mesh.geometry.attributes.position.count)/3*
        (mesh.isInstancedMesh?mesh.count:1);
    }
  }
  update(0,0,0,0,0);
  return {group,update,obstacles,stats,posts,spans,lighting};
};
