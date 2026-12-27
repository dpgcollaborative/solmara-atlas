// The registered ring is the eaves line. Keep the same silhouette at every
// distance and build street geometry in stages while travelling.
globalThis.worldArchitecture=function(T,kit,data,surface,tiles){
  const group=new T.Group();
  group.name="Marindi buildings "+data.housingVersion;
  const entrances=group.userData.entrances=new Map();
  const stats={buildings:0,tiles:0,nearBuildings:0,nearTiles:0,triangles:0,draws:0};
  const ivory="#f8eaca",iron="#333c38",stone="#978977";
  const washes=["#efd39c","#e9b579","#efd9c2","#bbc8bc","#e0b298","#f0e2c7","#bacad0","#d2b686"];
  const paints=["#275b50","#427275","#7b4b34","#3f5964","#685035","#325950","#94503a"];
  const sides=[-1,1], tinted=new Map();
  const clamp=(a,b,c)=>Math.min(c,Math.max(a,b));
  const dusk={value:0};

  // The channels share a 2.56 m repeat. Mineral bloom, pressed iron,
  // overlapping clay pans and bleached timber use the same material pass.
  function fabric(){
    const n=256, pixels=new Uint8ClampedArray(n*n*4), rand=kit.random(9753);
    for(let i=0;i<n;i++)for(let j=0;j<n;j++){
      const a=i*Math.PI/128,b=j*Math.PI/128;
      const grain=(rand()-.5)*36+8*Math.sin(5*a+3*b)+7*Math.cos(3*a-2*b)+4*Math.cos(31*a-13*b);
      const vertical=8*Math.sin(32*a+Math.cos(b))+4*Math.cos(71*a+Math.sin(2*b));
      const clay=j%32, board=j%16;
      pixels.set([
        226+grain+vertical*.45,
        214+grain+29*Math.sin(a*20)+12*Math.cos(a*40)-(i<3||j<3?48:0),
        221+grain+24*Math.sin(a*10)-(clay<4?74-16*clay:0),
        218+grain+vertical-(board<2?67:0)
      ],4*(j*n+i));
    }
    const map=new T.DataTexture(new Uint8Array(pixels.buffer),n,n);
    map.wrapS=map.wrapT=T.RepeatWrapping;
    map.generateMipmaps=true;
    map.minFilter=T.LinearMipmapLinearFilter;
    map.magFilter=T.LinearFilter;
    map.anisotropy=4;
    map.needsUpdate=true;
    const material=new T.MeshStandardMaterial({map,vertexColors:true,side:T.DoubleSide,roughness:.84});
    material.onBeforeCompile=shader=>{
      shader.uniforms.uDusk=dusk;
      shader.vertexShader="attribute float finishId; varying float vFinish;\n"+shader.vertexShader.replace(
        "#include <begin_vertex>","#include <begin_vertex>\n vFinish=finishId;");
      shader.fragmentShader="varying float vFinish; uniform float uDusk;\n"+shader.fragmentShader
        .replace("#include <map_fragment>",`
          vec4 fabric=texture2D(map,vMapUv);
          float wash=vFinish<.5?fabric.r:vFinish<1.5?fabric.g:vFinish<2.5?fabric.b:fabric.a;
          float pane=0.;
          vec2 edge=min(vMapUv,1.-vMapUv);
          float rim=min(edge.x,edge.y);
          float blur=clamp(fwidth(rim)*.56,.004,.09);
          if(vFinish>6.5){
            // Repeat window bays at the actual floor height, filtering the
            // pattern down to a mean wall colour at sub-pixel distances.
            vec2 q=abs(fract(vMapUv)-.5);
            vec2 blurXY=clamp(fwidth(vMapUv)*.65,.025,.44);
            vec2 opening=1.-smoothstep(vec2(.153,.217)-blurXY,vec2(.153,.217)+blurXY,q);
            float average=smoothstep(.37,1.3,max(blurXY.x,blurXY.y)*2.8);
            float glass=mix(opening.x*opening.y,.13,average)*step(0.,vMapUv.y);
            diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.034,.051,.056),glass*.85);
          }
          else if(vFinish<3.5) diffuseColor.rgb*=wash;
          else {
            pane=smoothstep(.058-blur,.058+blur,rim);
            float reveal=smoothstep(.07,.12,rim);
            vec3 glass=diffuseColor.rgb*(.43+.57*reveal)+vec3(.024,.043,.061)*pow(vMapUv.y,3.);
            diffuseColor.rgb=mix(vec3(.79,.67,.47),glass,pane);
          }
        `)
        .replace("#include <emissivemap_fragment>",`
          if(vFinish>4.5&&vFinish<6.5)totalEmissiveRadiance+=vec3(1.,.51,.19)*uDusk*(vFinish-4.)*.52*pane;
        `);
    };
    return material;
  }
  const material=fabric();

  function batch(){
    const positions=[],colors=[],tex=[],ids=[],indices=[];
    const owners=[];
    function mark(b){
      if(data.region)owners.push({end:indices.length/3,id:b.structureId});
    }
    function face(color,points,type=0,coords,shade){
      if(!tinted.has(color))tinted.set(color,new T.Color(color));
      const tint=tinted.get(color),start=ids.length;
      for(let i=0;i<points.length;i++){
        const [x,y,z]=points[i], f=shade?shade[i]:1;
        positions.push(x,y,z);
        colors.push(tint.r*f,tint.g*f,tint.b*f);
        ids.push(type);
        tex.push((coords?coords[i][0]:x)/2.56,(coords?coords[i][1]:z)/2.56);
        if(i>=2)indices.push(start,start+i-1,start+i);
      }
    }
    function finish(){
      const g=new T.BufferGeometry();
      g.setIndex(indices);
      for(const [name,values,n] of [["position",positions,3],["color",colors,3],["uv",tex,2]]){
        g.setAttribute(name,new T.Float32BufferAttribute(values,n));
      }
      g.setAttribute("finishId",new T.Uint8BufferAttribute(ids,1));
      g.computeVertexNormals();
      const mesh=kit.mesh(group,material,g);
      if(owners.length)mesh.userData.owners=owners;
      return mesh;
    }
    return {face,finish,mark};
  }

  // Local facade coordinates increase along a clockwise ring; depth is positive
  // outside. A door can be registered exactly at a corner of the original plan.
  function frame([x,z],[a,b]){
    const w=Math.hypot(a-x,b-z),dx=(a-x)/w,dz=(b-z)/w;
    const along=([u,v])=>(u-x)*dx+(v-z)*dz;
    const depth=([u,v])=>(u-x)*dz-(v-z)*dx;
    const at=(s,y,d=0)=>[x+dx*s-dz*d,y,z+dz*s+dx*d];
    return {w,at,along,depth,yaw:Math.atan2(-dz,dx)};
  }

  function plan(b){
    const ring=b.ring,edges=ring.map((p,i)=>frame(p,ring[(i+1)%ring.length]));
    const long=edges.reduce((a,e)=>e.w>a.w?e:a);
    const score=e=>Math.hypot(e.depth(b.entrance),Math.max(0,-e.along(b.entrance),e.along(b.entrance)-e.w))+
      (e.w<2.25?2:0)-e.w*.0001;
    const front=edges.reduce((a,e)=>score(e)<score(a)?e:a);
    // At an acute corner (e.g. Moor Way), recessing a rectangular doorway
    // can put its far jamb outside the plot. Intersect each end with the
    // adjacent wall and limit the recess so the door stays near the gate.
    const index=edges.indexOf(front);
    const prev=ring[(index+ring.length-1)%ring.length],next=ring[(index+2)%ring.length];
    const left=front.depth(prev)>.01?Math.max(0,front.along(prev)/front.depth(prev)):0;
    const right=front.depth(next)>.01?Math.max(0,(front.w-front.along(next))/front.depth(next)):0;
    const porch=front.w<4?.06:b.detail==="veranda"?1.25:b.housingKind==="apartments"?.95:b.detail==="awning"?.74:.29;
    const inset=Math.min(porch,1.1/Math.max(1e-6,left,right));
    const start=left*inset,end=front.w-right*inset;
    const s=clamp(front.along(b.entrance),start+.79,end-.79);
    const [doorX,,doorZ]=front.at(s,0,-inset+.05);
    const levels=ring.map(p=>surface.ground(...p));
    const level=Math.max(...levels),piers=b.base==="piers";
    const base=level+(piers?.88:.18),foot=Math.min(...levels)-.38;
    const flat=b.form==="flat",peak=level+b.height_m;
    const eave=peak-(flat?.44:b.kind==="store"?.52:b.roof==="thatch"?2.45:1.55);
    const floor=(eave-base)/b.floors;
    if(b.addresses.length){
      entrances.set(b.id,{x:b.entrance[0],z:b.entrance[1],doorX,doorZ,y:base});
    }
    let seed=427;
    for(const c of b.id)seed=Math.imul(seed^c.charCodeAt(0),16777619);
    const random=kit.random(seed^seed>>>16);
    const choose=a=>a[Math.floor(random()*a.length)];
    const paint=choose(paints);
    const wash=b.wall==="timber"?choose(["#ae7952","#a4b7aa","#b69c81"]):
      b.wall==="woven"?"#c79861":b.wall==="sheet"?"#b5b7ab":choose(washes);
    const wall=b.wall==="masonry"?0:b.wall==="sheet"?1:3;
    return {b,edges,long,front,s,foot,base,peak,eave,floor,flat,piers,inset,start,end,wash,paint,wall,seed};
  }

  // Clip the planes over the footprint, including re-entrant wings. Gables
  // have two slopes and hips have four, with a finite ridge even on square lots.
  function clip(poly,f){
    const result=[];
    let a=poly.at(-1);
    for(const b of poly){
      const u=f(a),v=f(b);
      if(u*v<0)result.push([a[0]+(b[0]-a[0])*u/(u-v),a[1]+(b[1]-a[1])*u/(u-v)]);
      if(v>=0)result.push(b);
      a=b;
    }
    return result;
  }

  function roof({b,long,edges,eave,peak,flat,wash,seed},face,skyline=false){
    const {along,depth,at,w}=long;
    const ring=b.ring,materialId=b.roof==="metal"?1:b.roof==="tile"?2:b.roof==="thatch"?3:0;
    const h=Math.max(...ring.map(depth));
    const min=Math.min(...ring.map(along)),max=Math.max(...ring.map(along));
    const run=Math.min(h*.44,(max-min)*.35);
    const planes=[p=>depth(p)*2/h,p=>2-depth(p)*2/h];
    if(b.form==="hip")planes.push(p=>(along(p)-min)/run,p=>(max-along(p))/run);
    const lift=k=>eave+(peak-eave)*k;
    const convex=edges.every(e=>ring.every(p=>e.depth(p)>-.001));
    const polygons=convex?[ring]:T.ShapeUtils.triangulateShape(ring.map(p=>new T.Vector2(...p)),[])
      .map(tri=>tri.map(i=>ring[i]));
    for(const part of polygons){
      if(flat){
        face(b.finish,part.map(([x,z])=>[x,eave,z]));
        continue;
      }
      for(const f of planes){
        let poly=part;
        for(const q of planes)if(f!==q)poly=clip(poly,p=>q(p)-f(p));
        if(poly.length<3)continue;
        const end=planes.indexOf(f)>1;
        face(b.finish,poly.map(p=>[p[0],lift(f(p)),p[1]]),materialId,
          poly.map(p=>end?[depth(p),along(p)]:[along(p),depth(p)]));
        if(!skyline&&!end){
          const cap=clip(poly,p=>f(p)-1+.176/h);
          if(cap.length>=3)face("#96563e",cap.map(p=>[p[0],lift(f(p))+.035,p[1]]));
        }
      }
    }

    // Follow every change of slope along the perimeter to close the gables.
    for(const [i,e] of edges.entries()){
      if(flat){
        strip(face,e,b.finish,0,eave-.15,0,e.w,.59);
        if(!skyline)strip(face,e,ivory,0,peak-.07,.014,e.w,.07);
        continue;
      }
      const a=ring[i],c=ring[(i+1)%ring.length];
      for(const f of planes){
        let left=0,right=1;
        for(const q of planes){
          if(q===f)continue;
          const u=q(a)-f(a),v=q(c)-f(c);
          if(u<0&&v<0){right=0;break;}
          if(u<0)left=Math.max(left,u/(u-v));
          if(v<0)right=Math.min(right,u/(u-v));
        }
        if(right-left<.0001)continue;
        const x=left*e.w,y=right*e.w;
        const l=lift(f(a)+(f(c)-f(a))*left),r=lift(f(a)+(f(c)-f(a))*right);
        if(Math.max(l,r)>eave+.001)face(wash,[e.at(x,eave),e.at(y,eave),e.at(y,r),e.at(x,l)]);
        if(!skyline)face("#71543e",[e.at(x,l-.135,.025),e.at(y,r-.135,.025),e.at(y,r,.025),e.at(x,l,.025)]);
      }
    }
    if(skyline)return;
    const mid=w*.5, ridge=h*.5;
    // Measure the usable slab under the whole fitting. The plan's midpoint
    // can lie in the open yard between the two wings.
    function deck(width){
      const strip=clip(clip(ring,p=>along(p)-mid+width/2),p=>mid+width/2-along(p));
      return Math.min(h,...strip.map(depth).filter(d=>d>.01))/2;
    }
    const y=d=>flat?eave:lift(d/ridge);
    const panel=(color,x,z,width,length,offset,type=0)=>{
      const p=(u,v)=>at(u,y(v)+offset,-v);
      face(color,[p(x,z),p(x+width,z),p(x+width,z+length),p(x,z+length)],type,
        [[0,0],[width,0],[width,length],[0,length]]);
    };
    if(b.detail==="solar"||b.detail==="patched"){
      const solar=b.detail==="solar";
      const n=solar?Math.min(5,Math.max(1,Math.floor(w*.4))):1;
      const width=n*1.04,d=Math.min(ridge*.67,solar?1.69:2.4),z=flat?deck(width+.22)-d/2:.38;
      panel(solar?"#d1d6cf":seed&1?"#c1bba8":"#8c5944",mid-width/2-.06,z-.06,width+.12,d+.12,.07,solar?0:1);
      if(solar)for(let i=0;i<n;i++){
        const x=mid-width/2+i*1.04;
        for(const j of [0,1])panel("#2b485d",x+.025,z+j*d/2,.99,d/2-.033,.09);
      }
    }
    if(b.detail==="vent"){
      const width=Math.min(w*.24,3.8);
      box(face,long,iron,mid,peak+.036,-ridge,width,.2,.39);
      box(face,long,"#c0bdad",mid,peak+.16,-ridge,width+.1,.061,.55);
    }
    if(b.detail==="tank"){
      const z=-deck(2.06);
      box(face,long,stone,mid,eave+.23,z,1.96,.46,1.96);
      tank(face,long,mid,z,eave+.46,.81,1.65,"#314442");
      tank(face,long,mid,z,eave+2.11,.38,.16,iron);
    }
  }

  function strip(face,e,color,s,y,d,w,h,type=0,shade){
    face(color,[e.at(s,y,d),e.at(s+w,y,d),e.at(s+w,y+h,d),e.at(s,y+h,d)],type,
      [[s,y],[s+w,y],[s+w,y+h],[s,y+h]],shade);
  }
  function box(face,e,color,s,y,d,w,h,t){
    const l=s-w/2,r=s+w/2,f=d+t/2,b=d-t/2;
    const ring=[[l,f],[r,f],[r,b],[l,b]];
    const upper=ring.map(([a,c])=>e.at(a,y+h/2,c)),lower=ring.map(([a,c])=>e.at(a,y-h/2,c));
    face(color,upper);
    face(color,lower);
    for(let i=0;i<4;i++){
      const j=(i+1)%4;
      face(color,[lower[i],lower[j],upper[j],upper[i]]);
    }
  }
  function tank(face,e,x,z,y,r,h,color){
    const ring=[];
    for(let j=0;j<12;j++){
      const a=j*Math.PI/6;
      ring.push([x+r*Math.cos(a),z+r*Math.sin(a)]);
    }
    const base=ring.map(([a,b])=>e.at(a,y,b)),top=ring.map(([a,b])=>e.at(a,y+h,b));
    face(color,top);
    for(let i=0;i<12;i++){
      const j=(i+1)%12;
      face(color,[base[i],base[j],top[j],top[i]],3,[[0,0],[.4,0],[.4,h],[0,h]]);
    }
  }

  // Optional close fittings use the same inset and bay centres as the glass.
  // Keep the coloured underlays at every distance, even during a tile swap.
  const fittings=new Map();
  const frontBays=length=>Math.floor(length/3.28);
  function fitHomes(visit){
    for(const block of blocks){
      for(const [i,b] of block.buildings.entries()){
        if(b.kind!=="housing")continue;
        const p=block.plans?.[i]||plan(b),n=frontBays(p.end-p.start);
        const detail=visit(p,n);
        if(detail)fittings.set(b,detail);
      }
      // The small map already drew its permanent facades during startup.
      if(block.facade&&block.buildings.some(b=>fittings.has(b))){
        remove(block.facade);
        block.facade=draw(block,false);
      }
    }
  }

  // Cut only the front plaster. Each opening has a shallow boxed reveal
  // ending at its original distant door or glass, behind the inserted kit.
  function recessedWall(p,detail,face){
    const {front,base,start,end,inset,floor,wash,wall,b}=p,d=-inset;
    const level=f=>f===1&&detail.balcony?detail.balcony.bottom:base+floor*f;
    const tone=y=>.6+.27*(y-base)/(p.eave-base);
    const plaster=(l,r,y,h)=>{
      if(r-l>.001&&h>.001)strip(face,front,wash,l,y,d,r-l,h,wall,[tone(y),tone(y),tone(y+h),tone(y+h)]);
    };
    for(let f=0;f<b.floors;f++){
      const y=level(f),ceiling=level(f+1);
      let left=start;
      for(const a of detail.rows[f]){
        const {l,r,bottom,top,back}=a;
        plaster(left,l,y,ceiling-y);
        plaster(l,r,y,bottom-y);
        plaster(l,r,top,ceiling-top);
        const ring=[[l,bottom],[r,bottom],[r,top],[l,top]];
        for(let i=0;i<4;i++){
          const u=ring[i],v=ring[(i+1)%4];
          face(wash,[front.at(...u,d),front.at(...v,d),front.at(...v,d-back),front.at(...u,d-back)]);
        }
        strip(face,front,iron,l,bottom,d-back,r-l,top-bottom);
        left=r;
      }
      plaster(left,end,y,ceiling-y);
    }
  }

  function build(plan,face,near){
    const {b,edges,front,s,foot,base,eave,floor,piers,inset,start,end,wash,paint,wall,seed}=plan;
    const fitted=fittings.get(b);
    const rand=kit.random(seed);
    if(!near)roof(plan,face);
    for(const e of edges){
      const main=e===front,w=e.w,d=main?-inset:0;
      const offset=main?start:0,length=main?end-start:w;
      const panel=(...args)=>strip(face,e,...args);
      const beam=(...args)=>box(face,e,...args);
      if(!near){
        if(piers){
          const n=Math.ceil(w/3.5);
          for(let j=0;j<n;j++)beam("#574334",w*j/n,(base+foot)/2,-.12,.24,base-foot,.24);
          panel(stone,0,base-.17,0,w,.17);
        }else panel("#897965",0,foot,0,w,base-foot,0,[.42,.42,.98,.98]);
        if(main&&fitted)recessedWall(plan,fitted,face);
        else panel(wash,offset,base,d,length,eave-base,wall,[.6,.6,.87,.87]);
        if(main){
          for(const y of [base,eave])face(y===base?"#bba589":stone,[e.at(0,y),e.at(w,y),e.at(end,y,d),e.at(start,y,d)]);
          for(const [a,b] of [[0,start],[w,end]])face(wash,[e.at(a,base),e.at(b,base,d),e.at(b,eave,d),e.at(a,eave)]);
          const backing=d-(fitted?.door?.back||0);
          panel(ivory,s-.72,base,backing+.018,1.44,2.44);
          panel(paint,s-.61,base,backing+.034,1.22,2.32,3);
          panel(iron,s-.57,base+2.06,backing+.046,1.14,.21);
        }
      }else{
        if(main&&fitted?.door){
          const {l,r}=fitted.door;
          panel(paint,offset,base,d+.016,l-offset,.23);
          panel(paint,r,base,d+.016,end-r,.23);
        }else panel(paint,offset,base,d+.016,length,.23);
        // Sawn fascia, lintel and a downpipe tucked behind the eave.
        beam(ivory,w/2,eave-.126,.032,w,.135,.18);
        if(w>5&&(!main||!fitted?.door||end-fitted.door.r>.35)){
          beam("#9a9b91",offset+length-.25,(base+eave)/2,d+.09,.098,eave-base,.09);
          for(const y of [base+.63,eave-.44])beam(iron,offset+length-.25,y,d+.11,.126,.055,.12);
        }
        if(main&&!fitted?.door){
          for(const sign of sides){
            beam(ivory,s+.664*sign,base+1.23,d+.043,.105,2.46,.125);
            for(const y of [.57,1.57]){
              panel(iron,s+.263*sign-.219,base+y-.418,d+.048,.438,.836);
              panel(paint,s+.263*sign-.194,base+y-.389,d+.059,.388,.778);
            }
          }
          beam("#cea559",s+.425,base+1.01,d+.115,.062,.17,.117);
          beam(ivory,s,base+2.4,d+.076,1.64,.134,.161);
        }
        if(main){
          const [x,,z]=e.at(s,base),delta=base-surface.ground(x,z);
          const steps=Math.max(1,Math.ceil(delta/.184));
          for(let j=1;!entrances.thresholds?.has(b.id)&&j<steps;j++){
            const h=delta*(steps-j)/steps;
            beam("#b4a089",s,base-delta+(h-.24)/2,j*.239-.119,1.61,h+.24,.24);
          }
        }
      }
      for(let f=0;f<b.floors;f++){
        const y=base+f*floor;
        if(near&&f){
          if(main&&fitted?.balcony){
            const {l,r}=fitted.balcony;
            panel(ivory,offset,y-.134,d+.028,l-offset,.134);
            panel(ivory,r,y-.134,d+.028,end-r,.134);
          }else panel(ivory,offset,y-.134,d+.028,length,.134);
        }
        const bays=b.kind==="store"?0:main?frontBays(length):Math.floor(length/3.98);
        for(let i=0;i<bays;i++){
          const c=offset+length*(i+.5)/bays;
          if(main&&!f&&Math.abs(c-s)<1.9)continue;
          const light=rand(),shutters=(seed+i)%3!==0&&b.kind==="housing";
          const wide=main&&b.kind==="mixed"&&!f,span=wide?2.36:1.28;
          const bottom=y+(wide?.43:.88),h=wide?1.98:1.43;
          if(!near){
            // A single pane includes its antialiased plaster reveal. Normalized
            // texture coordinates stop the glow at the edge of the glass.
            const u=c-span/2-.095,v=c+span/2+.095,l=bottom-.09,t=bottom+h+.09;
            const depth=d+.05-(main&&fitted?.windows.get(f*bays+i)?.back||0);
            face(light<.23?"#433830":"#24373b",
              [e.at(u,l,depth),e.at(v,l,depth),e.at(v,t,depth),e.at(u,t,depth)],
              light<.34?5+i%2:4,[[0,0],[2.56,0],[2.56,2.56],[0,2.56]],[.48,.54,1.55,1.35]);
          }else if(!main||!fitted?.windows.has(f*bays+i)){
            panel(paint,c-.034,bottom,d+.076,.068,h);
            panel(ivory,c-span/2,bottom+h-.36,d+.083,span,.058);
            beam(ivory,c,bottom-.07,d+.112,span+.36,.104,.23);
            if(shutters)for(const side of sides){
              const pos=c+side*1.011;
              panel(paint,pos-.252,bottom-.06,d+.094,.504,h+.12);
              if(main||f===0){
                for(let j=0;j<10;j++)panel("#1e322c",pos-.206,bottom+.056+j*.137,d+.112,.412,.035);
                beam(paint,pos,bottom+.039,d+.112,.55,.073,.086);
              }
            }
          }
        }
        if(!main||inset<.7)continue;
        if(f&&!near){
          beam("#d6c4a4",w/2,y-.09,d/2,w,.18,inset);
          panel(paint,0,y+.95,-.094,w,.082);
        }
        if(f&&near)for(let j=.156;j<w;j+=.24)panel(paint,j,y,-.101,.042,.98);
      }
      if(!main||inset<.7)continue;
      if(!near){
        const n=Math.ceil(w/4.28);
        for(let j=0;j<=n;j++){
          const c=.175+j*(w-.35)/n;
          if(Math.abs(c-s)<.85)continue;
          beam(ivory,c,(base+eave)/2,-.16,.19,eave-base,.19);
        }
        if(b.detail==="awning"){
          const n=Math.round(w/.41);
          for(let i=0;i<n;i++){
            const x=i*w/n,r=(i+1)*w/n,color=i%2?"#f5dfb2":paint;
            face(color,[e.at(x,base+2.82,d),e.at(r,base+2.82,d),e.at(r,base+2.49,.46),e.at(x,base+2.49,.46)]);
            panel(color,x,base+2.35,.46,r-x,.14);
          }
        }
      }else{
        beam(paint,w/2,eave-.23,-.145,w,.21,.23);
        if(b.detail==="veranda"){
          for(let x=.17;x<w-.16;x+=.29){
            const y=eave-.318;
            face(ivory,[e.at(x-.142,y,-.02),e.at(x+.142,y,-.02),e.at(x+.084,y-.094,-.02),
              e.at(x,y-.154,-.02),e.at(x-.084,y-.094,-.02)]);
          }
        }
      }
    }
  }

  const blocks=[];
  function draw(block,near){
    const geometry=batch();
    for(const p of block.plans){
      build(p,geometry.face,near);
      geometry.mark(p.b);
    }
    const mesh=geometry.finish();
    mesh.name=(near?"Joinery ":"Buildings ")+block.tile.id;
    stats.draws++;
    stats.triangles+=mesh.geometry.index.count/3;
    return mesh;
  }
  function remove(mesh){
    stats.draws--;
    stats.triangles-=mesh.geometry.index.count/3;
    mesh.removeFromParent();
    mesh.geometry.dispose();
  }
  const cache=new Map();
  function skyline(block){
    const geometry=batch(),face=geometry.face;
    for(const b of block.buildings){
      const p=plan(b);
      roof(p,face,true);
      for(const e of p.edges){
        const n=Math.floor(e.w/3.98);
        if(!n||b.kind==="store"||p.floor<=0){
          strip(face,e,p.wash,0,p.foot,0,e.w,p.eave-p.foot,p.wall,[.48,.48,.84,.84]);
          continue;
        }
        const w=n*2.56,h=b.floors*2.56,v=(p.foot-p.base)/p.floor*2.56;
        face(p.wash,[e.at(0,p.foot),e.at(e.w,p.foot),e.at(e.w,p.eave),e.at(0,p.eave)],7,
          [[0,v],[w,v],[w,h],[0,h]],[.44,.44,.77,.77]);
      }
      geometry.mark(b);
    }
    const mesh=geometry.finish();
    mesh.name="Skyline "+block.tile.id;
    mesh.castShadow=true;
    stats.draws++;
    stats.triangles+=mesh.geometry.index.count/3;
    return mesh;
  }
  for(const tile of tiles){
    const buildings=tile.buildings.filter(b=>explorerFootprintVisible(b)&&b.siteId!=="MK-001"&&
      !(data.region&&b.siteId==="HF-002")&&!["4 Orchard Lane","6 Orchard Lane","38 Jade Way"].includes(b.label));
    if(!buildings.length)continue;
    const block={tile,buildings,plans:null,near:null};
    if(data.region){
      block.outline=skyline(block);
      cache.set(tile,block);
    }else{
      block.plans=buildings.map(plan);
      block.facade=draw(block,false);
    }
    blocks.push(block);
    stats.tiles++;
    stats.buildings+=buildings.length;
  }

  const stream=data.region&&worldStream([...cache.keys()],(tile,level)=>{
    const block=cache.get(tile);
    if(level>0&&!block.facade){
      block.plans=block.buildings.map(plan);
      block.facade=draw(block,false);
      block.outline.visible=false;
    }
    const add=level===2;
    if(add!==!!block.near){
      if(add)block.near=draw(block,true);
      else{remove(block.near);block.near=null}
      stats.nearTiles+=add?1:-1;
      stats.nearBuildings+=block.buildings.length*(add?1:-1);
    }
    if(!level){
      block.outline.visible=true;
      remove(block.facade);
      block.facade=block.plans=null;
    }
  });
  function update(x,z,height){
    if(stream){Object.assign(stats,stream(x,z,height));return}
    for(const block of blocks){
      const {tile,near,plans}=block;
      const dx=Math.max(0,Math.abs(x-tile.x)-tile.size/2),dz=Math.max(0,Math.abs(z-tile.z)-tile.size/2);
      const active=Math.hypot(dx,dz,height)<(near?89:73);
      if(active===!!near)continue;
      if(active)block.near=draw(block,true);
      else{remove(near);block.near=null;}
      stats.nearTiles+=active?1:-1;
      stats.nearBuildings+=plans.length*(active?1:-1);
    }
  }
  function dispose(){
    for(const mesh of group.children.slice())remove(mesh);
    blocks.length=0;
    fittings.clear();
    cache.clear();
    entrances.clear();
    material.map.dispose();
    material.dispose();
  }
  return {group,stats,update,dispose,fitHomes,setDusk:value=>{dusk.value=clamp(value,0,1);}};
};
