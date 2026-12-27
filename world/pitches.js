// The portable pitches sit in the west bay of the market, between the
// existing spice shop and the palm garden. No new registered destinations.
globalThis.worldPitches=function({T,kit,life,nav,travel,models,place}){
  const tent="life-market-canopy",load="life-produce-load";
  const stats={stands:0,people:0,crates:0};
  if(!models?.[tent]?.variants?.[0] || !models?.[load]?.variants?.[0])return {stats,update(){}};
  const group=new T.Group(),actors=[];
  group.name="Produce pitches";
  life.group.add(group);
  // MarindiSquare's cobbles are a centimetre below the level hall floor.
  // Local +Z faces the customer. Each table top is 0.90 m above paving.
  const floor=-.01,z=30.78;
  function person(seed,x,d,yaw,vendor){
    const actor=MarindiPerson(kit,{seed,vendor});
    actor.group.position.set(x,floor,d);
    actor.group.rotation.y=yaw;
    actor.group.name=vendor?"Produce seller":"Shopper";
    actors.push(actor);
    group.add(actor.group);
    stats.people++;
  }
  function goods(x,d,y,variant=0){
    place(load,x,y,d,0,1,1,1,{variant,near:14,aerial:34,far:68});
    stats.crates++;
  }
  // The return crates hold beans. Fill the second board with two staggered
  // layers of loose fruit in a shallow tray, baked to one draw per stand.
  function tray(x,citrus){
    const basket=new T.Group(),random=kit.random(citrus?538:821);
    const palette=citrus?[0xf5ae24,0xf18a12,0xffcb32]:[0xbc3118,0xf74c20,0xec6b24];
    kit.box(basket,0x98633f,0,.012,0,1.08,.024,.56);
    for(const s of [-1,1]){
      kit.box(basket,0xb87742,0,.067,s*.269,1.08,.086,.022);
      kit.box(basket,0x875531,s*.529,.067,0,.022,.086,.52);
    }
    for(let k=0;k<2;k++)for(let i=0;i<8-k;i++)for(let j=0;j<4-k;j++){
      if(k && random()<.32)continue;
      const u=(i-3.5+k*.5)*.123,v=(j-1.5+k*.5)*.123,h=.085+k*.085;
      kit.sphere(basket,palette[Math.floor(random()*3)],u,h,v,.061,.061,.061,7);
      if(k && random()<.55)kit.sphere(basket,0x59813a,u+.01,h+.059,v,.028,.009,.017,5);
    }
    kit.finish(basket);
    basket.position.set(x,floor+.90,z+.66);
    basket.name="Fruit tray";
    group.add(basket);
  }
  function stand(x,index){
    const variant=models[tent].variants[index]?index:0;
    place(tent,x,floor,z,0,1,1,1,{variant,near:23,aerial:55,far:145});
    stats.stands++;
    const block=(dx,dz,radius)=>nav.obstacles.push({x:x+dx,z:z+dz,radius});
    // A row of small discs covers the folding tables. Keep side entry and
    // the open back usable. Only the second pitch has a rear canvas.
    for(const a of [-1.62,1.62])for(const b of [-1.22,1.22])block(a,b,.42);
    for(let i=-3;i<=3;i++){
      block(i*.4,.66,.57);
      if(variant===1)block(i*.4,-1.22,.39);
    }
    const side=index?1:-1;
    for(const u of [-.34,.34])goods(x+side*.70+u,z+.66,floor+.90);
    tray(x-side*.70,index===1);
    if(models[load].variants[1]){
      goods(x+side*1.04,z-.54,floor,1);
      block(side*1.04,-.54,.51);
    }
    person(index?68:71,x+side*.12,z-.24,-side*.28,true);
    person(index?65:69,x-side*.87,z+1.69,Math.PI-side*.47,false);
  }
  stand(-18.91,0);stand(-14.83,1);
  travel.stops.pitches={mode:"walk",x:-19.75,z:35.54,yaw:.46,pitch:.009,height:1.55,
    fov:55,speed:0,title:"West market stalls",minAspect:1.12};
  function update(p,t){
    group.visible=Math.hypot(p.x+17,p.z-z,p.height)<53;
    if(!group.visible)return;
    for(const actor of actors){
      const q=actor.group.position;
      actor.group.visible=Math.hypot(p.x-q.x,p.z-q.z)>.53 || p.height>2.6;
      if(actor.group.visible)actor.update(t);
    }
  }
  return {stats,update,source:{x:-16.87,z:z+.7,stall:true}};
};
