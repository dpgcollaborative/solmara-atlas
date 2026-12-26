// Occupied upper storeys seen across School Lane and the western end of
// the walk. Each elevation is an edge of the address footprint. The original
// frontages keep their entrances, eaves, window joinery and water tanks.
globalThis.orchardNeighbours = function(T,kit,data,s) {
  const town = new T.Group(), blocks = new Map(), sides = [-1,1];
  const {box,beam,mesh,cylinder} = kit;
  const ivory="#f7edce",stone="#c5b9a2",steel="#515954",timber="#76452c",
    green="#2a6157",clay="#a44c30",blue="#3e6578",ochre="#d79841";
  function frame(parent,x,y,z,yaw=0) {
    const f=new T.Group();
    f.position.set(x,y,z);
    f.rotation.y=yaw;
    parent.add(f);
    return f;
  }
  function sheet(f,color,vertices) {
    const geometry=new T.BufferGeometry();
    geometry.setAttribute("position",new T.Float32BufferAttribute(vertices.flat(),3));
    mesh(f,color,geometry);
  }
  function pitched(f,color,x,y,z,w,h,d,rise) {
    box(f,color,x,y,z,w,h,Math.hypot(d,rise)).rotation.x=Math.atan2(rise,d);
  }

  // The concrete deck is at the same height as explorerFrontages' slab.
  // Reuse its first two seeded draws (plaster palette, then storey height).
  function elevation(b,edge) {
    const [x,z]=b.ring[edge], [u,v]=b.ring[(edge+1)%b.ring.length];
    const length=Math.hypot(x-u,z-v);
    let seed=41;
    for(const c of b.id) seed=Math.imul(seed^c.charCodeAt(0),16777619);
    const random=kit.random(seed ^ seed>>>16);
    random();
    const storey=3.04+random()*.32;
    const base=Math.max(...b.ring.map(p=>s.ground(...p)))+.22;
    const block=x> -420 ? "Iris" : x> -493 ? "Kite" : "Lime";
    if(!blocks.has(block)) blocks.set(block,new T.Group());
    const face=frame(blocks.get(block),(x+u)/2,base,(z+v)/2,Math.atan2(z-v,u-x));
    // The L-shaped plans are recessed only along the main entrance.
    const inset=b.ring.length===4 ? .34 : 0;
    const wall=frame(face,0,0,-inset);
    return {face,wall,length,storey,top:storey*b.floors,inset};
  }

  function gutter({face,wall,top,length,inset},side) {
    const x=side*(length/2-.611);
    box(face,"#837e70",0,top-.172,.051,length,.113,.132);
    box(face,"#c0bdad",0,top-.124,.123,length,.043,.039);
    cylinder(face,"#8e9287",x,top-.286,.101,.125,.061,.16,9);
    beam(face,stone,[x,top-.323,.101],[x,top-.618,.111-inset],.095);
    cylinder(wall,"#c5c6b6",x,(top+1.723)/2,.111,.056,.056,top-2.941,9);
    // The pipe enters a wall sleeve above the footpath.
    beam(wall,stone,[x,2.38,.111],[x,2.299,-.026],.107);
    for(const h of [2.484,top-.683]) cylinder(wall,steel,x,h,.111,.073,.073,.072,9);
    if(top>5) cylinder(wall,steel,x,4.291,.111,.071,.071,.087,9);
  }
  function parapet({face,top,length}) {
    box(face,stone,0,top+.138,-.086,length,.418,.155);
    box(face,ivory,0,top+.364,-.067,length+.031,.067,.209);
    box(face,"#96846b",0,top-.192,.051,length,.061,.081);
  }
  function canopy(f,x,y,w,color,striped=false) {
    const roof=frame(f,x,y,0);
    const count=Math.ceil(w/.278);
    for(let i=0;i<count;i++) {
      const px=w*((i+.5)/count-.5),c=striped && i%3===0 ? ivory : color;
      pitched(roof,c,px,-.143,.587,w/count+.002,.047,1.21,.294);
      if(striped) {
        const fringe=[];
        for(let j=0;j<6;j++) {
          const point=(k,lower)=>[px+w/count*(k/6-.5),-.291-(lower?.084+.058*Math.sin(Math.PI*k/6):0),1.196];
          fringe.push(point(j,0),point(j,1),point(j+1,0),point(j+1,0),point(j,1),point(j+1,1));
        }
        sheet(roof,c,fringe);
      } else pitched(roof,"#b6b09b",px-w/count/2,-.12,.587,.021,.027,1.21,.294);
    }
    for(const side of sides) {
      const dx=side*(w/2-.214);
      pitched(roof,timber,dx,-.193,.571,.069,.101,1.139,.278);
      beam(roof,timber,[dx,-.582,.037],[dx,-.289,.941],.073);
    }
    box(roof,striped?steel:ivory,0,-.309,1.139,w,.072,.062);
    box(roof,stone,0,.026,.067,w+.086,.097,.135);
  }

  function planter(f,x,y,z,flowers) {
    cylinder(f,clay,x,y+.135,z,.183,.124,.27,10);
    cylinder(f,"#ce8154",x,y+.259,z,.198,.201,.058,10);
    cylinder(f,"#453c27",x,y+.293,z,.176,.176,.014,9);
    const leaves=[];
    for(let i=0;i<16;i++) {
      const a=i*2.39, r=.229+.08*Math.sin(i), dy=.39+.121*Math.cos(i);
      const at=(d,h,w)=>[x+r*d*Math.cos(a)-w*Math.sin(a),y+.278+h*dy,z+r*d*Math.sin(a)+w*Math.cos(a)];
      leaves.push(at(0,0,0),at(.587,.81,.068),at(1,.734,0),at(0,0,0),at(1,.734,0),at(.54,.91,-.071));
      if(i%4===0) kit.sphere(f,flowers,...at(.65,1,0),.068,.064,.071,6);
    }
    sheet(f,"#537233",leaves);
  }
  function washing(f,x,y,z,width,colors) {
    const cord=frame(f,x,y,z);
    const depth=t=>-.159*Math.sin(t*Math.PI);
    for(const side of sides) {
      const dx=side*width/2;
      beam(cord,steel,[dx,-.07,0],[dx,-.19,-z-.06],.043);
      beam(cord,steel,[dx,-.54,-z-.06],[dx,-.113,-.06],.031);
      box(cord,timber,dx,-.019,0,.056,.204,.062);
    }
    for(let i=0;i<12;i++)
      beam(cord,steel,[width*(i/12-.5),depth(i/12),0],[width*((i+1)/12-.5),depth((i+1)/12),0],.014);
    colors.forEach((color,k)=>{
      const points=[],hem=[];
      const w=width/colors.length,h=[.889,1.253,.703,1.071][k%4];
      function point(i,j) {
        const u=(k+.09+.82*i/12)/colors.length;
        return [width*(u-.5)+.047*j*j,depth(u)-j*h,.051*Math.sin(i*1.632+.8*j)+j*j*.19];
      }
      const levels=[0,.47,.897,.941,1];
      for(let i=0;i<12;i++) for(let j=0;j<4;j++) {
        const u=levels[j],v=levels[j+1];
        (j===2?hem:points).push(point(i,u),point(i+1,u),point(i,v),point(i+1,u),point(i+1,v),point(i,v));
      }
      sheet(cord,color,points);
      sheet(cord,color===ivory?ochre:ivory,hem);
      for(const side of sides) {
        const u=(k+.5)/colors.length+side*.351*w/width;
        box(cord,"#c19c60",width*(u-.5),depth(u),0,.027,.119,.078);
      }
    });
  }

  function balcony({wall,storey},width,color,curtains=false) {
    const f=frame(wall,0,storey,0), half=width/2;
    box(f,stone,0,-.087,.736,width,.174,1.514);
    box(f,ivory,0,-.082,1.502,width+.052,.111,.081);
    box(f,color,0,.971,1.346,width-.18,.083,.086);
    box(f,color,0,.163,1.346,width-.18,.073,.083);
    const count=Math.floor((width-.426)/.219);
    for(let i=0;i<=count;i++) {
      const x=(width-.426)*(i/count-.5);
      box(f,color,x,.541,1.346,.041,.88,.041);
      if(i%2===0) box(f,ivory,x,.413,1.346,.069,.113,.067);
    }
    for(const side of sides) {
      const x=side*(half-.167);
      box(f,ivory,x,1.35,1.346,.151,2.7,.151);
      for(const y of [.133,2.502]) box(f,color,x,y,1.346,.235,.215,.23);
      box(f,color,x,.973,.681,.083,.089,1.349);
      for(let j=1;j<=6;j++) box(f,color,x,.486,.19*j,.047,.967,.047);
      beam(f,timber,[x,-.699,.032],[x,-.156,1.131],.115);
      beam(f,ivory,[x,2.023,1.346],[x-side*.631,2.628,1.346],.079);
      planter(f,x-side*.448,.006,1.038,side>0 ? "#da4e2a" : "#f4be41");
    }
    box(f,color,0,2.666,1.362,width,.147,.162);
    pitched(f,"#a34b38",0,2.863,.832,width+.352,.088,1.707,.239);
    box(f,ivory,0,2.731,1.692,width+.371,.114,.079);
    for(let i=0;i<16;i++) pitched(f,"#c07255",(i/15-.5)*width,2.918,.832,.032,.031,1.707,.239);
    if(curtains) {
      washing(f,0,2.246,1.025,width-.629,[blue,ivory,"#bf5941",ochre]);
    } else {
      // The centre bay opens to the balcony, with a fanlight above the doors.
      box(f,green,0,1.206,.167,1.471,2.412,.092);
      for(const side of sides) {
        box(f,"#242b29",side*.333,1.29,.223,.582,1.921,.037);
        for(const y of [.67,1.631,2.069]) box(f,color,side*.333,y,.261,.601,.063,.051);
      }
      box(f,ochre,-.781,.664,1.398,.813,.702,.039);
      box(f,ochre,-.781,.987,1.342,.809,.074,.138);
      for(const y of [.392,.466]) box(f,ivory,-.781,y,1.425,.811,.037,.014);
    }
  }

  function futureRooms({face,top,length}) {
    const roof=frame(face,0,top,0);
    const half=length/2-.543;
    for(const side of sides) for(const z of [-.484,-3.491]) {
      const x=side*half,h=side>0 ? .809 : 1.423;
      box(roof,"#ada496",x,h/2,z,.33,h,.33);
      for(const dx of sides) for(const dz of sides) {
        const rise=.994+dx*.078+dz*.109;
        cylinder(roof,"#7e492e",x+dx*.118,h+rise/2,z+dz*.118,.018,.018,rise,6);
      }
      for(const level of [.144,.456,.751]) for(const dir of sides) {
        box(roof,"#82563c",x+dir*.131,h+level,z,.021,.022,.283);
        box(roof,"#82563c",x,h+level,z+dir*.131,.281,.022,.022);
      }
    }
    // Boards, ties and sloping props still surround one column.
    for(const side of sides) {
      box(roof,timber,-half+side*.189,1.019,-.484,.052,1.871,.412);
      box(roof,"#ac8057",-half,1.002,-.484+side*.224,.459,1.942,.052);
    }
    for(const y of [.511,.985,1.561]) {
      box(roof,"#5b402c",-half,y,-.211,.692,.087,.072);
      box(roof,"#906342",-half-.272,y,-.484,.078,.084,.813);
    }
    beam(roof,timber,[-half,1.664,-.632],[-half,.02,-2.62],.107);
    beam(roof,"#ae8159",[-half,1.842,-.473],[-half+1.482,.025,-.452],.098);
    for(let i=0;i<4;i++) for(let j=0;j<5;j++) {
      const x=half-1.947+j*.321+.068*(i%2);
      box(roof,(i+j)%3 ? "#ad5b3e" : "#c37954",x,.105+i*.198,-.971,.31,.191,.396);
    }
  }

  function solar({face,top}) {
    const stand=frame(face,0,top,-1.184);
    const steelBlue="#859aa2";
    for(const side of sides) {
      const x=side*.838;
      box(stand,steel,x,.821,-.716,.072,1.642,.077);
      box(stand,steel,x,.274,.617,.072,.548,.077);
      beam(stand,steel,[x,.049,.617],[x,1.379,-.716],.067);
      box(stand,steel,x,.038,-.049,.101,.076,1.542);
    }
    pitched(stand,steelBlue,0,1.019,0,2.073,.089,1.481,1.048);
    for(let i=0;i<14;i++) {
      const x=(i-6.5)*.136;
      pitched(stand,"#293f52",x,1.093,.036,.128,.045,1.437,1.029);
      pitched(stand,"#4f6b77",x-.051,1.123,.042,.016,.024,1.437,1.029);
    }
    cylinder(stand,"#e1ddc6",0,1.779,-.716,.314,.314,2.257,20).rotation.z=Math.PI/2;
    for(const side of sides) {
      cylinder(stand,blue,side*1.022,1.779,-.716,.324,.324,.108,20).rotation.z=Math.PI/2;
      beam(stand,"#b5885a",[side*1.144,1.774,-.716],[side*1.144,.122,-.716],.042);
      beam(stand,steelBlue,[side*1.144,.122,-.716],[side*1.144,.122,.641],.042);
    }
  }

  function aerial({face,top,length}) {
    const f=frame(face,length*.344,top,-.429,-.45);
    cylinder(f,steel,0,1.258,0,.026,.043,2.516,7);
    box(f,stone,0,.226,0,.285,.452,.285);
    box(f,steel,0,2.485,0,1.448,.034,.034);
    for(let i=0;i<8;i++) box(f,"#a4a59b",-.666+.187*i,2.509,0,.026,.027,1.157-.093*i);
    for(const side of sides) beam(f,steel,[0,1.926,0],[side*.769,.127,-.732],.013);
  }

  function blind(f,x,y,width) {
    const r=frame(f,x,y,.15);
    cylinder(r,timber,0,0,0,.114,.114,width+.093,10).rotation.z=Math.PI/2;
    for(let i=0;i<9;i++) box(r,i%3 ? "#b18452" : "#cb9e60",0,-.071-i*.054,.063,width,.048,.041);
    for(const side of sides) {
      box(r,steel,side*(width/2-.182),-.209,.116,.024,.559,.034);
      box(r,timber,side*(width/2-.182),.021,-.078,.063,.078,.268);
    }
  }

  for(const b of data.buildings) {
    const at=i=>elevation(b,i);
    const roof=b.housing?.roof ?? b.roof;
    const flat=roof==="concrete" && (!b.housing?.form || b.housing.form==="flat");
    switch(b.label) {
      case "28 Iris Way": {
        const a=at(0), c=at(2);
        gutter(a,-1);
        canopy(a.wall,0,2.967,4.501,green,true);
        blind(a.wall,0,2.613,1.809);
        canopy(c.wall,0,2.971,2.947,green);
        gutter(c,1);
        break;
      }
      case "30 Iris Way": {
        const a=at(0), c=at(2), d=at(3);
        balcony(a,4.197,green);
        if(flat) {
          futureRooms(a);
          for(const e of [a,at(1),c,d]) parapet(e);
        }
        gutter(a,-1);
        gutter(d,1);
        canopy(c.wall,0,2.961,3.376,blue);
        blind(c.wall,0,c.storey+2.588,1.737);
        canopy(d.wall,-.496,d.storey+2.831,3.881,blue,true);
        break;
      }
      case "32 Iris Way": {
        const a=at(0), d=at(3);
        if(flat) {
          for(const e of [a,at(1),at(2),d]) parapet(e);
          solar(a);
          aerial(d);
        }
        gutter(a,1);
        canopy(a.wall,0,2.891,3.265,clay);
        washing(a.wall,0,a.storey+2.334,.673,3.562,["#bd553d",ivory,blue]);
        balcony(d,4.293,blue,true);
        break;
      }
      case "28 Jade Way": {
        const a=at(1), c=at(3);
        canopy(a.wall,0,2.928,4.178,ochre,true);
        gutter(c,-1);
        blind(c.wall,0,2.641,2.163);
        break;
      }
      case "Gate on Kite Way":
      case "21 Kite Way": {
        const a=at(b.label==="21 Kite Way"?3:1);
        gutter(a,-1);
        canopy(a.wall,-2,2.957,3.937,clay);
        canopy(a.wall,2,2.957,3.937,clay);
        blind(a.wall,2,2.581,2.063);
        break;
      }
      case "34 Kite Way": {
        const a=at(3);
        gutter(a,1);
        if(flat) {
          parapet(a);
          parapet(at(2));
          solar(at(2));
          aerial(a);
        }
        balcony(a,4.778,blue,true);
        canopy(a.wall,3.82,2.923,2.717,green);
        break;
      }
      case "47 Lime Way": {
        const a=at(2);
        gutter(a,-1);
        if(flat) {
          parapet(a);
          parapet(at(1));
          aerial(a);
        }
        balcony(a,5.206,"#805240",true);
        break;
      }
      case "53 Lime Way":
      case "55 Lime Way":
      case "57 Lime Way": {
        const a=at(b.label==="53 Lime Way"?0:2);
        gutter(a,1);
        canopy(a.wall,0,2.936,a.length-.967,roof==="tile"?blue:green,b.label==="55 Lime Way");
        blind(a.wall,-a.length*.229,2.647,1.621);
        break;
      }
    }
  }
  for(const block of blocks.values()) town.add(kit.finish(block));
  return town;
};
