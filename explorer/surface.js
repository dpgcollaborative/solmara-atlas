// Marindi is in metres, +X east, +Z south. The relief grid is relative to
// MK-001. The channel cross-section and street finishes are illustrative.
globalThis.explorerSurface = function(T, data) {
  const group = new T.Group(), kit = MarindiKit(T), rand = kit.random(3048);
  const {smoothstep,clamp,lerp} = T.MathUtils;
  const {terrain,bridges,river} = data;
  const {cols,rows,step,heights} = terrain;
  function elevation(x,z) {
    const u=clamp((x-terrain.x)/step,0,cols-1), v=clamp((z-terrain.z)/step,0,rows-1);
    const i=Math.min(cols-2,Math.floor(u)), j=Math.min(rows-2,Math.floor(v));
    const k=j*cols+i;
    const h=lerp(lerp(heights[k],heights[k+1],u-i),
      lerp(heights[k+cols],heights[k+cols+1],u-i),v-j);
    const r=Math.max(Math.abs(x),Math.abs(z));
    if(r<=75)return 0;
    const hills=smoothstep(r,600,1300)*(19+10*Math.sin(x/79)+13*Math.cos(z/115));
    return h*smoothstep(r,75,136)+hills;
  }

  function segment([x,z],[u,v]) {
    const length=Math.hypot(u-x,v-z);
    return {x,z,length,dx:(u-x)/length,dz:(v-z)/length};
  }
  function distance(x,z,line) {
    const a=x-line.x,b=z-line.z;
    const t=clamp(a*line.dx+b*line.dz,0,line.length);
    return (a-t*line.dx)**2+(b-t*line.dz)**2;
  }
  // The mapped reach runs east to west. Continue beyond the play boundary
  // so the channel does not end at the edge of town.
  const path=river.slice().sort((a,b)=>a[0]-b[0]);
  path.unshift([-2500,path[0][1]]);
  path.push([2500,path.at(-1)[1]]);
  const channel=path.slice(1).map((p,i)=>segment(path[i],p));
  function sampleBank(x,z) {
    let d=Infinity;
    for(const line of channel)d=Math.min(d,distance(x,z,line));
    return Math.sqrt(d);
  }
  function riverZ(x) {
    const line=channel.find(s=>x<=s.x+s.dx*s.length) ?? channel.at(-1);
    return line.z+line.dz*(x-line.x)/line.dx;
  }
  const spans=bridges.map(({x,z,yaw,width})=>{
    const dx=Math.sin(yaw), dz=Math.cos(yaw);
    return {x,z,dx,dz,edge:width/2+1.5,half:26/Math.abs(dz)};
  });
  const radius=14;
  function onDeck(x,z,extension=0) {
    return spans.some(b=>Math.abs((x-b.x)*b.dz-(z-b.z)*b.dx)<b.edge+.15 &&
      Math.abs((x-b.x)*b.dx+(z-b.z)*b.dz)<=b.half+extension);
  }
  const water=(x,z)=>sampleBank(x,z)<radius && !onDeck(x,z);
  const level=x=>elevation(clamp(x,-600,600),riverZ(x))-3.2;
  function bank(x,z,d) {
    if(d>=23)return elevation(x,z);
    return lerp(level(x)+.16*(d-radius),elevation(x,z),smoothstep(d,radius,23));
  }
  const ground=(x,z)=>onDeck(x,z)?elevation(x,z):bank(x,z,sampleBank(x,z));

  // Generate tileable grain at several scales. The same speckled aggregate
  // breaks up the paint, wheel tracks and patched pavement at walking height.
  function texture(size,pixel,normal=false) {
    const bytes=new Uint8ClampedArray(size*size*4);
    const noise=new Float32Array(size*size);
    for(let i=0;i<noise.length;i++)noise[i]=rand()-.5;
    function field(x,z,scale) {
      x/=scale;z/=scale;
      const i=Math.floor(x),j=Math.floor(z),n=size/scale;
      const a=i,b=(i+1)%n,c=j*n,d=((j+1)%n)*n;
      return lerp(lerp(noise[c+a],noise[c+b],x-i),lerp(noise[d+a],noise[d+b],x-i),z-j);
    }
    for(let z=0;z<size;z++)for(let x=0;x<size;x++){
      const i=z*size+x;
      const grain=54*noise[i]+26*field(x,z,4)+18*field(x,z,16)+21*field(x,z,64);
      const [r,g,b]=pixel(x/size,z/size,grain,noise[i],field);
      bytes.set([r,g,b,255],i*4);
    }
    const map=new T.DataTexture(new Uint8Array(bytes.buffer),size,size);
    map.wrapS=map.wrapT=T.RepeatWrapping;
    map.generateMipmaps=true;
    map.magFilter=T.LinearFilter;
    map.minFilter=T.LinearMipmapLinearFilter;
    map.anisotropy=4;
    if(!normal)map.colorSpace=T.SRGBColorSpace;
    map.needsUpdate=true;
    return map;
  }
  const aggregate=texture(256,(u,v,n)=>[208+n,205+n,197+n]);
  // The garden floor mixes sun-dried soil and denser grass. Warp its UVs
  // in world space so the grain doesn't line up across neighbouring lots.
  const soil=texture(512,(u,v,n,s,field)=>{
    const x=u*512,z=v*512;
    const moss=field(x,z,128)+field(x,z,32)*.68+field(x,z,8)*.32;
    const light=203+n*1.12;
    return [light-55*moss,light+3-8*moss,light-12-47*moss];
  });
  function asphalt(marked) {
    const map=texture(512,(u,v,n,s)=>{
      const x=Math.abs(u-.5), edge=.5-x;
      const tracks=Math.cos((u-.25)*Math.PI*8);
      let value=87+n*.78+tracks*4-37*(1-smoothstep(edge,0,.063));
      const paint=marked && ((x<.009 && v>.1 && v<.51) || Math.abs(edge-.042)<.006);
      if(paint && s>-.45)value+=126+n;
      else if(edge<.017)value+=16;
      return [value+1,value,value+(paint?-15:1)];
    });
    const {width,height,data}=map.image;
    // Fine seams and the occasional dry leaf collecting against a kerb.
    for(let i=0;i<14;i++){
      let x=60+rand()*(width-120),y=60+rand()*(height-120),angle=rand()*6.28;
      const length=16+rand()*74;
      for(let j=0;j<length;j++){
        angle+=(rand()-.5)*1.5;
        x+=Math.sin(angle);y+=Math.cos(angle);
        if(x<1 || x>=width-1 || y<1 || y>=height-1)break;
        const k=(Math.floor(y)*width+Math.floor(x))*4;
        for(let l=0;l<3;l++)data[k+l]*=.58;
      }
    }
    for(let i=0;i<38;i++){
      const edge=7+Math.floor(rand()**2*26);
      const x=rand()<.5?edge:width-edge,y=4+Math.floor(rand()*(height-8));
      const tilt=rand()-.5;
      for(let j=-2;j<=2;j++){
        const k=((y+j)*width+x+Math.round(j*tilt))*4;
        data.set([164,110,56],k);
        if(Math.abs(j)<2)data.set([192,145,73],k+4);
      }
    }
    return map;
  }
  const concrete=texture(256,(u,v,n)=>{
    const joint=(v<.009 || Math.abs(u-.127)<.006);
    const gray=(u<.127?197:174)+n-(joint?70:0);
    return [gray+11,gray,gray-16];
  });
  const ripples=texture(256,(u,v,n)=>{
    const a=u*Math.PI*2,b=v*Math.PI*2;
    const dx=23*Math.sin(a*7+b*2+Math.cos(b*5))+n*.56;
    const dz=36*Math.cos(b*20+2*Math.sin(a*4+b*3))+14*Math.sin(b*42+a*9)+n*.7;
    return [128+dx,128+dz,245];
  },true);
  const current=texture(256,(u,v,n)=>{
    const swell=Math.sin(Math.PI*2*(v*9+u*2)+Math.cos(u*Math.PI*10));
    const crest=Math.sin(Math.PI*2*(v*28-u*3)+swell*3);
    const light=218+swell*12+crest*19+n*.57;
    return [light+4,light,light-3];
  });

  function mesh(name,positions,indices,uv,colors,material,shadow=false) {
    if(!positions.length)return;
    const g=new T.BufferGeometry();
    g.setAttribute("position",new T.Float32BufferAttribute(positions,3));
    g.setAttribute("uv",new T.Float32BufferAttribute(uv,2));
    if(colors)g.setAttribute("color",new T.Float32BufferAttribute(colors,3));
    g.setIndex(indices);
    g.computeVertexNormals();
    const m=new T.Mesh(g,material);
    m.name=name;
    m.receiveShadow=true;
    m.castShadow=shadow;
    group.add(m);
  }
  // Keep the grid dense just at the banks. Each column follows the bend so
  // the gently sloping shallows meet the water continuously.
  const xs=path.map(p=>p[0]);
  for(let x=-640;x<=640;x+=8)xs.push(x);
  for(let x=700;x<2500;x+=65)xs.push(-x,x);
  const columns=[...new Set(xs)].sort((a,b)=>a-b);
  function landscape(wet) {
    const positions=[],indices=[],uv=[],colors=[], offsets=[];
    const edge=wet?20:24;
    for(let z=-edge;z<=edge;z+=2)offsets.push(z);
    if(!wet){
      for(let z=32;z<=1024;z+=8){
        offsets.push(-z);
        if(z<=408)offsets.push(z);
      }
      for(let z=64;z<=2400;z+=64)offsets.push(-1024-z,408+z);
      offsets.sort((a,b)=>a-b);
    }
    const count=offsets.length;
    const meadow=new T.Color("#779843"), clay=new T.Color("#d0b889");
    const forest=new T.Color("#507643"), shingle=new T.Color("#8c8466");
    const pool=new T.Color("#326e6a"), shallows=new T.Color("#98aa83");
    const color=new T.Color();
    for(let i=0;i<columns.length;i++){
      const x=columns[i],center=riverZ(x);
      for(let j=0;j<count;j++){
        const z=center+offsets[j],d=sampleBank(x,z),k=i*count+j;
        if(wet){
          positions.push(x,level(x),z);
          uv.push(x/9+.14*Math.sin(z/3),z/7+.18*Math.cos(x/5)+.07*Math.sin(z/2+x/3));
          const shoal=2.3*Math.sin(x/11+z/7)+1.85*Math.cos(x/6-z/5);
          color.copy(pool).lerp(shallows,smoothstep(d+shoal,4,16));
        }else{
          // Leave room for MarindiSquare's cobbles and its perimeter street.
          positions.push(x,bank(x,z,d)-.075*smoothstep(d,radius,23),z);
          uv.push((x*.84+z*.52+2.6*Math.sin(z/9))/18,(z*.84-x*.52+3*Math.sin(x/13))/18);
          const grass=clamp(.39+.28*Math.sin(x/23+z/19+Math.cos(x/11))+
            .18*Math.cos(z/9+Math.sin(x/30))+rand()*.42,0,1);
          color.copy(clay).lerp(meadow,grass)
            .lerp(forest,smoothstep(Math.max(Math.abs(x),Math.abs(z)),465,740))
            .lerp(shingle,1-smoothstep(d,14,20));
        }
        color.multiplyScalar(.88+.21*rand()).toArray(colors,k*3);
        if(i && j)indices.push(k-count-1,k-count,k,k-count-1,k,k-1);
      }
    }
    const material=wet?new T.MeshPhongMaterial({vertexColors:true,map:current,normalMap:ripples,
      specular:0xedeadf,shininess:47,normalScale:new T.Vector2(.68,.72)}):
      new T.MeshStandardMaterial({vertexColors:true,map:soil,roughness:.98});
    mesh(wet?"Marindi River":"Marindi valley",positions,indices,uv,colors,material);
  }
  landscape(false);
  landscape(true);

  // One strip batch per finish. Orient the cross-section with the road and
  // follow the local grade on both sides, including across a split at a bridge.
  function batch(name,map,color=0xffffff,opacity=1) {
    const positions=[],indices=[],uv=[];
    function strip(a,b,c,d,from,to){
      const start=positions.length/3;
      positions.push(...a,...b,...c,...d);
      uv.push(0,from,1,from,0,to,1,to);
      indices.push(start,start+2,start+1,start+1,start+2,start+3);
    }
    function finish(){
      mesh(name,positions,indices,uv,null,new T.MeshStandardMaterial({
        map,color,side:T.DoubleSide,roughness:.92,bumpMap:map,bumpScale:.012,
        transparent:opacity<1,opacity
      }));
    }
    return {strip,finish};
  }
  // Keep the address walks, road joins and planting queries local.
  function cells(){
    const map=new Map();
    function each(left,top,right,bottom,fn){
      for(let i=Math.floor(left/32);i<=Math.floor(right/32);i++)
        for(let j=Math.floor(top/32);j<=Math.floor(bottom/32);j++)
          if(fn(i*1000+j))return true;
      return false;
    }
    return {
      add(item){
        each(item.left,item.top,item.right,item.bottom,key=>{
          if(!map.has(key))map.set(key,[]);
          map.get(key).push(item);
        });
      },
      some(x,z,u,v,fn){return each(x,z,u,v,key=>map.get(key)?.some(fn));}
    };
  }
  const lines=[],network=cells();
  function streets() {
    const highway=batch("Regional roads",asphalt(true)), lanes=batch("Lanes",asphalt(false));
    const trail=batch("Footpaths",aggregate,0xd7b986), sidewalk=batch("Paving",concrete);
    const curb=batch("Kerbs",aggregate,0xb5ab96);
    for(const road of data.roads){
      const {points,width,kind,name}=road;
      // Short routing connectors sit inside the paved streets. Drawing them
      // again can place two overlapping kerbs across the same junction.
      if(kind==="street_link")continue;
      for(let i=1;i<points.length;i++){
        const [x,z]=points[i-1],[u,v]=points[i];
        const s={...segment(points[i-1],points[i]),width,kind,name,
          left:Math.min(x,u),right:Math.max(x,u),top:Math.min(z,v),bottom:Math.max(z,v)};
        if(s.length>.01){lines.push(s);network.add(s);}
      }
    }
    const market=(x,z,margin)=>Math.abs(x)<41+margin && z>-45-margin && z<69+margin;
    // Both halves of a bend share the angle bisector as their end cut.
    // Trimming in proportion to the lateral offset also joins the outer kerbs.
    function mitre(line,s){
      const {x,z,dx,dz}=line;
      const px=x+s*dx,pz=z+s*dz;
      let cut=null;
      network.some(px-.01,pz-.01,px+.01,pz+.01,l=>{
        if(l===line || l.name!==line.name)return false;
        const dot=dx*l.dx+dz*l.dz;
        if(Math.abs(dot)<.85)return false;
        const a=px-l.x,b=pz-l.z;
        if(a*a+b*b<.0001 || (a-l.dx*l.length)**2+(b-l.dz*l.length)**2<.0001){
          cut=(dx*l.dz-dz*l.dx)*Math.sign(dot)/(1+Math.abs(dot));
          return true;
        }
      });
      return cut;
    }
    for(const line of lines){
      const {x,z,dx,dz,length,width,kind,name}=line;
      const street=width>3, main=kind==="alignment", r=width/2;
      const batch=main?highway:street?lanes:trail;
      const steps=Math.ceil(length/(street?2.5:5));
      const offset=main ? .022 : street ? .009 : 0;
      const start=mitre(line,0),end=mitre(line,length);
      const point=(s,v,h)=>{
        // Extend unmatched ends just past their Atlas nodes.
        if(s===0)s+=start===null ? -.24 : v*start;
        else if(s===length)s+=end===null ? .24 : v*end;
        const u=x+dx*s+dz*v,w=z+dz*s-dx*v;
        return [u,elevation(u,w)+h,w];
      };
      // Break the raised kerb at each crossing, driveway or intersecting path.
      const phase=x*dx+z*dz;
      for(let i=0;i<steps;i++){
        const a=i*length/steps,b=i===steps-1?length:(i+1)*length/steps,m=(a+b)/2;
        const u=x+dx*m,v=z+dz*m;
        if(market(u,v,0) || (!street && sampleBank(u,v)<23))continue;
        batch.strip(point(a,-r,offset),point(a,r,offset),point(b,-r,offset),
          point(b,r,offset),(phase+a)/8,(phase+b)/8);
        if(!street || kind==="approach" || market(u,v,7))continue;
        // Lanes below the deck are not junctions. Keep each paving slab
        // that overlaps the bridge, including the slab straddling either end.
        const deck=main && onDeck(u,v,(b-a)/2);
        for(const side of [-1,1]){
          const [px,,pz]=point(m,side*(r+.76),0);
          if(!deck && network.some(px-6,pz-6,px+6,pz+6,l=>l.name!==name && l.length>1 &&
              distance(px,pz,l)<(l.width/2+1.35)**2))continue;
          const inner=side*(r-.04),outer=side*(r+1.66);
          const p=point(a,inner,.175),q=point(a,outer,.175);
          const t=point(b,inner,.175),w=point(b,outer,.175);
          sidewalk.strip(p,q,t,w,(phase+a)/1.62,(phase+b)/1.62);
          curb.strip(point(a,inner,-.09),p,point(b,inner,-.09),t,a,b);
          curb.strip(q,point(a,outer,-.09),w,point(b,outer,-.09),a,b);
        }
      }
    }
    for(const parts of [highway,lanes,trail,sidewalk,curb])parts.finish();
  }
  streets();

  // Connect the modelled gates to the transport network. A street link in
  // the Atlas ends at a vehicle stop, sometimes well short of the veranda.
  const paths=cells();
  function onPath(x,z,margin=0){
    return paths.some(x-margin,z-margin,x+margin,z+margin,p=>distance(x,z,p)<(p.radius+margin)**2);
  }
  function gardens(){
    const walks=batch("Garden paths",texture(256,(u,v,n)=>{
      const joint=Math.abs((v*4)%1-.5)<.013 || Math.abs((u+.5*Math.floor(4*v))%1-.5)<.008;
      const worn=joint ? 41 : 0;
      return [198+n-worn,169+n-worn,133+n-worn];
    }),0xffffff,.91);
    const dirt=batch("Gravel shoulders",aggregate,0xd1ae83,.78);
    const steps=new T.Group();
    const buildings=cells();
    const plots=(data.buildings||[]).map(b=>{
      const xs=b.ring.map(p=>p[0]),zs=b.ring.map(p=>p[1]);
      const plot={b,left:Math.min(...xs),right:Math.max(...xs),top:Math.min(...zs),bottom:Math.max(...zs)};
      buildings.add(plot);
      return plot;
    });
    function near(point,s){
      const t=clamp((point[0]-s.x)*s.dx+(point[1]-s.z)*s.dz,0,s.length);
      return [s.x+t*s.dx,s.z+t*s.dz];
    }
    // Clip each intervening footprint edge against the path's swept width.
    function blocked(p,owner){
      return buildings.some(p.left,p.top,p.right,p.bottom,q=>{
        if(q.b===owner || p.right<q.left || p.left>q.right || p.top>q.bottom || p.bottom<q.top)return false;
        const ring=q.b.ring;
        for(let i=0;i<ring.length;i++){
          const [a,b]=ring[i],[c,d]=ring[(i+1)%ring.length];
          const u=(a-p.x)*p.dx+(b-p.z)*p.dz,v=(c-a)*p.dx+(d-b)*p.dz;
          const w=(a-p.x)*p.dz-(b-p.z)*p.dx,h=(c-a)*p.dz-(d-b)*p.dx;
          const t0=-u/(v||1e-9),t1=(p.length-u)/(v||1e-9);
          const s0=(-p.radius-w)/(h||1e-9),s1=(p.radius-w)/(h||1e-9);
          if(Math.max(0,Math.min(t0,t1),Math.min(s0,s1))<=
             Math.min(1,Math.max(t0,t1),Math.max(s0,s1)))return true;
        }
      });
    }
    function route(a,b,radius){
      return {...segment(a,b),radius,left:Math.min(a[0],b[0])-radius,right:Math.max(a[0],b[0])+radius,
        top:Math.min(a[1],b[1])-radius,bottom:Math.max(a[1],b[1])+radius};
    }
    function draw(p,marked){
      const {x,z,dx,dz,length,radius}=p;
      const at=(s,v,h)=>{
        const u=x+s*dx+v*dz,w=z+s*dz-v*dx;
        return [u,ground(u,w)+h,w];
      };
      const n=Math.ceil(length/(marked?1.5:5));
      let r=radius+.21;
      for(let j=0;j<n;j++){
        const a=j*length/n,b=(j+1)*length/n,next=radius+.09+rand()*.32;
        dirt.strip(at(a,-r,-.048),at(a,r,-.048),at(b,-next,-.048),at(b,next,-.048),a/3,b/3);
        r=next;
        if(marked)walks.strip(at(a,-radius,-.022),at(a,radius,-.022),
          at(b,-radius,-.022),at(b,radius,-.022),a/2.5,b/2.5);
      }
      paths.add(p);
    }
    // The address register's walk and the vehicle stop are separate routes.
    // Leave the market model and the cut riverbed clear of walking strips.
    // Many households share the same last stretch, often in reverse.
    const drawn=new Set();
    function registered(b,points){
      for(let i=1;i<points.length;i++){
        const key=[points[i-1],points[i]].sort().join("/");
        if(drawn.has(key))continue;
        const p=route(points[i-1],points[i],.53);
        if(p.length<.05 || blocked(p,b))continue;
        const clear=s=>{
          const x=p.x+p.dx*s,z=p.z+p.dz*s;
          return (Math.abs(x)>46 || z< -50 || z>74) && sampleBank(x,z)>22;
        };
        let safe=clear(p.length);
        for(let s=0;safe && s<p.length;s+=3)safe=clear(s);
        if(safe){
          drawn.add(key);
          draw(p,false);
        }
      }
    }
    // Widen the ends of approach roads into rough, rounded stopping bays.
    for(const s of lines.filter(l=>l.kind==="approach" && l.width>3)){
      const r=s.width*.72;
      const p=route([s.x-r*s.dx,s.z-r*s.dz],[s.x+4*s.dx,s.z+4*s.dz],r);
      const edge=(t,side)=>{
        const v=side*(r+.18*rand())*Math.sqrt(1-t*t);
        const x=s.x+t*r*s.dx+v*s.dz,z=s.z+t*r*s.dz-v*s.dx;
        return [x,ground(x,z)-.028,z];
      };
      let a=edge(-1,-1),b=edge(-1,1);
      for(let i=1;i<=16;i++){
        const c=edge(i/8-1,-1),d=edge(i/8-1,1);
        dirt.strip(a,b,c,d,(i-1)/5,i/5);
        a=c;b=d;
      }
      paths.add(p);
    }
    for(const {b,left,right,top,bottom} of plots){
      if(!(right< -47 || left>47 || bottom< -51 || top>75) || !lines.length)continue;
      if(b.entranceGenerated || !b.entrance)continue;
      const home=data.home && b.id===data.home.buildingId;
      const site=b.siteId && data.roads.find(r=>r.kind==="approach" && r.name===b.siteId);
      const marked=home || site || b.address?.includes("Orchard Lane");
      const target=home?data.home.stop:site?.points[0];
      const first=b.addresses?.[0];
      if(first?.path || b.path){
        registered(b,first?.path || b.path);
        for(const a of b.addresses?.slice(1)||[])if(a.path)registered(b,a.path);
        if(!target)continue;
      }
      const centre=[(left+right)/2,(top+bottom)/2];
      const nearest=point=>lines.reduce((a,l)=>
        Math.sqrt(distance(...point,l))-l.width/2<Math.sqrt(distance(...point,a))-a.width/2?l:a);
      const street=nearest(centre);
      const gate=marked || first?.gate || b.gate || b.address && !b.address.includes("Sector ")
        ? b.entrance : near(centre,street);
      const sides=b.ring.map((p,i)=>segment(p,b.ring[(i+1)%b.ring.length]));
      const rank=s=>Math.sqrt(distance(...gate,s))+(s.length<4?8:0)-s.length*.001;
      const front=sides.reduce((a,l)=>rank(l)<rank(a)?l:a);
      const door=target?b.entrance:near(gate,front);
      const end=target || near(door,street);
      const p=route(door,end,marked ? .87 : .54);
      if(p.length<1 || p.length>65 || sampleBank(...door)<23 || sampleBank(...end)<23)continue;
      if(blocked(p,b) || (!target && front.dz*p.dx-front.dx*p.dz>-.15))continue;
      draw(p,marked);
      if(marked){
        const base=Math.max(...b.ring.map(q=>ground(...q)))+.22;
        const [x,z]=door,h=ground(x,z),rise=base-h;
        const count=Math.max(2,Math.ceil(rise/.16));
        for(let i=1;i<count;i++){
          const d=(count-i)*.32;
          kit.box(steps,"#bca284",x+p.dx*(d-.16),h+rise*i/count/2-.06,z+p.dz*(d-.16),
            1.86,rise*i/count+.12,.33).rotation.y=Math.atan2(p.dx,p.dz);
        }
      }
    }
    dirt.finish();
    walks.finish();
    group.add(kit.finish(steps));
  }
  if(data.buildings)gardens();

  function bridge({x,z,dx,dz,edge,half},index) {
    const parts=new T.Group();
    parts.name=data.bridges[index].name;
    function block(color,s,v,h,length,width,height) {
      const px=x+s*dx+v*dz,pz=z+s*dz-v*dx;
      const y=elevation(px,pz)+h;
      const rise=elevation(px+dx*length/2,pz+dz*length/2)-
        elevation(px-dx*length/2,pz-dz*length/2);
      const box=kit.box(parts,color,px,y,pz,width,height,Math.hypot(length,rise));
      box.rotation.set(-Math.atan2(rise,length),Math.atan2(dx,dz),0,"YXZ");
    }
    const teal="#205d5b", iron="#164443", gold="#d7a336", stone="#a69a86";
    const bays=Math.ceil(2*half/4.5),pitch=half*2/bays;
    for(let i=0;i<bays;i++){
      const s=(i+.5)*pitch-half;
      block(stone,s,0,-.42,pitch+.02,2*edge+.23,.62);
      block("#796e60",s,0,-.88,.45,2*edge,.35);
      for(const side of [-1,1]){
        const v=side*edge;
        block("#beb4a4",s,v,.016,pitch+.01,.33,.36);
        block(iron,s,v,.29,pitch,.065,.06);
        block(teal,s,v,1.04,pitch,.074,.065);
        block(teal,s,v,1.23,pitch,.109,.088);
        for(let j=1;j<23;j++){
          const post=s-pitch/2+pitch*j/23;
          block(j%5?teal:iron,post,v,.666,.032,.038,.77);
        }
        block(gold,s-pitch/2,v,.742,.18,.18,1.14);
        if(i===bays-1)block(gold,half,v,.742,.18,.18,1.14);
      }
    }
    for(const side of [-1,1]){
      const s=side*10/Math.abs(dz);
      block(stone,s,0,-1.32,1.8,edge*2,.64);
      for(const v of [-edge+.9,edge-.9])block("#8b8578",s,v,-3.9,1.4,1.4,5.6);
      block("#938571",half*side*.78,0,-2.62,2,2*edge,4.24);
    }
    group.add(kit.finish(parts));
  }
  spans.forEach(bridge);

  function riverbank(){
    const stone=new T.IcosahedronGeometry(1,0);
    const rocks=new T.InstancedMesh(stone,new T.MeshStandardMaterial({roughness:1}),1450);
    const transform=new T.Object3D(),color=new T.Color(),positions=[],colors=[];
    for(let i=0;i<rocks.count;i++){
      const x=rand()*1200-600,side=rand()<.5?-1:1;
      const z=riverZ(x)+side*(11+rand()*9),d=sampleBank(x,z);
      const scale=.17+.95*rand()**3;
      transform.position.set(x,bank(x,z,d)-.12,z);
      transform.rotation.set(rand(),rand()*6,rand());
      transform.scale.set(1.47*scale,scale*.79,scale);
      transform.updateMatrix();
      rocks.setMatrixAt(i,transform.matrix);
      rocks.setColorAt(i,color.set("#766f62").multiplyScalar(.51+rand()*.7));
      if(d<15 || onDeck(x,z))continue;
      for(let blade=0;blade<12;blade++){
        const a=rand()*Math.PI*2,u=Math.cos(a),v=Math.sin(a);
        const px=x+.4*u,pz=z+.4*v,py=bank(px,pz,sampleBank(px,pz))-.22;
        const height=.46+.97*rand();
        positions.push(px-.053*v,py,pz+.053*u,px+.053*v,py,pz-.053*u,
          px+.38*u,py+height,pz+.38*v);
        color.set("#4b632f").multiplyScalar(.6+rand());
        colors.push(color.r,color.g,color.b,color.r,color.g,color.b,.45,.53,.1);
      }
    }
    rocks.receiveShadow=rocks.castShadow=true;
    group.add(rocks);
    const g=new T.BufferGeometry();
    g.setAttribute("position",new T.Float32BufferAttribute(positions,3));
    g.setAttribute("color",new T.Float32BufferAttribute(colors,3));
    g.computeVertexNormals();
    const reeds=new T.Mesh(g,new T.MeshLambertMaterial({vertexColors:true,side:T.DoubleSide}));
    reeds.receiveShadow=true;
    group.add(reeds);
  }
  riverbank();
  function update(seconds){
    ripples.offset.set(seconds*.109,.014*Math.sin(seconds*.79));
    current.offset.set(seconds*.077,.023*Math.sin(seconds*.51));
  }
  return {group,ground,water,sampleBank,onPath,update};
};
