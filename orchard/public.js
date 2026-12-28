// Modular boundaries, utilities and small ground details. The locations are
// illustrative. Leave the register's gate approaches and crossings open.
globalThis.orchardPublic=function(T,kit,data,s,street,layout={}){
  const group=new T.Group(),posts=[],rand=kit.random(77331);
  const {box,beam,cylinder,sphere,sign}=kit;
  const {blocks,ground}=s;
  const metal="#403e38",iron="#333934",stone="#c1bba8",cream="#ede6d4";
  function frame(x,z,yaw=0){
    const g=new T.Group();
    g.position.set(x,ground(x,z),z);
    g.rotation.y=yaw;group.add(g);return g;
  }
  function wall(a,b,h,tone,style=0){
    const w=Math.hypot(a[0]-b[0],a[1]-b[1]);
    const n=Math.max(1,Math.ceil(w/2.98)),yaw=Math.atan2(a[1]-b[1],b[0]-a[0]);
    const bay=w/n,c=Math.cos(yaw),t=-Math.sin(yaw);
    const p=m=>[a[0]+c*m,a[1]+t*m];
    for(let i=0;i<n;i++){
      const [x,z]=p((i+.5)*bay),f=frame(x,z,yaw);
      blocks.push({x,z,yaw,w:bay,d:.23});
      const y=style===0?h:h*.36;
      const span=(color,j,k,width,height,d)=>box(f,color,j,k,0,width,height,d);
      span(tone,0,y/2-.16,bay,y+.32,.19);
      span("#676452",0,.133,bay+.006,.267,.205);
      span(cream,0,y,bay,.075,.239);
      if(style!==0){
        const trim=style===1?iron:style===2?"#456560":"#8d7253";
        const count=Math.floor(bay/(style===1?.136:.177));
        for(let j=0;j<count;j++){
          const u=bay*((j+.5)/count-.5);
          span(trim,u,(y+h)/2,style===1?.027:.122,h-y+rand()*.05,style===1?.027:.038);
        }
        for(const v of [y+.12,h-.089])span(trim,0,v,bay,.052,.066);
      }
      for(const end of i? [1] : [-1,1]){
        span(tone,end*bay/2,h/2,.27,h+.22,.27);
        span("#a59f91",end*bay/2,h+.136,.315,.073,.316);
        span(cream,end*bay/2,h+.188,.315,.035,.316);
      }
    }
  }
  const ochre="#d5aa71",mint="#86a698",clay="#ac755c";
  for(const entry of [
    [[-432.2,-169.05],[-428.55,-168.85],1.22,ochre,1],
    [[-428.55,-168.85],[-427.87,-179.3],1.17,ochre],
    [[-434.87,-158.11],[-429.3,-157.76],1.41,stone,2],
    [[-429.3,-157.76],[-429.8,-150.7],1.1,stone],
    [[-417.22,-176.6],[-418.59,-158.45],1.47,stone,1],
    [[-418.75,-156.49],[-419.54,-144.12],1.31,mint],
    [[-416.24,-192.3],[-417.19,-179.1],1.1,clay,3],
    [[-442.4,-139.1],[-457.27,-136.63],1.21,ochre,1],
    [[-461.2,-136.16],[-477.03,-133.63],1.44,stone,3],
    [[-470.75,-123.23],[-459.23,-125.05],1.14,clay,2],
    [[-455.62,-125.74],[-445,-127.43],1.25,stone,1],
    [[-438.2,-128.17],[-431.95,-129.4],1.32,stone],
    [[-495.25,-136.07],[-489.94,-155.21],1.18,cream,2],
    [[-491.41,-158.54],[-494.47,-177.36],1.29,stone,3],
    [[-474.72,-136.36],[-470.36,-156.94],1.1,stone,1],
    [[-474.74,-190.07],[-475.1,-197.7],1.12,ochre,2],
    [[-471.22,-183.73],[-454.72,-184.64],1.02,ochre,1],
    [[-465.81,-180.35],[-467.16,-170.38],1.2,stone,3]
  ])wall(...entry);

  function post(x,z,yaw,lamp=true){
    const g=frame(x,z,yaw);
    const a=ground(x,z);
    posts.push({x,z});blocks.push({x,z,yaw,w:.29,d:.29});
    cylinder(g,"#82715b",0,3.376,0,.109,.177,7.15,10);
    cylinder(g,"#666354",0,.31,0,.171,.218,.76,9);
    for(const y of [.24,.49,1.48,2.1,5.1,5.33,6.12,6.54,6.7]){
      cylinder(g,iron,0,y,0,.178-y*.008,.178-y*.008,.042,12);
    }
    beam(g,metal,[-.93,6.53,0],[.93,6.53,0],.083,.112);
    for(const u of [-.79,.79]){
      cylinder(g,metal,u,6.66,0,.019,.019,.26);
      for(const h of [6.68,6.734,6.79])cylinder(g,"#c0c6b7",u,h,0,.049,.079,.062);
    }
    if(lamp){
      beam(g,metal,[0,5.02,0],[1.22,5.59,0],.066);
      beam(g,iron,[.08,4.76,0],[.81,5.391,0],.031);
      box(g,metal,1.32,5.59,0,.345,.056,.073);
      sphere(g,"#4d5152",1.58,5.566,0,.375,.104,.18);
      sphere(g,"#fcf3cf",1.58,5.51,0,.351,.069,.156);
      box(g,stone,.16,1.94,.04,.173,.49,.275);
      for(let j=0;j<4;j++)box(g,iron,.25,1.796+j*.031,.04,.008,.01,.16);
      box(g,"#ddd9c9",.25,2.044,.04,.013,.105,.15);
      for(const off of [-.078,.078]){
        cylinder(g,metal,-.16,2.79,off,.019,.019,5.48,6);
        box(g,iron,-.16,2.46,off,.075,.135,.062);
      }
      const hoop=new T.TorusGeometry(.228,.024,5,21);
      kit.mesh(g,iron,hoop,0,4.77,-.155);
    }
    return {x,z,wire:(o,h)=>[x+o*Math.cos(yaw),a+h,z-o*Math.sin(yaw)]};
  }
  function wire(p,q,sag,thickness=.021){
    const span=Math.hypot(q[0]-p[0],q[2]-p[2]),n=Math.max(6,Math.ceil(span/2));
    let a=p;
    for(let i=1;i<=n;i++){
      const t=i/n,b=p.map((v,j)=>v+(q[j]-v)*t-(j===1?4*sag*t*(1-t):0));
      beam(group,"#25282a",a,b,thickness);
      a=b;
    }
  }
  function circuit(points){
    const list=points.map(([x,z,a,l])=>post(x,z,a,l));
    for(let i=1;i<list.length;i++){
      const a=list[i-1],b=list[i];
      for(const [u,h,d] of [[-.79,6.815,.49],[.79,6.815,.49],[.11,6.68,.67],[.17,6.1,.83],[.13,5.97,.91]]){
        wire(a.wire(u,h),b.wire(u,h),d*(.89+rand()*.16),h>6.5?.018:.023);
      }
    }
    return list;
  }
  const [postX,postZ]=layout.post||[-438.12,-159.97];
  const apron=circuit([[-463.9,-160.9,1.57,false],[postX,postZ,1.57],[-428.62,-158.16,1.57,false]]);
  const school=circuit([[-414.26,-235,Math.PI],[-416.34,-204,Math.PI,false],[-418.31,-173,Math.PI],
    [-420.25,-143,Math.PI],[-423.21,-114,Math.PI,false],[-426.74,-79,Math.PI]]);
  const market=circuit([[-531,-125,-1.4],[-503,-128.68,-1.4,false],[-477.92,-132.83,-1.4],
    [-451.66,-137,-1.4],[-430.42,-140.43,-1.4,false],[-405,-142.78,-1.5],[-378,-144.65,-1.5]]);
  for(const [a,b] of [[apron[2],school[2]],[market[4],school[3]],[apron[2],market[4]]]){
    for(const u of [-.79,.79])wire(a.wire(u,6.8),b.wire(u,6.8),.485);
  }
  wire(apron[1].wire(.19,5.96),[-441.2,ground(-441,-168)+3.22,-168.22],.22,.025);
  wire(apron[1].wire(-.14,6.09),[-440.8,ground(-441,-157)+3.4,-157.4],.17);
  function blade(x,z,name,yaw){
    const f=frame(x,z,yaw);
    const w=name.length*.094+.38;
    cylinder(f,metal,0,1.22,0,.044,.047,2.63,9);
    box(f,iron,0,2.34,0,w+.037,.344,.072);
    for(const angle of [0,Math.PI]){
      const plate=sign(f,name,0,2.34,Math.cos(angle)*.041,w,.327,
        {bg:"#164645",ink:"#fffae5",border:"#d5d4bd",font:"600 86px sans-serif"});
      plate.rotation.y=angle;
    }
    blocks.push({x,z,yaw,w:.09,d:.09});
  }
  blade(-427.93,-167.87,"Orchard Lane",1.32);
  blade(-418.61,-163.3,"School Lane",-1.56);
  blade(-430.75,-141.03,"Market Street",.13);
  blade(-486.16,-132.36,"Orchard Lane",.37);

  // Edible greens in raised beds, with cane bean supports and a small barrel.
  function allotment(x,z,yaw){
    const g=frame(x,z,yaw),timber="#80634b";
    blocks.push({x,z,yaw,w:4.7,d:2.6});
    for(const v of [-.77,.77]){
      for(const i of [-1,1]){
        box(g,timber,0,.058,v+i*.53,4.62,.29,.057);
        box(g,timber,i*2.28,.058,v,.06,.29,1.1);
      }
      box(g,"#513c2c",0,.06,v,4.53,.22,1.05);
      for(let j=0;j<10;j++)for(const dz of [-.23,.23]){
        const u=(j-4.5)*.443;
        for(let k=0;k<8;k++){
          const t=rand()*6.28,spread=.08+rand()*.061;
          const leaf=sphere(g,["#3a6430","#61832c","#84a345","#465a2a"][k%4],u+Math.sin(t)*spread,.24+rand()*.078,
            v+dz+Math.cos(t)*spread,.082,.029,.138,5);
          leaf.rotation.set(-.31-rand()*.52,t,0,"YXZ");
        }
      }
      if(v<0)for(let k=-2;k<=2;k++){
        for(const j of [-1,1])beam(g,"#998158",[k,.12,v+j*.42],[k,1.42,v-j*.04],.029);
        beam(g,timber,[-2.17,1.31,v],[2.17,1.31,v],.042);
      }
    }
    cylinder(g,"#267277",2.63,.425,-.61,.327,.309,.94,16);
    for(const y of [.09,.61,.898])cylinder(g,"#24595c",2.63,y,-.61,.34,.34,.048,16);
  }
  allotment(-466.81,-182.01,.058);
  allotment(-461.67,-139.3,.16);
  // A sparse scatter near seams and gutters is more visible at walking height.
  const scatter=new T.Group();
  for(let i=0;i<1270;i++){
    const [road,w]=i<590?[street.lines[2].path,2.15]:i<903?[street.lines[0].path,2.953]:[street.lines[1].path,2.94];
    const p=road.at(rand()*road.length);
    if(Math.abs(p.x+448)>90||Math.abs(p.z+160)>83)continue;
    const d=(rand()>.5?1:-1)*(w-rand()**4*1.41);
    const x=p.x+d*Math.cos(p.yaw),z=p.z+d*Math.sin(p.yaw);
    const hue=["#bd7432","#87532e","#cfa945","#7b7833","#b64748","#b8a76a","#584e3f"][i%7];
    const scale=.014+rand()*.067;
    const o=sphere(scatter,hue,x,ground(x,z)+.006,z,.29*scale,.005,scale*.65,5);
    o.rotation.set(rand()*.18,rand()*6.28,0);
  }
  group.add(scatter);
  kit.finish(group);
  return {group,posts};
};
