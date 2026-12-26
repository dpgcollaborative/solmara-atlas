// Metre-scale prop construction. +Y up, the front of a prop faces +Z.
globalThis.MarindiKit = function (T) {
  const materials = new Map(), primitives = new Map();
  function random(seed) {
    let n=seed>>>0;
    return () => (n=(Math.imul(n,1664525)+1013904223)>>>0)/4294967296;
  }

  function paint(color) {
    if (color.isMaterial) return color;
    if (!materials.has(color)) materials.set(color,new T.MeshStandardMaterial({
      color,roughness:.88,side:T.DoubleSide
    }));
    return materials.get(color);
  }
  function mesh(parent,color,geometry,x=0,y=0,z=0) {
    const m=new T.Mesh(geometry,paint(color));
    m.position.set(x,y,z);
    m.castShadow=m.receiveShadow=!m.material.transparent;
    parent.add(m);
    return m;
  }
  function cached(key,create) {
    if (!primitives.has(key)) primitives.set(key,create());
    return primitives.get(key);
  }
  function box(parent,color,x,y,z,w,h,d) {
    const m=mesh(parent,color,cached("box",()=>new T.BoxGeometry()),x,y,z);
    m.scale.set(w,h,d);
    return m;
  }
  function cylinder(parent,color,x,y,z,top,bottom,h,n=12) {
    const r=Math.max(top,bottom)||1;
    const g=cached(["c",top/r,bottom/r,n].join(),()=>new T.CylinderGeometry(top/r,bottom/r,1,n));
    const m=mesh(parent,color,g,x,y,z);
    m.scale.set(r,h,r);
    return m;
  }
  function sphere(parent,color,x,y,z,rx,ry,rz,n=10) {
    const m=mesh(parent,color,cached("s"+n,()=>new T.SphereGeometry(1,n,Math.max(4,Math.round(n*.67)))),x,y,z);
    m.scale.set(rx,ry,rz);
    return m;
  }
  function beam(parent,color,from,to,w,d=w) {
    const a=new T.Vector3(...from), b=new T.Vector3(...to);
    const mid=a.clone().lerp(b,.5);
    const m=box(parent,color,mid.x,mid.y,mid.z,w,a.distanceTo(b),d);
    m.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),b.sub(a).normalize());
    return m;
  }
  function sign(parent,text,x,y,z,w,h,options={}) {
    const {bg="#124c46",ink="#ffefd1",font="bold 80px Georgia",border}=options;
    const mat=new T.MeshBasicMaterial({transparent:true,side:T.DoubleSide});
    if (typeof document!=="undefined") {
      const canvas=document.createElement("canvas");
      canvas.width=Math.max(256,Math.min(2048,Math.round(192*w/h)));
      canvas.height=Math.round(canvas.width*h/w);
      const ctx=canvas.getContext("2d");
      ctx.fillStyle=bg;
      ctx.fillRect(0,0,canvas.width,canvas.height);
      if (border) {
        ctx.lineWidth=Math.max(2,canvas.height*.023);
        ctx.strokeStyle=border;
        const s=canvas.height*.056;
        ctx.strokeRect(s,s,canvas.width-2*s,canvas.height-2*s);
      }
      ctx.fillStyle=ink;
      ctx.textAlign="center";
      ctx.textBaseline="middle";
      ctx.font=font;
      const metrics=ctx.measureText(text);
      const factor=Math.min(canvas.width*.9/metrics.width,canvas.height*.63/
        (metrics.actualBoundingBoxAscent+metrics.actualBoundingBoxDescent));
      ctx.translate(canvas.width/2,canvas.height/2);
      ctx.scale(factor,factor);
      ctx.fillText(text,0,(metrics.actualBoundingBoxAscent-metrics.actualBoundingBoxDescent)/2);
      mat.map=new T.CanvasTexture(canvas);
      mat.map.colorSpace=T.SRGBColorSpace;
      mat.map.anisotropy=4;
    }
    const label=mesh(parent,mat,new T.PlaneGeometry(w,h),x,y,z);
    label.userData.text=text;
    return label;
  }

  // Bake static, opaque pieces in local space. Materials with their own
  // textures and independently articulated parts stay separate.
  const batchMaterial=new T.MeshStandardMaterial({vertexColors:true,roughness:.88,side:T.DoubleSide});
  function finish(group) {
    group.updateWorldMatrix(true,true);
    const inverse=group.matrixWorld.clone().invert();
    const parts=[];
    let count=0;
    group.traverse(o=>{
      if (!o.isMesh || o.isInstancedMesh || !o.visible || !o.material.isMeshStandardMaterial ||
          o.material.map || o.material.transparent || o.material.vertexColors || o.material.emissive.getHex()!==0) return;
      parts.push(o);
      count+=o.geometry.index?.count ?? o.geometry.attributes.position.count;
    });
    if (!count) return group;
    const p=new Float32Array(count*3), n=new Float32Array(count*3), c=new Float32Array(count*3);
    const point=new T.Vector3(), matrix=new T.Matrix4(), normal=new T.Matrix3();
    let at=0;
    for (const o of parts) {
      matrix.multiplyMatrices(inverse,o.matrixWorld);
      normal.getNormalMatrix(matrix);
      const g=o.geometry;
      if (!g.attributes.normal) g.computeVertexNormals();
      const {position,normal:direction}=g.attributes;
      const end=g.index?.count ?? position.count;
      for(let j=0;j<end;j++){
        const i=g.index?g.index.getX(j):j;
        point.fromBufferAttribute(position,i).applyMatrix4(matrix).toArray(p,at);
        point.fromBufferAttribute(direction,i).applyNormalMatrix(normal).toArray(n,at);
        o.material.color.toArray(c,at);
        at+=3;
      }
      o.removeFromParent();
    }
    const g=new T.BufferGeometry();
    g.setAttribute("position",new T.BufferAttribute(p,3));
    g.setAttribute("normal",new T.BufferAttribute(n,3));
    g.setAttribute("color",new T.BufferAttribute(c,3));
    mesh(group,batchMaterial,g);
    return group;
  }
  return {mesh,box,cylinder,sphere,beam,sign,finish,random};
};
