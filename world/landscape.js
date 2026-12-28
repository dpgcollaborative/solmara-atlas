// Planting is illustrative. Keep its random stream independent of the register,
// and leave the geometry of streets, walks, bridges and banks to explorerSurface.
globalThis.worldLandscape=function(T,kit,data,surface,tiles,mounts=[]){
  const group=new T.Group(),trunks=[],stats={trees:0,palms:0,gardens:0,fields:0,hinterland:0};
  const {sin,cos,PI,abs,floor,max,min}=Math,tau=PI*2;
  const {sampleBank}=surface;
  const region=data.region,half=region?.half??500;
  const valley=surface.group?.getObjectByName("Marindi valley");
  // The outer hills use much wider triangles than the walkable district.
  // Interpolate the actual two triangles of each river-following grid cell
  // so distant fields sit on the mesh, even at a ridge or a hollow.
  function renderedGround(positions){
    if(!positions)return surface.ground;
    let rows=1;
    while(rows<positions.count && positions.getX(rows)===positions.getX(0))rows++;
    const columns=positions.count/rows;
    function interval(n,at,value){
      let a=0,b=n-1;
      while(b-a>1){
        const i=floor((a+b)/2);
        if(at(i)>value)b=i;
        else a=i;
      }
      return a;
    }
    const east=i=>positions.getX(i*rows);
    return (x,z)=>{
      const i=interval(columns,east,x),start=i*rows;
      const u=(x-east(i))/(east(i+1)-east(i));
      const south=j=>(1-u)*positions.getZ(start+j)+u*positions.getZ(start+rows+j);
      const j=interval(rows,south,z),k=start+j;
      const v=(z-south(j))/(south(j+1)-south(j));
      return (1-max(u,v))*positions.getY(k)+min(u,v)*positions.getY(k+rows+1)
        +abs(u-v)*positions.getY(k+(u>v?rows:1));
    };
  }
  const ground=renderedGround(valley?.geometry.attributes.position);

  // A metre per texel keeps contact shade under the eaves and canopy when
  // the camera flies beyond the small moving shadow map. Sample in local XZ
  // rather than draping another mesh over the curved riverbank.
  const rain={value:0},extent=region?Math.ceil((half+region.halo)/32)*64:1536;
  const shadeMap=new Uint8Array(extent*extent).fill(255);
  function shadeGround(x,z,r,density){
    x+=extent/2-.5;z+=extent/2-.5;
    for(let i=max(0,floor(x-r));i<min(extent,x+r);i++)for(let j=max(0,floor(z-r));j<min(extent,z+r);j++){
      const falloff=1-((x-i)**2+(z-j)**2)/(r*r);
      if(falloff>0){
        const k=j*extent+i;
        shadeMap[k]=min(shadeMap[k],255*(1-density*falloff*falloff));
      }
    }
  }
  function shadeValley(material){
    const texture=new T.DataTexture(shadeMap,extent,extent,T.RedFormat);
    texture.magFilter=T.LinearFilter;
    texture.minFilter=T.LinearMipmapLinearFilter;texture.generateMipmaps=true;
    texture.needsUpdate=true;
    material.onBeforeCompile=shader=>{
      shader.uniforms.valleyShade={value:texture};
      shader.uniforms.rain=rain;
      shader.vertexShader="varying vec2 valleyXZ;\n"+shader.vertexShader.replace(
        "#include <begin_vertex>","#include <begin_vertex>\n valleyXZ = position.xz;");
      shader.fragmentShader="varying vec2 valleyXZ; uniform sampler2D valleyShade; uniform float rain;\n"+
        shader.fragmentShader.replace("#include <map_fragment>",`#include <map_fragment>
        float shade = texture2D(valleyShade, valleyXZ / ${extent}. + .5).r;
        vec3 flecks = texture2D(map, vMapUv.yx * 9.41).rgb;
        diffuseColor.rgb *= mix(vec3(.71,.81,.61), vec3(.96,1.08,.91), shade)
            * shade * (.83 + .32 * flecks) * (1. - .21 * rain);`);
    };
  }

  // One mipmapped sheet shared by the whole valley. Build the alpha silhouettes
  // in memory so the same trees and shadows also work in offline exports.
  function atlas(){
    const random=kit.random(5858),n=256,w=n*3,rgba=new Uint8ClampedArray(w*w*4);
    let tile=0;
    function pixel(x,y,c,r=1,g=1,b=1){
      const k=4*((floor(tile/3)*n+y)*w+tile%3*n+x);
      rgba[k]=c*r;rgba[k+1]=c*g;rgba[k+2]=c*b;rgba[k+3]=255;
    }
    function leaf(x,y,a,l,h,c,r,g,b){
      const dx=cos(a),dy=sin(a),rx=abs(dx*l)+abs(dy*h),ry=abs(dy*l)+abs(dx*h);
      for(let j=max(3,floor(y-ry));j<min(253,y+ry);j++)for(let i=max(3,floor(x-rx));i<min(253,x+rx);i++){
        const s=((i-x)*dx+(j-y)*dy)/l,t=((j-y)*dx-(i-x)*dy)/h;
        if(s*s+abs(t)>1)continue;
        pixel(i,j,c*(abs(t)<.08?1.18:t>0?.78:1),r,g,b);
      }
    }
    // A dense centre, small gaps at the edge, and brighter new growth.
    for(const spray of [0,1,5,6]){
      tile=spray;
      for(let i=0;i<(tile===0?1220:470);i++){
        const a=random()*tau,d=random()**.59*(.88+.09*cos(7*a)+.06*sin(13*a));
        const x=128+111*d*cos(a),y=128+110*d*sin(a);
        const size=tile===0?5+random()*7:7+random()*14;
        leaf(x,y,a+random()*2-1,size,size*.41,(120+random()*137)*(.64+.49*y/n),
          tile>=5 ? .52 : 1,1,tile>=5 ? .36 : 1);
      }
      if(tile>=5)for(let k=0;k<23;k++){
        const x=52+random()*152,y=114+random()*94;
        for(let i=0;i<14;i++)leaf(x+random()*27-14,y+random()*26-13,random()*tau,6,5,
          200+random()*65,1,tile===5?.15:.52,tile===5?.39:.09);
      }
    }
    tile=2;
    for(let i=0;i<60;i++)for(const side of [-1,1]){
      const t=i/60,d=(.16+.81*sin(PI*t)**.68)*(94+random()*26),rise=17+random()*28;
      leaf(128+side*d/2,6+t*207+rise/2,Math.atan2(rise,side*d),Math.hypot(d,rise)*.53,4+random()*3,140+random()*104);
    }
    leaf(128,128,PI/2,125,6,235,1,.97,.59);
    tile=3;
    const streak=Array.from({length:n},()=>random()*39);
    for(let j=0;j<n;j++)for(let i=0;i<n;i++){
      pixel(i,j,118+streak[(i+floor(3*sin(j/27)+4))%n]+random()*49+29*sin(i*.27+j*.05),1,.8,.63);
    }
    tile=4;
    for(let i=0;i<130;i++){
      const a=PI*.5+random()*1.45-.725,l=45+random()*76;
      leaf(100+random()*56+l*cos(a),4+l*sin(a),a,l,2+random()*5,122+random()*128);
    }
    tile=7;
    for(let j=0;j<n;j++)for(let i=0;i<n;i++){
      const f=sin(i*PI/32)*.5+.5;
      const grain=92+random()*85+35*cos(j*.57+i*.1);
      pixel(i,j,grain,.82+.42*f,1-.16*f,.56);
    }
    tile=8;
    for(let j=5;j<252;j++){
      const d=(.14+.81*sin(j*PI/n)**.73)*(random()<.071?.48:.93+random()*.07);
      for(let i=0;i<n;i++)if(abs(i-128)<d*121)pixel(i,j,abs(i-128)<3?251:(i<128?145:190)+random()*56);
    }
    const map=new T.DataTexture(new Uint8Array(rgba.buffer),w,w);
    map.colorSpace=T.SRGBColorSpace;
    map.generateMipmaps=true;map.magFilter=T.LinearFilter;map.minFilter=T.LinearMipmapLinearFilter;
    map.needsUpdate=true;
    return map;
  }

  const map=atlas(),wind={value:.016},time={value:0};
  const leaf=new T.MeshLambertMaterial({map,vertexColors:true,side:T.DoubleSide,alphaTest:.32,emissive:0x101707});
  const depth=new T.MeshDepthMaterial({map,alphaTest:leaf.alphaTest,depthPacking:T.RGBADepthPacking,side:T.DoubleSide});
  leaf.onBeforeCompile=depth.onBeforeCompile=shader=>{
    shader.uniforms.seconds=time;
    shader.uniforms.wind=wind;
    shader.vertexShader="uniform float seconds, wind; attribute float flex;\n"+shader.vertexShader.replace(
      "#include <begin_vertex>",`#include <begin_vertex>
      float phase = seconds * 1.65 + dot(instanceMatrix[3].xz, vec2(.15, .12));
      transformed.xz += vec2(sin(phase + position.y * 2.0), .54 * cos(phase * 1.34 + position.x)) * flex * wind;`);
  };

  // A template has local metre coordinates. A whole stand shares its geometry
  // and a single draw call. Close and distant templates use the same roots.
  function template(kind,near){
    const xyz=[],rgb=[],uv=[],flex=[],indices=[];
    const random=kit.random(857),shade=new T.Color();
    function point(tile,x,y,z,u,v,tint,gain,bend=0){
      xyz.push(x,y,z);
      shade.set(tint).multiplyScalar(gain).toArray(rgb,rgb.length);
      uv.push((tile%3+.018+.964*u)/3,(floor(tile/3)+.018+.964*v)/3);
      flex.push(bend);
    }
    function join(){
      const i=flex.length-4;
      indices.push(i,i+1,i+2,i+1,i+3,i+2);
    }
    function branch(x,y,z,u,v,w,r,s,sides){
      for(let i=0;i<=sides;i++){
        const a=i/sides*tau,c=cos(a),d=sin(a);
        point(3,x+c*r,y,z+d*r,i/sides,0,0xfff1de,.7);
        point(3,u+c*s,v,w+d*s,i/sides,1,0xfff1de,.96);
        if(i)join();
      }
    }
    function spray(tile,x,y,z,a,width,length,rise,arch,tint,gain,steps=1,bend=.44){
      const dx=cos(a),dz=sin(a);
      for(let i=0;i<=steps;i++){
        const t=i/steps,h=y+rise*t+arch*4*t*(1-t);
        for(const side of [-1,1]){
          const d=side*width*.5;
          point(tile,x+dx*length*t+dz*d,h+.11*d*sin(3*a),z+dz*length*t-dx*d,
            (side+1)/2,t,tint,gain*(.64+.62*t),t*bend);
        }
        if(i)join();
      }
    }
    if(kind==="tree" && near){
      branch(0,-.32,0,-.18,3.54,.12,.37,.22,8);
      for(let i=0;i<10;i++){
        const t=i/9,a=i*2.4,r=.28+2.52*t;
        const x=cos(a)*r,z=sin(a)*r,y=9.32-3.54*t;
        const u=.42*x-.16,v=4.83-t*.45,w=z*.57+.12;
        branch(-.18,3.47,.12,u,v,w,.146,.097,5);
        branch(u,v-.03,w,x,y,z,.105,.039,4);
        for(let j=0;j<7;j++){
          const theta=a+2.4*j,l=2.8+1.5*random(),tilt=.02+j*.49;
          spray(j%3?0:1,x-.31*l*sin(tilt)*cos(theta),y-.34*l*cos(tilt),z-.31*l*sin(tilt)*sin(theta),
            theta,l*1.1,l*sin(tilt),l*cos(tilt),0,0x88aa52,(1.42-.58*t)*(.81+.37*random()));
        }
      }
    }else if(region && kind==="forest"){
      // Distant crowns are broad enough to merge into the valley canopy.
      // Use two upright silhouettes and one sunlit top per cluster.
      for(const a of [0,1.57])spray(0,-cos(a),1.4,-sin(a),a,14,2,10.6,0,0x71964d,1.35);
      spray(0,-6.5,7.3,0,0,14,13,1.2,0,0x9cad52,1.48);
    }else if(kind==="tree" || kind==="forest"){
      if(kind==="tree")branch(0,-.4,0,0,6,0,.33,.13,3);
      for(let i=0;i<4;i++){
        const a=i*2.4;
        spray(0,-1.23*cos(a),kind==="tree"?3:-.7,-1.23*sin(a),a,11.4,3.36,kind==="tree"?8.7:12.4,0,
          0x7d9e47,1.08+i*.08);
      }
      spray(0,-5,7.88,0,0,10.6,10.8,1,0,0x91ae54,1.31);
    }else if(kind==="palm"){
      const steps=near?5:1;
      for(let i=0;i<steps;i++){
        const a=i/steps,b=(i+1)/steps;
        branch(.67*a*(2-a),a*9.38-.36,0,.67*b*(2-b),b*9.38-.33,0,.22-.069*a,.22-.069*b,near?7:4);
      }
      const n=near?18:11;
      for(let i=0;i<n;i++){
        const age=i/n;
        spray(2,.67,9.02,0,i*2.4,1.62,1.12+2.64*sin(.1+age*2.66),3.05-5.8*age,
          .63+age*.74,age>.88?0xb6a251:0x95b351,1.41-.72*age,near?5:2,2);
      }
    }else if(kind==="garden"){
      for(let i=0;i<(near?11:4);i++){
        const a=i*2.4,t=i/11;
        spray(i===2 || i===5?5:i===8?6:1,-.28*cos(a),-.19,-.28*sin(a),a,1.78,.5+1.13*t,
          2.42-1.42*t,0,i===2 || i===5 || i===8?0xffefbf:0x7a9c42,1.04-.3*t);
      }
    }else if(kind==="heliconia"){
      // Swept leaves and paired red bracts are visible at walking height.
      for(let i=0;i<11;i++){
        const a=i*2.4,r=i/11;
        spray(8,0,-.08,0,a,.36,.33+.63*r,1.58-r,.22+.18*r,0x77ae45,1.2-.48*r,4,.72);
      }
      for(const s of [-1,1]){
        const x=s*.19,h=1.39+x;
        branch(0,-.08,0,x,h,0,.019,.012,4);
        for(let i=0;i<6;i++)spray(8,x,h-.14+i*.046,0,i*Math.PI+x,.106,
          .19-.018*i,.136,0,i>3?0xffbe28:0xff4821,1.82,2,.22);
      }
    }else if(kind==="verge"){
      for(let i=0;i<5;i++){
        const a=i*2.4;
        spray(4,.18*cos(a),-.13,.18*sin(a),a,1.52,.46,.74+.42*random(),0,
          i===0?0xd4b864:0xa8ba58,.98+random()*.42,1,.48);
      }
    }else if(kind==="bank"){
      for(let i=0;i<(near?13:6);i++){
        const a=i*2.4;
        spray(4,cos(a)*.47,-.25,sin(a)*.47,a,1.84,.65,1.04+random()*.93,0,0xa4b54a,.85+random()*.53,1,1.2);
        if(near && i%2) spray(8,0,-.14,0,a,.74,1.45,1.48-.08*i,.725,0x719643,1.22,4,1.35);
      }
    }
    const g=new T.BufferGeometry();
    for(const [name,values,stride] of [["position",xyz,3],["color",rgb,3],["uv",uv,2],["flex",flex,1]]){
      g.setAttribute(name,new T.Float32BufferAttribute(values,stride));
    }
    g.setIndex(indices);g.computeVertexNormals();
    return g;
  }

  // Keep the entire footprint clear, including the 1.66 m kerbs, unrendered
  // registered approaches, and doors sharing another household's building.
  const exclusions=new Map();
  function cell(x,z){return floor(x/24)*10000+floor(z/24);}
  function reserve(left,top,right,bottom,blocked){
    for(let a=left-15;a<=right+39;a+=24)for(let b=top-15;b<=bottom+39;b+=24){
      const id=cell(a,b);
      if(!exclusions.has(id))exclusions.set(id,[]);
      exclusions.get(id).push(blocked);
    }
  }
  function line(points,r){
    for(let i=1;i<points.length;i++){
      const [x,z]=points[i-1],[u,v]=points[i],dx=u-x,dz=v-z,l=dx*dx+dz*dz||1;
      reserve(min(x,u)-r,min(z,v)-r,max(x,u)+r,max(z,v)+r,(a,b,pad)=>{
        const t=max(0,min(1,((a-x)*dx+(b-z)*dz)/l));
        return (a-x-t*dx)**2+(b-z-t*dz)**2<(r+pad)**2;
      });
    }
  }
  for(const road of data.roads)line(road.points,road.width/2+(road.width>3?1.66:.2));
  for(const {x,z,yaw,width} of data.bridges){
    const dx=Math.sin(yaw),dz=Math.cos(yaw),half=26/abs(dz);
    line([[x-dx*half,z-dz*half],[x+dx*half,z+dz*half]],width/2+1.66);
  }
  for(const {x,z} of mounts)line([[x,z],[x,z]],2.5);
  for(const b of data.buildings){
    const xs=b.ring.map(p=>p[0]),zs=b.ring.map(p=>p[1]);
    const l=min(...xs),r=max(...xs),t=min(...zs),d=max(...zs);
    reserve(l,t,r,d,(x,z,pad)=>x>l-pad && x<r+pad && z>t-pad && z<d+pad);
    if(region && b.siteId==="HF-002"){
      // The public hospital scene includes a seated visitor court to the east.
      reserve(504,-851,562,-822,(x,z,pad)=>x>504-pad && x<562+pad && z> -851-pad && z< -822+pad);
    }
    b.ring.forEach(([x,z],i)=>{
      const [u,v]=b.ring[(i+1)%b.ring.length],n=Math.ceil(Math.hypot(u-x,v-z));
      for(let j=0;j<n;j++)shadeGround(x+(u-x)*j/n,z+(v-z)*j/n,2.4,.51);
    });
    for(const door of b.addresses){
      for(const p of [door.entrance,door.gate])if(p)line([p,p],1);
      if(door.path)line(door.path,.82);
    }
  }
  function clear(x,z,pad){
    if(region && max(abs(x),abs(z))+pad>half+region.halo)return false;
    if(abs(x)<49+pad && z> -53-pad && z<78+pad)return false;
    if(x> -502-pad && x< -414+pad && z> -206-pad && z< -128+pad)return false;
    const blockers=exclusions.get(cell(x,z));
    if(blockers)for(const test of blockers)if(test(x,z,pad))return false;
    return !surface.onPath(x,z,pad);
  }

  const shapes={},stands=[],batches=new Map(),placed=new Map(),beds=[];
  const model=new T.Object3D(),color=new T.Color();
  function instance(kind,x,z,h,random){
    if(kind==="garden"||kind==="heliconia")beds.push({x,z,radius:1.55*h});
    if(kind!=="forest")shadeGround(x,z,(kind==="tree"?5.9:kind==="palm"?3.2:1.9)*h,.54);
    const size=kind==="forest"?420:kind==="garden" || kind==="bank"?200:125;
    const a=floor(x/size),b=floor(z/size),key=kind+"/"+a+"/"+b;
    if(!batches.has(key))batches.set(key,{kind,x:(a+.5)*size,z:(b+.5)*size,matrices:[],colors:[]});
    model.position.set(x,ground(x,z),z);
    model.rotation.y=random()*tau;
    model.scale.set(h*(.84+.32*random()),h,h*(.84+.32*random()));
    model.updateMatrix();
    const tint=color.set([0xc3e6ba,0xe1e9b0,0xffeda4,0xb7e6ea,0xe9f9e3][floor(random()*5)])
      .multiplyScalar(.85+random()*.72);
    const batch=batches.get(key);
    model.matrix.toArray(batch.matrices,batch.matrices.length);
    tint.toArray(batch.colors,batch.colors.length);
  }
  function putTree(x,z,random){
    const palm=random()<.22,h=(palm?.72:.59)+random()*.66;
    if(sampleBank(x,z)<18 || !clear(x,z,max(1.38,h*2.39)))return;
    // Keep roots apart even where two different tile seeds meet.
    // At most one root per cell: its diagonal must be below the 3.6 m gap.
    const a=floor(x/2.5),b=floor(z/2.5);
    for(let i=a-2;i<=a+2;i++)for(let j=b-2;j<=b+2;j++){
      const p=placed.get(i*10000+j);
      if(p && (x-p.x)**2+(z-p.z)**2<13)return;
    }
    const p={x,z,radius:palm?.42:max(.39,h*.49)};
    placed.set(a*10000+b,p);
    if(max(abs(x),abs(z))<=half+1)trunks.push(p);
    if(palm)stats.palms++;
    else stats.trees++;
    instance(palm?"palm":"tree",x,z,h,random);
  }
  function shrub(x,z,random){
    if(sampleBank(x,z)<18 || !clear(x,z,1.1))return;
    instance("garden",x,z,.44+random()*.55,random);
    stats.gardens++;
  }

  // Parallel crop ridges. Each small plot follows the grade independently.
  const patches=new Map(),fieldMaterial=new T.MeshLambertMaterial({map,vertexColors:true,side:T.DoubleSide});
  let soilMaterial;
  // The optional bean kit supplies a 72 cm row with a 10.8 cm crest.
  // Continue that section over the field, sampling the actual terrain.
  function cultivate(){
    if(soilMaterial)return;
    const random=kit.random(532),bytes=new Uint8Array(128*128*4);
    for(let i=0;i<bytes.length;i+=4){
      const tone=random()<.04?68+random()*78:164+random()*91;
      bytes[i]=bytes[i+1]=bytes[i+2]=tone;bytes[i+3]=255;
    }
    const grit=new T.DataTexture(bytes,128,128);
    grit.wrapS=grit.wrapT=T.RepeatWrapping;
    grit.magFilter=T.LinearFilter;grit.minFilter=T.LinearMipmapLinearFilter;
    grit.generateMipmaps=true;grit.needsUpdate=true;
    soilMaterial=new T.MeshLambertMaterial({map:grit,vertexColors:true,side:T.DoubleSide});
    lastX=Infinity;
  }
  function plot(x,z,w,d,random){
    if(sampleBank(x,z)<24+Math.hypot(w,d)/2)return false;
    const angle=(random()-.5)*.49+(random()<.5?PI*.5:0),c=cos(angle),s=sin(angle);
    const tint=[0x839b49,0x699043,0xc3af59,0x8c693f,0x93aa4c][floor(random()*5)];
    const i=region?floor(x/250):0,j=region?floor(z/250):0,key=i*10000+j;
    if(!patches.has(key))patches.set(key,{x:(i+.5)*250,z:(j+.5)*250,plots:[]});
    patches.get(key).plots.push({x,z,w,d,c,s,tint});
    stats.fields++;
    return true;
  }
  function fieldGeometry(plots){
    const soil=[],colors=[],tex=[],faces=[];
    function furrows({x,z,w,d,c,s,close}){
      const seed=Math.imul(floor(x*11),728393)^Math.imul(floor(z*11),12431);
      const random=kit.random(seed),rows=Math.round(w/.72),steps=close?6:2;
      const run=Math.ceil(d/(close?.57:4)),base=soil.length/3,starts=[];
      const earth=[0x956746,0x895638,0x87593e,0x795335][seed&3];
      function point(a,h,b,tint,light){
        const k=soil.length/3;
        soil.push(a,h,b);
        color.set(tint).multiplyScalar(light).toArray(colors,colors.length);
        tex.push(a*.61,b*.61);
        return k;
      }
      for(let i=0;i<=rows*steps;i++){
        const u=(i/(rows*steps)-.5)*w,crest=sin(PI*(i%steps)/steps)**1.5;
        for(let j=0;j<=run;j++){
          const v=(j/run-.5)*d,a=x+u*c+v*s,b=z+v*c-u*s;
          const edge=!j||j===run||!i||i===rows*steps;
          const h=ground(a,b)+(edge?-.036:.006+crest*(.092+.015*random()));
          const k=point(a,h,b,earth,.53+.54*crest+random()*.2);
          if(i&&j)faces.push(k-run-2,k,k-1,k-run-2,k-run-1,k);
          if(close&&i%steps===steps/2&&j>1&&j<run-1)starts.push(k);
        }
      }
      // Stagger the new growth, leaving some rows to show damp soil.
      // Each rosette shares its root vertex with the crest beneath it.
      for(const k of starts){
        const row=floor((k-base)/((run+1)*steps));
        if((row+(seed&3))%5===1||random()<.16)continue;
        const a=soil[3*k],h=soil[3*k+1],b=soil[3*k+2],size=.12+random()*.11;
        const tint=[0x74a13c,0x5c8c42,0x889f43][row%3],angle=random()*tau;
        for(let n=0;n<5;n++){
          const dir=angle+n*2.4,r=size*(.43+.15*n),u=cos(dir)*r,v=sin(dir)*r;
          const y=h+size*(.84-n*.09);
          const l=point(a+.55*u+.32*v,y,b+.55*v-.32*u,tint,.84);
          const m=point(a+.52*u,y+.18*size,b+.52*v,tint,1.21);
          const q=point(a+.55*u-.32*v,y,b+.55*v+.32*u,tint,.68);
          const tip=point(a+u,y+.04*size,b+v,tint,1.34);
          faces.push(k,l,m,k,m,q,l,tip,m,m,tip,q);
        }
      }
    }
    for(const plot of plots){
      const {x,z,w,d,c,s,tint}=plot;
      if(soilMaterial&&w<=32){furrows(plot);continue}
      color.set(tint);
      const rows=Math.ceil(w/(w>32?3.8:1.53)),segments=Math.ceil(d/(d>32?10:6));
      for(let i=0;i<=rows*2;i++)for(let j=0;j<=segments;j++){
        const u=i/(2*rows),v=j/segments;
        const a=x+(u-.5)*w*c+(v-.5)*d*s,b=z+(v-.5)*d*c-(u-.5)*w*s;
        const k=soil.length/3,bright=i%2?1.85:.7;
        soil.push(a,ground(a,b)+.025+(i%2?.28:0),b);
        colors.push(color.r*bright,color.g*bright,color.b*bright);
        tex.push((1.02+.96*u)/3,(2.02+.96*v)/3);
        if(i && j)faces.push(k-segments-2,k-1,k,k-segments-2,k,k-segments-1);
      }
    }
    const g=new T.BufferGeometry();
    g.setAttribute("position",new T.Float32BufferAttribute(soil,3));
    g.setAttribute("color",new T.Float32BufferAttribute(colors,3));
    g.setAttribute("uv",new T.Float32BufferAttribute(tex,2));
    g.setIndex(faces);g.computeVertexNormals();
    return g;
  }
  for(const tile of tiles){
    const {x,z,size}=tile,random=kit.random(Math.imul(x*2,73856093)^Math.imul(z*2,19349663));
    const sites=[];
    for(let i=0;i<17 && sites.length<4;i++){
      const a=x+(random()-.5)*(size-30),b=z+(random()-.5)*(size-30);
      if(!clear(a,b,13) || sites.some(([u,v])=>(u-a)**2+(v-b)**2<27**2))continue;
      if(plot(a,b,13+random()*3,15+random()*4,random))sites.push([a,b]);
    }
    for(let i=0;i<170;i++){
      const a=x+size*(random()-.5),b=z+size*(random()-.5);
      if(sites.some(([u,v])=>(u-a)**2+(v-b)**2<13**2))continue;
      const grove=sin(a/31+cos(b/14))+cos(b/29+sin(a/16));
      if(grove>-.53 || random()<.24)putTree(a,b,random);
    }
    for(const house of tile.buildings){
      const [u,v]=house.entrance;
      for(let i=0;i<5;i++){
        const angle=tau*random(),r=3+random()*11;
        const a=u+cos(angle)*r,b=v+sin(angle)*r;
        shrub(a,b,random);
      }
    }
  }

  // Seed the verge separately from the town gardens. Scatter small clumps
  // beyond each sidewalk, with breaks where other streets and paths cross.
  const verge=kit.random(19487),flowers=kit.random(1726);
  for(const {points,width,kind} of data.roads){
    if(width<=3 || (kind!=="street" && kind!=="alignment"))continue;
    for(let i=1;i<points.length;i++){
      const [x,z]=points[i-1],[u,v]=points[i],length=Math.hypot(u-x,v-z);
      const dx=(u-x)/length,dz=(v-z)/length;
      for(const side of [-1,1])for(let t=verge()*3;t<length;t+=2+verge()*5){
        const edge=width/2+2.42+verge()*1.7;
        for(let j=0;j<5;j++){
          const d=side*(edge+verge()*.7),s=t+verge()*2;
          const a=x+s*dx+d*dz,b=z+s*dz-d*dx;
          if(sampleBank(a,b)>23 && clear(a,b,.72))instance("verge",a,b,.22+verge()*.35,verge);
        }
        if(region && flowers()<.22)for(let j=0;j<3;j++){
          const d=side*(width/2+3.46+flowers()*.75),s=t+j*.7;
          const a=x+s*dx+d*dz,b=z+s*dz-d*dx;
          if(sampleBank(a,b)>23 && clear(a,b,1.43))instance("heliconia",a,b,.59+flowers()*.49,flowers);
        }
      }
    }
  }
  const random=kit.random(95248);
  // Alternate sunlit openings with deep clumps of reeds and broad leaves.
  for(let i=1;i<data.river.length;i++){
    const [x,z]=data.river[i-1],[u,v]=data.river[i],l=Math.hypot(u-x,v-z);
    const dx=(u-x)/l,dz=(v-z)/l;
    for(const side of [-1,1])for(let t=0;t<l;t+=1.24){
      const r=side*(15+random()*6),a=x+dx*t+dz*r,b=z+dz*t-dx*r;
      if(sampleBank(a,b)>14.2 && clear(a,b,1.5) && sin(.12*a)+.7*cos(.41*a)+random()>.11){
        instance("bank",a,b,.63+random()*.93,random);
      }
      putTree(x+dx*t+dz*side*(21+random()*13),z+dz*t-dx*side*(21+random()*13),random);
    }
  }
  // The regional survey replaces the old scenic fringe with actual yards.
  if(!region)for(let x=-1440;x<1440;x+=80)for(let z=-1440;z<1440;z+=80){
    const r=max(abs(x),abs(z));
    if(r<600)continue;
    if(r>=720 && r<1200 && sin(x/196)+cos(z/137)+random()>.94){
      plot(x,z,54,49,random);
      continue;
    }
    for(let i=0;i<21;i++){
      const a=x+random()*80-40,b=z+random()*80-40;
      if(max(abs(a),abs(b))<615 || sampleBank(a,b)<23 || !clear(a,b,2))continue;
      if(sin(a/51)+cos(b/73)+sin((a+b)/42)<-.6 && random()>.24)continue;
      instance("forest",a,b,.82+random()*.94,random);
      stats.hinterland++;
    }
  }
  if(valley)shadeValley(valley.material);
  const horizons=new Map();
  for(const stand of batches.values()){
    const {kind,x,z}=stand;
    shapes[kind]??={far:template(kind,false),near:template(kind,true)};
    stand.matrices=Float32Array.from(stand.matrices);
    stand.colors=Float32Array.from(stand.colors);
    if(region && (kind==="tree" || kind==="palm")){
      const key=floor(x/500)*1000+floor(z/500);
      if(!horizons.has(key))horizons.set(key,{parts:[]});
      const horizon=horizons.get(key);
      horizon.parts.push(stand);
      stand.horizon=horizon;
    }
    stands.push(stand);
  }
  if(region)shapes.forest={far:template("forest",false)};
  function grow(kind,count){
    const mesh=new T.InstancedMesh(shapes[kind].far,leaf,count);
    mesh.name=kind;
    mesh.customDepthMaterial=depth;
    mesh.receiveShadow=kind!=="forest";
    mesh.instanceColor=new T.InstancedBufferAttribute(new Float32Array(count*3),3);
    group.add(mesh);
    return mesh;
  }
  function bounds(mesh){
    mesh.computeBoundingSphere();
    mesh.boundingSphere.radius+=5;
  }
  function release(stand){
    group.remove(stand.mesh);
    stand.mesh.dispose();
    stand.mesh=null;
  }
  // Regroup the distant tree line in larger cells, only when a nearby cell
  // crosses a level boundary. Use alternate trees as canopy clusters.
  function distant(horizon){
    if(horizon.mesh)release(horizon);
    horizon.dirty=false;
    let count=0;
    for(const p of horizon.parts)if(p.distant)count+=Math.ceil(p.colors.length/6);
    if(!count)return;
    const mesh=horizon.mesh=grow("forest",count);
    let at=0;
    for(const p of horizon.parts)if(p.distant){
      for(let i=0;i<p.colors.length/3;i+=2){
        mesh.instanceMatrix.array.set(p.matrices.subarray(i*16,i*16+16),at*16);
        mesh.instanceColor.array.set(p.colors.subarray(i*3,i*3+3),at*3);
        at++;
      }
    }
    bounds(mesh);
  }
  let lastX=Infinity,lastZ=Infinity,lastHeight=Infinity;
  function update(x,z,height,t,wet){
    time.value=t;
    rain.value=wet?1:0;
    wind.value=wet?.046:.015;
    if(region && Math.hypot(x-lastX,z-lastZ,height-lastHeight)<10)return;
    lastX=x;lastZ=z;lastHeight=height;
    for(const patch of patches.values()){
      const range=Math.hypot(patch.x-x,patch.z-z);
      if(region && range>615){
        if(patch.mesh){
          group.remove(patch.mesh);patch.mesh.geometry.dispose();patch.mesh=null;
        }
        continue;
      }
      let dirty=patch.mesh&&soilMaterial&&patch.mesh.material!==soilMaterial;
      if(soilMaterial)for(const p of patch.plots){
        const close=Math.hypot(p.x-x,p.z-z,height)<(p.close?64:48);
        if(close!==!!p.close){p.close=close;dirty=true}
      }
      if(dirty&&patch.mesh){
        patch.mesh.geometry.dispose();
        patch.mesh.geometry=fieldGeometry(patch.plots);
        patch.mesh.material=soilMaterial;
      }else if(!patch.mesh){
        patch.mesh=new T.Mesh(fieldGeometry(patch.plots),soilMaterial??fieldMaterial);
        patch.mesh.name="Vegetable plots";patch.mesh.receiveShadow=true;
        group.add(patch.mesh);
      }
    }
    for(const stand of stands){
      const {x:a,z:b,kind}=stand;
      const distance=Math.hypot(a-x,b-z,height);
      const near=distance<(region?169:191) && kind!=="forest";
      const visible=kind==="forest"?distance<1800:kind==="verge" || kind==="heliconia"?distance<178:
        kind==="bank" || kind==="garden"?distance<450:region?Math.hypot(a-x,b-z)<542:distance<965;
      if(stand.horizon){
        const far=!visible && distance<1400;
        if(far!==stand.distant){stand.distant=far;stand.horizon.dirty=true;}
      }
      if(region && !visible){
        if(stand.mesh)release(stand);
        continue;
      }
      if(!stand.mesh){
        stand.mesh=grow(kind,stand.colors.length/3);
        stand.mesh.instanceMatrix.array.set(stand.matrices);
        stand.mesh.instanceColor.array.set(stand.colors);
        bounds(stand.mesh);
      }
      const mesh=stand.mesh;
      mesh.visible=visible;
      mesh.geometry=near?shapes[kind].near:shapes[kind].far;
      mesh.castShadow=near;
    }
    for(const horizon of horizons.values())if(horizon.dirty)distant(horizon);
  }
  update(0,0,350,0,false);
  // Optional planting kits run once before the first render. Share the same
  // exclusion index, terrain triangles, soil shading and cultivated patches.
  function* plots(){
    for(const patch of patches.values())yield* patch.plots;
  }
  return {group,update,trunks,stats,planting:{clear,ground,shadeGround,plots,beds,cultivate}};
};
