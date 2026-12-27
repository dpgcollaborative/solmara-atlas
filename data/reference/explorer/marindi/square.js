globalThis.MarindiSquare=function(kit) {
  const T=THREE;
  const group=new T.Group(), square=new T.Group();
  group.add(square);
  const {box,beam,cylinder,sphere}=kit;
  const rand=kit.random(482), tau=Math.PI*2;
  const iron="#214549", cream="#fce2b3", amber="#db913c", bark="#78462b";
  // A small civic square just above the north bank, lined with verandas.
  function cobblestones(){
    if(typeof document==="undefined")return null;
    const stone=document.createElement("canvas");
    stone.width=stone.height=512;
    const ctx=stone.getContext("2d");
    const noise=kit.random(42);
    ctx.fillStyle="#a98868";ctx.fillRect(0,0,512,512);
    for(let i=0;i<16;i++)for(let j=-1;j<8;j++){
      ctx.fillStyle=["#e2c197","#e6c399","#e6c69d","#dbb789","#e6c393"][Math.floor(noise()*5)];
      ctx.fillRect(j*64+(i%2)*32+1,i*32+1,63,31);
    }
    for(let i=0;i<44000;i++){ctx.fillStyle=noise()<.5?"#fff1":"#6c2f1910";ctx.fillRect(noise()*512,noise()*512,2,2)}
    const paving=new T.CanvasTexture(stone);
    paving.colorSpace=T.SRGBColorSpace;paving.anisotropy=8;
    paving.wrapS=paving.wrapT=T.RepeatWrapping;
    paving.repeat.set(10,14);
    return paving;
  }
  const base=new T.Mesh(new T.PlaneGeometry(72,102).rotateX(-Math.PI/2),new T.MeshStandardMaterial({map:cobblestones()}));
  base.position.set(0,-.01,13);
  base.receiveShadow=true;group.add(base);
  // The regional roads meet a short perimeter street. The space inside it
  // belongs to the market, with crossing points at the two ends of the aisle.
  const ring=new T.Group();
  ring.name="Market perimeter";
  for(const s of [-1,1]){
    const z=12+s*57;
    box(ring,"#9f8268",0,-.074,z,92,.10,10);
    box(ring,"#9f8268",41*s,-.074,12,10,.10,104);
    box(ring,"#dac098",35*s,.075,12,2,.19,104);
    box(ring,"#d1ab85",19.5*s,.06,63,28,.15,1.96);
    box(ring,"#d1ab85",19.5*s,.06,-39,28,.15,1.96);
    for(let j=-4;j<=4;j++)box(ring,cream,0,-.014,z+j,4.2,.013,.59);
    for(let j=0;j<4;j++)cylinder(ring,iron,s*(2.5+j*.88),.38,z-6*s,.084,.104,.80,8);
    for(let j=-4;j<=4;j++){
      if(Math.abs(j)>0)box(ring,"#ffe7b0",j*7.5,-.01,z,3.8,.01,.19);
      box(ring,"#ffe7b0",41*s,-.01,12+j*10,.19,.01,4.8);
    }
  }
  group.add(kit.finish(ring));
  for(const s of [-1,1]){
    box(square,"#cf8b5a",s*3.47,0,39,.32,.01,42);
    box(square,"#fff1bf",s*3.25,0,39,.10,.01,42);
    for(let i=-1;i<5;i++){
      const path=18+i*9;
      box(square,"#ce9462",s*12.7,-.002,path,18,.01,.23);
      box(square,"#ecce9e",s*12.7,0,path+.21,18,.01,.13);
    }
    for (let j=0;j<20;j++){
      const tile=box(square,"#c28b56",s*3.47,.007,18.75+j*2,.24,.02,.24);
      tile.rotation.y=Math.PI/4;
    }
  }
  const shopNames=["Island Tea","Fresh Bread","Textiles","Marindi Books","Hardware","Juices","Spices","Island Post","Fruit & Flowers"];
  let lot=0;
  function house(x,z,yaw,shop){
    const building=MarindiHouse(kit,{seed:130+lot++, floors:1+Math.floor(rand()*3),
      shop:shop?shopNames[lot%shopNames.length]:null});
    building.position.set(x,0,z);
    building.rotation.y=yaw;
    group.add(building);
  }
  for(const side of [-1,1]){
    
    for(let j=0;j<9;j++){
      // Reserve two passages. Keep the seeds and signs of later shops.
      if(side===1 && [3,5,6].includes(j)){lot++;rand();continue;}
      house(side*30.4,-24+10.2*j,-side*Math.PI/2,j>1);
    }
    for(let j=0;j<2;j++)house(side*(6+j*10.4),-31.5,0,true);
    for(let j=0;j<2;j++)house(side*(11.2+j*10.4),57,Math.PI,false);
  }
  function garden(x,z,seed){
    const palm=MarindiPalm(kit,seed);
    palm.position.set(x,.22,z);
    group.add(palm);
    cylinder(square,"#bf6842",x,.16,z,1.55,1.4,.33,12);
    cylinder(square,"#ffc174",x,.35,z,1.6,1.6,.12,12);
    cylinder(square,"#324f37",x,.42,z,1.49,1.49,.05,12);
    for(let j=0;j<22;j++) {
      const a=rand()*tau,r=.8+rand()*.63;
      const px=x+r*Math.sin(a),pz=z+r*Math.cos(a);
      sphere(square,j%2?"#49844c":"#799535",px,.57,pz,.47,.35,.47,6);
      if(j%2)sphere(square,j%4===1?"#ff6746":"#ffd14b",px,.87,pz,.14,.12,.14,6);
    }
  }
  for(const s of [-1,1]){
    for(const z of [-18,-3,10,22,44])garden(s*17,z,300+z+77*s);
    garden(s*9.5,36,480+126*s);
    for (const z of [21.5,34,48]) {
      const x=s*13;
      cylinder(square,iron,x,2.1,z,.064,.11,4.2,9);
      cylinder(square,iron,x,.32,z,.18,.27,.68);
      cylinder(square,amber,x,3.8,z,.14,.14,.23);
      cylinder(square,iron,x,4.2,z,.2,.11,.08);
      cylinder(square,"#fff2c2",x,4.49,z,.33,.21,.56,6);
      cylinder(square,iron,x,4.94,z,.05,.44,.34,6);
      for(const d of [-1,1]) for(const q of [-1,1]) beam(square,iron,[x+.13*d,4.18,z+.13*q],[x+.22*d,4.82,z+.22*q],.037);
    }
  }
  // Shade umbrellas, folding tables and market-day baskets.
  function kiosk(x,z,color){
    cylinder(square,bark,x,1.29,z,.047,.062,2.58);
    cylinder(square,color,x,2.48,z,.04,1.97,.69,12);
    cylinder(square,color,x,2.06,z,1.97,1.98,.18,12);
    for(let i=0;i<12;i++){
      const a=i/12*tau;
      beam(square,cream,[x,2.854,z],[x+Math.sin(a)*1.98,2.14,z+Math.cos(a)*1.98],.035);
    }
    sphere(square,amber,x,2.86,z,.082,.135,.082);
    box(square,bark,x,.85,z,1.52,.11,2.6);
    for(const d of [-1,1])for(const q of [-1,1])box(square,bark,x+.6*d,.42,z+q,.11,.85,.11);
    for(const q of [-1,1]){
      const sauce=["#f8bb2f","#b2361a","#709c25"][Math.floor(rand()*3)];
      box(square,"#b27835",x,.99,z+q*.69,1.35,.2,1.03);
      for(let j=0;j<25;j++)sphere(square,sauce,x+(rand()-.5)*1.2,1.1+rand()*.12,z+q*.69+(rand()-.5)*.8,.14,.12,.14,5);
    }
  }
  kiosk(-8.1,21.5,"#db5324");kiosk(-9.5,28,"#eeae34");kiosk(10,20.8,"#1e9882");
  kiosk(13,40,"#dc562b");kiosk(19.9,14,"#d3451d");
  const truck=MarindiTruck(kit);
  truck.rotation.y=-.83;truck.position.set(7.7,.01,31);group.add(truck);
  // High garlands outside the entrance, above the walkable route.
  const ribbons=["#0f988b","#edab21","#ef5631","#fce2ab","#469fbb"];
  for(const side of [-1,1]){
    for(let i=0;i<21;i++){
      const place=u=>[side*(5+12*u),7-1.6*Math.sin(u*Math.PI)-1.4*u,18+27*u];
      const p=place(i/21),q=place((i+1)/21);
      beam(square,bark,p,q,.024);
      const mid=place((i+.5)/21);
      mid[1]-=.68;
      const face=new T.BufferGeometry();
      face.setAttribute("position",new T.Float32BufferAttribute([...p,...q,...mid],3));
      face.computeVertexNormals();
      kit.mesh(square,ribbons[(i*3+5+side)%5],face);
    }
  }
  kit.finish(square);
  return {group};
};
