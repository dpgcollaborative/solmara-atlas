// All species share one small leaf atlas. Trunks and crowns are batched by
// neighbourhood so a street view can cull whole stands behind the camera.
globalThis.explorerGroves=function(T,kit,data,surface,nav) {
  const group=new T.Group(),random=kit.random(314887);
  const trunks=group.userData.trunks=[];
  const {sin,cos,PI}=Math,tau=PI*2;
  const paths=data.roads.map(r=>{
    const xs=r.points.map(p=>p[0]),zs=r.points.map(p=>p[1]),w=r.width/2+2;
    return {w,path:explorerPath(r.points),left:Math.min(...xs)-w,right:Math.max(...xs)+w,
      top:Math.min(...zs)-w,bottom:Math.max(...zs)+w};
  });
  const xy=new T.Object3D(),color=new T.Color(),up=new T.Vector3(0,1,0);
  function leaves() {
    const n=256,rgba=new Uint8Array(n*n*4);
    for(let i=0;i<1750;i++){
      const a=random()*tau,r=random()**.59*(.87+.12*sin(7*a)+.07*sin(13*a));
      const x=n*.5+cos(a)*r*111,y=n*.5+sin(a)*r*111;
      const k=a+random()*PI/2,b=4+random()*6.5,h=b*(.27+.25*random());
      const tone=(.43+random()*.67)*(.59+y/n*.7);
      for(let j=Math.floor(y-b);j<y+b;j++)for(let u=Math.floor(x-b);u<x+b;u++){
        const s=((u-x)*cos(k)+(j-y)*sin(k))/b,t=((j-y)*cos(k)-(u-x)*sin(k))/h;
        if(s*s+Math.abs(t)>1)continue;
        const id=(j*n+u)*4;
        for(let l=0;l<3;l++)rgba[id+l]=Math.min(255,(t>0?218:255)*tone);
        rgba[id+3]=255;
      }
    }
    const texture=new T.DataTexture(rgba,n,n);
    texture.magFilter=T.LinearFilter;
    texture.minFilter=T.LinearMipmapLinearFilter;texture.generateMipmaps=true;
    texture.colorSpace=T.SRGBColorSpace;
    texture.needsUpdate=true;
    return texture;
  }
  const greens=["#729949","#8da85b","#748f4a","#54884e","#46835a","#9dae55","#679351"];
  const blooms=["#da4261","#ef8641","#d23b7e","#eed079"];
  const leaf=new T.MeshLambertMaterial({map:leaves(),side:T.DoubleSide,alphaTest:.24});
  const bark=new T.MeshLambertMaterial();
  const palm=MarindiPalm(kit,171).children.find(m=>m.isMesh);
  const geometry=[new T.CylinderGeometry(.62,1,1,5,1,false), new T.PlaneGeometry(),palm.geometry,
    new T.IcosahedronGeometry(1),new T.CircleGeometry(1,9).rotateX(-PI/2)];
  const mats=[bark,leaf,palm.material,bark,new T.MeshBasicMaterial({transparent:true,
    opacity:.18,depthWrite:false,color:"#252110",polygonOffset:true,polygonOffsetFactor:-2})];
  // Keep the curved, individually cut leaves only within sight of a walker.
  const palmShape=new T.Group();
  kit.cylinder(palmShape,"#88654a",.35,3.55,0,.15,.23,7.3,5).rotation.z=-.1;
  for(let i=0;i<12;i++){
    const a=2.4*i,r=2.8+.35*sin(i);
    const frond=kit.sphere(palmShape,greens[i%greens.length],.7+cos(a)*r*.47,7.22+.42*cos(i),sin(a)*r*.47,
      1.64,.15,.42,4);
    frond.rotation.set(0,-a,.32*cos(i),"YXZ");
  }
  const simplePalm=kit.finish(palmShape).children[0].geometry,palms=[];
  group.userData.setDetail=(x,z,height)=>{
    for(const tree of palms){
      const centre=tree.boundingSphere.center;
      const near=height<85 && Math.hypot(x-centre.x,z-centre.z)<340;
      tree.geometry=near?palm.geometry:simplePalm;
    }
  };
  const tiles=new Map();
  function put(tile,i,tint){
    xy.updateMatrix();
    tile[i].push([xy.matrix.clone(),tint?color.set(tint).clone():null]);
  }
  function plant(x,z,size,type,far=false){
    const y=surface.ground(x,z)-.19;
    const key=Math.floor((x+600)/400)+"/"+Math.floor((z+600)/400);
    if(!tiles.has(key))tiles.set(key,geometry.map(()=>[]));
    const tile=tiles.get(key),height=size*(.87+.28*random());
    const shade=greens[Math.floor(random()*greens.length)];
    if(!far && type!=="hedge"){
      trunks.push({x,z,radius:type==="palm"?.41:Math.max(.4,height*.053)});
      xy.position.set(x,y+.16,z);
      xy.rotation.set(0,random()*tau,0);
      xy.scale.set(height*.35,1,height*.32);
      put(tile,4);
    }
    if(type==="palm"){
      xy.position.set(x,y,z);
      xy.rotation.set(0,tau*random(),0);
      xy.scale.setScalar(height/7);
      put(tile,2);
      return;
    }
    if(far){
      xy.position.set(x,y+height*.47,z);
      xy.scale.set(height*1.98,height*1.82,1);
      for(let j=0;j<3;j++){
        xy.rotation.set(j===2?-1.35:-.23,j*2.15+x,.2,"YXZ");
        put(tile,1,color.set(shade).multiplyScalar(j===2?1.18:.91));
      }
      return;
    }
    const bush=type==="hedge",r=height*(bush?.49:.37);
    if(!bush) {
      xy.rotation.set(0,0,0);
      xy.position.set(x,y+height*.31,z);
      xy.scale.set(height*.032,height*.64,height*.032);
      put(tile,0,"#65503a");
    }
    const flowering=bush&&random()<.37?blooms[Math.floor(random()*4)]:null;
    const count=bush?3:6;
    for(let i=0;i<count;i++){
      const a=i*2.399+height;
      const u=i/(count-1),k=1-u*.86;
      const dx=cos(a)*r*k,dz=sin(a)*r*k;
      const dy=height*((bush?.3:.57)+.38*u);
      if(!bush){
        const branch=new T.Vector3(dx,dy-height*.34,dz);
        xy.position.set(x+dx/2,y+height*.34+branch.y/2,z+dz/2);
        xy.scale.set(height*.013,branch.length(),height*.013);
        xy.quaternion.setFromUnitVectors(up,branch.normalize());
        put(tile,0,"#63503b");
      }
      xy.position.set(x+dx,y+dy,z+dz);
      xy.scale.set(r*.35,r*.27,r*.33);
      xy.rotation.set(0,a,0);
      put(tile,3,color.set(shade).multiplyScalar(.32+.27*u));
      for(let j=0;j<5;j++) {
        const angle=a+j*1.72;
        xy.position.set(x+dx+r*.21*cos(angle),y+dy+r*.12*(j-1),z+dz+r*.21*sin(angle));
        xy.scale.set(r*2.26,r*1.85,1);
        xy.rotation.set(j===3?-1.31:-.1-random()*.93,angle,.12,"YXZ");
        put(tile,1,flowering && (j===3||j===2)?flowering:color.set(shade).multiplyScalar(.81+u*.48+.26*random()));
      }
    }
  }
  const occupied=new Set();
  function tryTree(x,z,floral=false){
    const tile=Math.round(x/4)+":"+Math.round(z/4);
    if(occupied.has(tile)||Math.abs(x)<49 && z>-53 && z<78 ||
        nav.pick(x,z,.85)||surface.sampleBank(x,z)<16.2 ||surface.onPath?.(x,z,1.15)||
        paths.some(p=>x>=p.left&&x<=p.right&&z>=p.top&&z<=p.bottom&&p.path.nearest(x,z).distance<p.w))return;
    occupied.add(tile);
    const shrub=floral||random()<.27;
    const palm=!shrub&&random()<.18;
    plant(x,z,shrub?1.2+random()*1.5:5.7+random()*6.6,shrub?"hedge":palm?"palm":"mango");
  }
  for(const b of data.buildings){
    const [x,z]=b.entrance;
    for(let i=0;i<4;i++){
      const a=random()*tau,r=5+random()*11;
      tryTree(x+cos(a)*r,z+sin(a)*r,i<2);
    }
  }
  for(let i=0;i<3250;i++){
    const x=random()*1200-600;
    const z=random()*1200-600;
    if(sin(x/51)+cos(z/46)<0 && random()<.39)continue;
    tryTree(x,z);
  }
  const river=explorerPath(data.river);
  for(let i=0;i<860;i++){
    const {x,z,yaw}=river.at(random()*river.length);
    const r=(17+17*random())*(random()<.5?-1:1);
    tryTree(x+r*cos(yaw),z+r*sin(yaw),i%3===0);
  }
  for(let i=0;i<14700;i++){
    const x=(random()-.5)*2950,z=(random()-.5)*2950;
    const r=Math.max(Math.abs(x),Math.abs(z));
    if(r<590+Math.sin(z/102)*20+Math.cos(x/86)*24||surface.sampleBank(x,z)<24)continue;
    plant(x,z,7+random()*16,"forest",true);
  }
  for(const tile of tiles.values())tile.forEach((items,i)=>{
    if(!items.length)return;
    const mesh=new T.InstancedMesh(geometry[i],mats[i],items.length);
    items.forEach(([matrix,tint],k)=>{
      mesh.setMatrixAt(k,matrix);
      if(tint)mesh.setColorAt(k,tint);
    });
    mesh.receiveShadow=i!==4;
    mesh.castShadow=i<4;
    if(i===2){
      mesh.name="Coconut palms";
      mesh.computeBoundingSphere();
      palms.push(mesh);
    }
    group.add(mesh);
  });
  return group;
};
