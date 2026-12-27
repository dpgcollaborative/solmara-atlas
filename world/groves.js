// A second, optional layer of planting on the original Marindi terrain.
// The Atlas owns lots and approaches. These gardens describe no household.
globalThis.worldGroves=function({kit,plan,surface,green,nav,travel,place,models={},verge:utilities}){
  const {data,half}=plan,{clear,ground,shadeGround,plots}=green.planting;
  const {max,min,sin,cos,hypot,abs,atan2,PI,floor}=Math;
  const stats={},species={};
  function form(id,near,aerial,far,sway,root,burial){
    const model=models[id];
    if(!model)return;
    species[id]=(model.variants??[model]).map(({min:lo,max:hi},variant)=>{
      const r=hypot(max(abs(lo[0]),abs(hi[0])),max(abs(lo[2]),abs(hi[2])));
      const byVariant=value=>Array.isArray(value)?value[variant]:value;
      return {r,root:root==="solid"?r:byVariant(root),burial:byVariant(burial),lo,hi,opts:{near,aerial,far,sway,variant}};
    });
  }
  form("land-fan-palm",24,65,343,.13,.43,.06);
  form("land-banana-mat",17,41,145,.08,.62,.11);
  form("land-woodland-crown",19,61,472,.1,[.88,.75,.43],[.34,.26,.14]);
  form("land-river-grove",15,49,330,.1,1.15,.65);
  form("land-rock-outcrop",16,53,138,0,"solid",[.84,.9,1]);
  form("land-wet-sedge",6.9,22,53,.05,0,.065);
  form("land-dry-grass",6,15,36,.018,0,.018);
  form("land-bean-rows",2.2,18,56,.025,0,.003);
  if(!Object.keys(species).length)return {stats};
  if(species["land-bean-rows"])green.planting.cultivate();

  // Solid roots join the existing collision layer. They should never appear
  // on a walk, even when the renderer has streamed the visible tree out.
  const cells=new Map(),cell=v=>floor(v/14),farms=[];
  let largest=0;
  function reserve(p){
    largest=max(largest,p.radius);
    const k=cell(p.x)*1000+cell(p.z);
    if(!cells.has(k))cells.set(k,[]);
    cells.get(k).push(p);
  }
  for(const p of nav.obstacles)reserve(p);
  for(const {a,b,d} of utilities?.spans??[]){
    for(let s=0;s<d;s+=2)reserve({x:a.x+s*(b.x-a.x)/d,z:a.z+s*(b.z-a.z)/d,radius:1.55,wire:true});
  }
  const plotsHere=[...plots()].filter(p=>max(abs(p.x),abs(p.z))<half);
  for(const p of plotsHere)reserve({...p,radius:hypot(p.w,p.d)/2,field:true});
  function plant(id,x,z,yaw,scale,seed,bed){
    const kinds=species[id];
    if(!kinds)return false;
    const key=seed??(Math.imul(floor(x*10),73856093)^Math.imul(floor(z*10),19349663));
    // Include worldScenery's stronger rainy gust in the clearance.
    const {r,opts,root,lo,hi,burial}=kinds[abs(key)%kinds.length],pad=(r+1.55*opts.sway)*scale;
    if(max(abs(x),abs(z))+pad>half||surface.sampleBank(x,z)<14+pad||!clear(x,z,pad))return;
    // Let fig crowns interlock with existing canopy along the bank.
    // Their roots still need an open shelf under the full spread.
    const gap=id==="land-river-grove"?max(1.9,pad*.57):pad+(root?.55:0),reach=gap+largest;
    for(let i=cell(x-reach);i<=cell(x+reach);i++)for(let j=cell(z-reach);j<=cell(z+reach);j++){
      const neighbours=cells.get(i*1000+j);
      if(neighbours)for(const p of neighbours){
        // Even a full banana mat stays well below the 6.55 m line clearance.
        if(p.wire&&(!root||id==="land-banana-mat"))continue;
        if(p.field&&id==="land-bean-rows")continue;
        if((p.x-x)**2+(p.z-z)**2<(gap+p.radius)**2)return;
      }
    }
    let grade=bed??ground(x,z);
    if(id==="land-rock-outcrop"){
      // +Z is the exposed rock face. Keep the whole staggered sole buried.
      yaw=atan2(ground(x-1,z)-ground(x+1,z),ground(x,z-1)-ground(x,z+1));
      const s=sin(yaw),c=cos(yaw);
      if(ground(x+s,z+c)>=ground(x-s,z-c))return;
      for(const u of [lo[0],hi[0]])for(const v of [lo[2],hi[2]]){
        if(ground(x+scale*(u*c+v*s),z+scale*(v*c-u*s))<=grade-(burial-.033)*scale)return;
      }
    }
    if(id==="land-wet-sedge"){
      const s=sin(yaw),c=cos(yaw);
      if(surface.sampleBank(x+s,z+c)>=surface.sampleBank(x,z)-.9)return;
      // Lower the crescent with the water-facing edge of the bank. Avoid
      // patches so steep that most of the shortest leaves would be buried.
      for(const u of [lo[0],0,hi[0]]){
        const px=x+scale*(u*c+hi[2]*s),pz=z+scale*(hi[2]*c-u*s);
        grade=min(grade,ground(px,pz));
      }
      if(ground(x,z)-grade+burial*scale>(hi[1]-lo[1])*.48*scale)return;
    }
    const y=grade-(lo[1]+burial)*scale;
    place(id,x,y,z,yaw,scale,scale,scale,opts);
    stats[id]=(stats[id]??0)+1;
    if(root){
      const p={x,z,radius:root*scale};
      nav.obstacles.push(p);
      reserve({...p,id});
      shadeGround(x,z,pad,.5);
    }
    return true;
  }

  // Sheltered pockets of sedge alternate with open gravel on both banks.
  // The fig's +Z root shelf sits on a 28% fall towards the channel.
  const wet=kit.random(8752);
  for(let i=1;i<data.river.length;i++){
    const [x,z]=data.river[i-1],[u,v]=data.river[i],l=hypot(u-x,v-z);
    const dx=(u-x)/l,dz=(v-z)/l,yaw=atan2(-dz,dx);
    for(const side of [-1,1])for(let t=wet()*4;t<l;t+=3+wet()*5){
      const a=x+t*dx,b=z+t*dz;
      if(sin(a/19+side)+cos(a/7)+wet()>.13){
        for(let j=0;j<2;j++){
          const d=side*(15.25+(wet()+wet())*.88),s=j*2.15+(wet()+wet())*.27;
          const angle=yaw+(side<0?PI:0)+(wet()-wet())*.16;
          plant("land-wet-sedge",a+dx*s+dz*d,b+dz*s-dx*d,angle,.62+wet()*.18+wet()*.25);
        }
      }
      const r=side*(21.1+wet()*.9),px=a+dz*r,pz=b-dx*r;
      const heading=yaw+(side<0?PI:0)+wet()*.23-.115,scale=.69+wet()*.39;
      const tx=px+sin(heading),tz=pz+cos(heading),drop=ground(px,pz)-ground(tx,tz);
      if(drop>.22&&drop<.32&&surface.sampleBank(tx,tz)<surface.sampleBank(px,pz)-.9)
        plant("land-river-grove",px,pz,heading,scale);
    }
  }

  // The models include their own ridge. Plant a level strip alongside each
  // field, meeting the 0.72 m pitch and 2.04 m end sockets at one height.
  const field=kit.random(3617);
  for(const p of plotsHere){
    if(!species["land-bean-rows"]||p.w>17||p.d>20)continue;
    const yaw=atan2(p.s,p.c),seed=floor(field()*65536),side=field()<.5?1:-1;
    for(const r of [side,-side]){
      const offset=r*(p.w/2+1.6),x=p.x+p.c*offset,z=p.z-p.s*offset;
      let low=Infinity,high=-Infinity;
      for(const u of [-1.08,0,1.08])for(const v of [-3.06,0,3.06]){
        const h=ground(x+u*p.c+v*p.s,z+v*p.c-u*p.s);
        low=min(low,h);high=max(high,h);
      }
      if(high-low>.056)continue;
      let rows=0;
      for(const u of [-.72,0,.72])for(const v of [-2.04,0,2.04]){
        if(plant("land-bean-rows",x+u*p.c+v*p.s,z+v*p.c-u*p.s,yaw,1,seed,low))rows++;
      }
      if(rows>=7)farms.push({x,z,s:p.s,c:p.c,side:r});
      if(rows){
        reserve({x,z,radius:3.3});
        break;
      }
    }
  }

  // Banana suckers favour adjoining yards, grouped beyond the gate.
  const yard=kit.random(91854);
  for(const {gate,building} of plan.doors){
    if(!gate||building.kind!=="housing"||yard()>.61)continue;
    const angle=yard()*2*PI,r=5+yard()*7;
    for(let i=0;i<3;i++){
      const d=(i-1)*3.2;
      plant("land-banana-mat",gate[0]+sin(angle)*r+cos(angle)*d,gate[1]+cos(angle)*r-sin(angle)*d,
        angle+i*2.35,.54+yard()*.47);
    }
  }
  // Mixed garden beds often have a taller clump just beyond one corner.
  const fruit=kit.random(8534);
  for(const p of farms){
    const side=fruit()<.5?1:-1;
    for(let i=0;i<2;i++){
      const u=p.side*(5.2+fruit()*.8),v=side*(6.35+i*3.55+fruit());
      plant("land-banana-mat",p.x+u*p.c+v*p.s,p.z+v*p.c-u*p.s,fruit()*2*PI,.67+fruit()*.26);
    }
  }
  // The driest strips follow the roads in broken lines. Let palms lean
  // broadly together across a single block.
  const verge=kit.random(74339);
  for(const {points,width,kind} of data.roads){
    if(width<4&&kind!=="lane")continue;
    const lean=verge()*.85;
    for(let i=1;i<points.length;i++){
      const [x,z]=points[i-1],[u,v]=points[i],l=hypot(u-x,v-z),dx=(u-x)/l,dz=(v-z)/l;
      const edge=width/2+(width<4?.2:1.66);
      for(const side of [-1,1])for(let t=verge()*9;t<l;t+=(width<4?18:5)*(1+verge())){
        const a=x+dx*t,b=z+dz*t;
        if(surface.sampleBank(a,b)<28)continue;
        const r=side*(edge+3.4+verge()*3),inward=atan2(-dz*side,dx*side);
        if(verge()<.35)plant("land-fan-palm",a+dz*r,b-dx*r,lean+verge()*.88,.66+verge()*.56);
        // On wide streets the gate can be far behind the garden edge.
        // Extend low planting to the boundary beside the footway.
        if(width>=4&&yard()<.52){
          const d=side*(edge+1.94+yard()*.94);
          plant("land-banana-mat",a+dz*d,b-dx*d,inward+yard()-.5,.54+yard()*.27);
        }
        if(verge()>.57)continue;
        for(let j=0;j<2;j++){
          const d=side*(edge+.77+verge()*1.2),s=j*.75+verge()*.5;
          const yaw=inward+verge()*.42-.21,h=.52+verge()*.72;
          if(t+s<l)plant("land-dry-grass",a+dx*s+dz*d,b+dz*s-dx*d,yaw,h);
        }
      }
    }
  }

  // Broken ridgelines: broadleaf stands, younger edges and exposed stone.
  for(const tile of plan.tiles)if(tile.core){
    const random=kit.random(Math.imul(tile.x*2,2166136261)^Math.imul(tile.z*2,7919));
    const count=ground(tile.x,tile.z)>14?12:3;
    for(let i=0;i<count;i++){
      const x=tile.x+(random()-.5)*tile.size,z=tile.z+(random()-.5)*tile.size;
      if(surface.sampleBank(x,z)<40)continue;
      const angle=2*PI*random();
      for(let j=0;j<3;j++){
        const r=j*(4+random()*3),a=angle+j*.86;
        const id=j===2&&random()<.38?"land-rock-outcrop":"land-woodland-crown";
        plant(id,x+r*sin(a),z+r*cos(a),angle+j*2.4,1.08+random()*.23-j*.24);
      }
    }
  }
  const bridge=data.bridges.find(b=>b.name==="Island Road");
  if(bridge&&(stats["land-wet-sedge"]||stats["land-river-grove"])){
    const x=bridge.x-42.6,z=bridge.z+19.36;
    if(nav.free(x,z,"walk"))travel.stops.grove={title:"River gardens",mode:"walk",
      x,z,yaw:1.26,pitch:-.055,height:1.67,speed:0,fov:57};
  }
  // Look up the rows from a clear headland, favouring the mixed gardens
  // where banana leaves and palm crowns frame the plot beyond the crop.
  let best=-1;
  for(const p of farms)for(const side of [-1,1]){
    const x=p.x+p.s*3.47*side,z=p.z+p.c*3.47*side;
    const yaw=atan2(p.x-x,z-p.z);
    let score=0;
    for(let i=cell(x-33);i<=cell(x+33);i++)for(let j=cell(z-33);j<=cell(z+33);j++){
      for(const q of cells.get(i*1000+j)??[]){
        if(q.id!=="land-banana-mat"&&q.id!=="land-fan-palm")continue;
        if(cos(atan2(q.x-x,z-q.z)-yaw)>.81){
          const d=hypot(q.x-x,q.z-z);
          score+=max(0,33-d)+(q.id==="land-banana-mat"&&d<13?25:0);
        }
      }
    }
    if(score&&nav.sight(x,z,x+sin(yaw)*42,z-cos(yaw)*42))score+=16;
    if(score>best&&nav.free(x,z,"walk")&&nav.sight(x,z,p.x,p.z)){
      best=score;
      travel.stops.harvest={title:"The bean rows",mode:"walk",x,z,yaw,
        pitch:-.175,height:1.46,speed:0,fov:62};
    }
  }
  return {stats};
};
