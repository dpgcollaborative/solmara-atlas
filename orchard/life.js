// Neighbourhood vignettes are illustrative. Poses and paths depend only on
// elapsed seconds so pausing or revisiting a scene gives the same frame.
globalThis.orchardLife = function(T,kit,data,ground,layout={}) {
  const {sin,cos,PI} = Math, tau=2*PI, sides=[-1,1];
  const {mesh,sphere,box,cylinder,finish} = kit;
  const {smoothstep,clamp,lerp} = T.MathUtils;
  const group = new T.Group(), random=kit.random(3146);
  group.name="Street life";
  const point = p => new T.Vector3(...p);
  function part(parent,name="",x=0,y=0,z=0) {
    const node=new T.Group();
    node.name=name;
    node.position.set(x,y,z);
    parent.add(node);
    return node;
  }

  // Sew horizontal elliptical sections together. The shift in depth lets a
  // profile follow the jaw line, shoulder blades or curve of a mudguard.
  function profile(parent,color,rows,n=12,drape) {
    const positions=[],faces=[],uv=[];
    for (const [j,[y,w,d,z=0]] of rows.entries()) {
      for(let i=0;i<=n;i++) {
        const a=tau*i/n, r=drape ? drape(a,y) : 1;
        const k=positions.length/3;
        positions.push(w*r*sin(a),y,z+d*r*cos(a));
        uv.push(i/n,y);
        if(i && j) faces.push(k-n-2,k-n-1,k-1,k-1,k-n-1,k);
      }
    }
    const g=new T.BufferGeometry();
    g.setAttribute("position",new T.Float32BufferAttribute(positions,3));
    g.setAttribute("uv",new T.Float32BufferAttribute(uv,2));
    g.setIndex(faces);
    g.computeVertexNormals();
    return mesh(parent,color,g);
  }
  function cord(parent,color,r,points,steps=9,n=5) {
    const path=new T.CatmullRomCurve3(points.map(point));
    return mesh(parent,color,new T.TubeGeometry(path,steps,r,n));
  }
  function rod(parent,color,r,a,b,n=8) {
    const end=point(b), start=point(a), mid=start.clone().lerp(end,.5);
    const m=cylinder(parent,color,mid.x,mid.y,mid.z,r,r,start.distanceTo(end),n);
    m.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),end.sub(start).normalize());
    return m;
  }

  // Cream and caramel leaves on a wrap skirt. Use one repeating swatch,
  // mapped in garment space so the print moves with the cloth.
  function cotton() {
    const material=new T.MeshStandardMaterial({color:0x995639,roughness:.96,side:T.DoubleSide});
    if(typeof document==="undefined") return material;
    const canvas=document.createElement("canvas");
    canvas.width=canvas.height=256;
    const ctx=canvas.getContext("2d");
    ctx.fillStyle="#955338";
    ctx.fillRect(0,0,256,256);
    for(let i=-1;i<=2;i++) for(let j=-1;j<=2;j++) {
      ctx.save();
      ctx.translate(i*128+48,j*128+70+(i%2 ? 44 : 0));
      ctx.rotate(i%2 ? -.43 : .65);
      for(let k=0;k<6;k++) {
        const s=k%2 ? -1 : 1;
        const y=k*18-34;
        ctx.beginPath();
        ctx.moveTo(0,y);
        ctx.quadraticCurveTo(s*35,y-55,s*49,y-48);
        ctx.quadraticCurveTo(s*40,y-12,0,y);
        ctx.fillStyle=["#e9cfa9","#bf845e","#f4e3cb"][k%3];
        ctx.fill();
        ctx.strokeStyle="#81492f";
        ctx.lineWidth=1.6;
        ctx.beginPath();
        ctx.moveTo(0,y);
        ctx.lineTo(s*42,y-41);
        ctx.stroke();
      }
      ctx.strokeStyle="#f1dabe";
      ctx.lineWidth=2;
      ctx.beginPath();
      ctx.moveTo(0,74);
      ctx.lineTo(0,-68);
      ctx.stroke();
      ctx.restore();
    }
    const map=new T.CanvasTexture(canvas);
    map.colorSpace=T.SRGBColorSpace;
    map.wrapS=map.wrapT=T.RepeatWrapping;
    map.repeat.set(3,2.1);
    map.anisotropy=4;
    material.color.set(0xffffff);
    material.map=map;
    return material;
  }

  const ink=0x211c20, cream=0xf5ebd9, brass=0xe3aa52, rubber=0x252326;
  function portrait(parent,style) {
    const {hair,skin,pupil,mother,hat}=style;
    const head=part(parent,"Head",0,1.535,.018);
    if(pupil) head.scale.setScalar(1.13);
    profile(head,skin,[[-.112,.014,.026,.038],[-.103,.04,.05,.031],
      [-.068,.068,.071,.016],[-.028,.08,.089,.005],[.003,.078,.09,.001],
      [.026,.078,.096],[.073,.07,.084,-.009],[.108,.039,.048,-.014],[.115,0,0]],18);
    profile(head,skin,[[-.043,.009,.006,.094],[-.034,.015,.013,.099],
      [-.022,.011,.011,.098],[.018,.006,.005,.089]],8);
    for(const s of sides) {
      sphere(head,skin,s*.078,-.019,-.009,.013,.026,.016,8);
      sphere(head,0x854229,s*.086,-.017,-.007,.006,.015,.008,6);
      if(mother || pupil) sphere(head,brass,s*.085,-.04,-.005,.005,.006,.005,7);
      const eye=part(head,"",s*.032,-.002,.083);
      eye.rotation.y=s*.37;
      sphere(eye,0xe3c7ac,0,0,0,.0145,.005,.0035,8);
      sphere(eye,ink,0,0,.002,.0056,.0051,.0026,8);
      cord(eye,ink,.0016,[[-.016,0,0],[0,.004,.004],[.016,0,0]],4);
      cord(eye,hair,.0026,[[-.017*s,.013,.002],[.002*s,.018,.004],[.019*s,.014,-.004]],4);
    }
    cord(head,0x6d3228,.003,[[-.021,-.059,.086],[0,-.063,.09],[.021,-.059,.086]],6);
    sphere(head,0x9c4c41,0,-.066,.087,.016,.0045,.004,7);
    sphere(head,hair,0,.044,-.026,.091,.087,.107,16);
    sphere(head,hair,0,.075,.011,.081,.052,.081,12);
    sphere(head,hair,0,.003,-.062,.083,.086,.073,12);
    if(pupil || mother) {
      const cy=pupil ? -.061 : -.036, cz=pupil ? -.172 : -.128;
      sphere(head,pupil ? 0xb24e32 : ink,0,cy+.02,cz+.043,.044,.042,.044);
      sphere(head,hair,0,cy,cz,.074,.071,.073,12);
      for(let i=0;i<(pupil?56:20);i++) {
        const a=i*2.4, y=random()*2-1, r=Math.sqrt(1-y*y)*(pupil?.068:.052);
        const size=.017+random()*.018;
        sphere(head,i%3 ? hair : 0x332427,r*cos(a),cy+y*.055,cz+r*sin(a),size,size,size,6);
      }
    } else if(hat) {
      profile(head,hat,[[.026,.17,.178],[.036,.18,.18],[.055,.099,.117],
        [.129,.086,.094],[.144,0,0]],22);
      profile(head,0x794329,[[.054,.102,.119],[.079,.098,.113]],22);
    }
    finish(head);
    return head;
  }

  function blouse(body,{shirt,skin,pupil,mother}) {
    profile(body,skin,[[1.31,.085,.075],[1.405,.051,.056],[1.5,.052,.057,.015]]);
    const fit=mother||pupil;
    profile(body,shirt,[[.881,.19,.148],[.891,.19,.149],[.936,.172,.131],
      [.964,.179,.128,-.003],[1.018,fit?.146:.167,.112],[1.056,fit?.152:.171,.119],
      [1.15,.166,.126,.012],[1.222,.184,.128,.018],[1.295,.193,.108,.003],
      [1.332,.188,.09],[1.358,.142,.077],[1.38,.064,.067]],24,
      (a,y)=>1+.019*cos(7*a+y*9)+.013*sin(11*a-y*8));
    profile(body,pupil?0xd4d3dd:shirt,[[1.361,.087,.083],[1.385,.066,.071],[1.382,.052,.053]]);
    if(pupil) {
      for(const s of sides)
        box(body,cream,s*.042,1.335,.084,.065,.067,.012).rotation.set(-.34,0,s*.42);
      for(let i=0;i<4;i++) sphere(body,0xe8e5ce,0,1.28-i*.07,.131,.006,.006,.005,6);
    }
  }

  function luggage(body,pupil) {
    if(pupil) {
      // Cross-body strap runs over the left shoulder to the right hip.
      const gold=0xc48522, brown=0x80461b;
      cord(body,gold,.016,[[-.119,.878,-.166],[-.03,1.126,-.122],[.103,1.322,-.082],
        [.121,1.37,0],[.095,1.316,.088],[0,1.188,.154],[-.119,1,.092],[-.201,.876,-.088]],28);
      const bag=part(body,"Satchel",-.068,.823,-.172);
      bag.rotation.set(-.14,.26,.19);
      box(bag,brown,0,0,0,.319,.242,.088);
      box(bag,gold,0,0,-.009,.309,.231,.106);
      box(bag,0xe3a135,0,.06,-.064,.318,.132,.022).rotation.x=.075;
      cord(bag,brown,.005,[[-.157,.107,-.075],[-.149,.004,-.08],
        [0,-.003,-.079],[.149,.004,-.08],[.157,.107,-.075]],16);
      for(const s of sides) {
        box(bag,brown,s*.093,-.012,-.082,.021,.104,.01);
        box(bag,brass,s*.093,-.007,-.089,.03,.021,.008);
      }
    } else {
      const cane=0xa66636;
      cord(body,0xc2894e,.008,[[.32,1.074,-.036],[.262,1.218,.078],[.153,1.36,-.012],
        [.176,1.3,-.106],[.245,1.074,-.311]],18);
      const basket=part(body,"Woven tote",.293,.933,-.181);
      basket.rotation.set(-.17,-.21,-.105);
      profile(basket,cane,[[-.17,0,0],[-.156,.067,.123],[-.119,.081,.143],
        [.147,.097,.171],[.159,.087,.162],[.128,.076,.146]],20);
      for(let i=0;i<26;i++) {
        const a=tau*i/26;
        rod(basket,0xc7945e,.003,[.079*sin(a),-.13,.14*cos(a)],[.098*sin(a),.149,.171*cos(a)],5);
      }
      for(let i=0;i<22;i++) {
        const f=i/21,y=lerp(-.118,.148,f),w=lerp(.084,.099,f),d=lerp(.145,.172,f);
        profile(basket,i%3?0xb87e47:0x8e552a,[[y,w,d],[y+.008,w,d]],18);
      }
    }
  }

  function arm(body,s,{skin,shirt,mother}) {
    const upper=part(body,"",s*.183,1.291,0);
    profile(upper,shirt,[[-.179,.073,.078],[-.168,.08,.081],[-.071,.066,.071],
      [.017,.06,.062],[.049,.037,.051],[.057,0,0]],14);
    profile(upper,skin,[[-.294,.037,.04],[-.25,.04,.046],[-.16,.052,.055]]);
    sphere(upper,skin,0,-.293,0,.039,.042,.041,8);
    finish(upper);
    const lower=part(upper,"",0,-.293);
    profile(lower,skin,[[-.244,.024,.028],[-.177,.029,.033],[-.069,.043,.046],[0,.036,.038]],10);
    if(mother) profile(lower,brass,[[-.228,.029,.033],[-.218,.029,.034]]);
    sphere(lower,skin,0,-.274,.003,.026,.055,.038,8);
    for(let i=0;i<4;i++)
      sphere(lower,skin,-s*.008,-.322+.004*Math.abs(i-2),.024-.016*i,.009,.04,.01,6).rotation.z=-s*.19;
    sphere(lower,skin,-s*.013,-.273,.035,.012,.036,.013,6).rotation.x=-.48;
    finish(lower);
    return {upper,lower};
  }

  const thighLength=.426, shinLength=.412, sole=.082;
  function leg(root,s,{pants,skin,pupil,mother}) {
    const thigh=part(root,"Thigh",s*.089,.89);
    profile(thigh,pants||skin,[[-.449,.061,.061],[-.365,.064,.066],[-.18,.068,.067],
      [-.085,.072,.077],[.02,.074,.075]],10);
    sphere(thigh,pants||skin,0,-thighLength,0,.059,.053,.062,8);
    finish(thigh);
    const shin=part(thigh,"Knee",0,-thighLength);
    profile(shin,pants||skin,[[-.422,.038,.045],[-.36,.033,.039],[-.238,.047,.061,-.01],
      [-.137,.057,.072,-.015],[-.045,.049,.051],[0,.055,.055]],10);
    if(pupil) profile(shin,0xe6e4eb,[[-.426,.044,.051],[-.294,.046,.054,-.008],
      [-.254,.05,.065,-.011],[-.248,.053,.069,-.01]]);
    if(pants) profile(shin,pants,[[-.395,.073,.08],[-.369,.077,.078],
      [-.334,.071,.079],[-.105,.075,.085],[.025,.066,.073]],10);
    finish(shin);
    const foot=part(shin,"Foot",0,-shinLength);
    const leather=mother?0x72371b:ink;
    profile(foot,leather,[[-sole,0,0,.045],[-sole,.051,.122,.045],[-.058,.056,.129,.045],
      [-.052,.05,.124,.045]],14);
    profile(foot,mother?skin:0x312a2a,[[-.055,.052,.124,.045],[-.04,.052,.12,.044],
      [-.026,.047,.104,.034],[.009,.041,.067,.008],[.022,.035,.043,0]],14);
    if(mother) for(const z of [.004,.08])
      cord(foot,leather,.012,[[-.049,-.056,z],[-.042,-.01,z],[0,z?.0:.025,z],
        [.042,-.01,z],[.049,-.056,z]],10);
    finish(foot);
    return {s,thigh,shin,foot};
  }

  // Solve the hip/knee angles from ankle targets. During stance the foot
  // moves backward relative to the hips at the exact forward walking speed.
  function step({thigh,shin,foot,s},height,stride,phase,walk) {
    // Both feet carry weight for 6% of a cycle at each handover.
    const f=(phase+(s>0?.53:.03))%1;
    const swing=Math.max(0,(f-.56)/.44);
    const z=lerp(s*.043,stride*(.28-f+smoothstep(swing,0,1)),walk);
    const lift=walk*sin(PI*swing)**2;
    const h=height-sole-.1*lift;
    const bend=Math.acos(clamp((h*h+z*z-thighLength**2-shinLength**2)/(2*thighLength*shinLength),-1,1));
    thigh.position.y=height;
    thigh.rotation.x=-Math.atan2(z,h)-Math.atan2(shinLength*sin(bend),thighLength+shinLength*cos(bend));
    shin.rotation.x=bend;
    foot.rotation.x=.33*lift*(1-swing)-bend-thigh.rotation.x;
  }

  function umbrella(body,color,radius) {
    const canopy=part(body,"Umbrella",-.224,1.015,.194);
    cylinder(canopy,ink,0,.485,0,.008,.008,1);
    cylinder(canopy,0x68472c,0,.024,0,.019,.018,.137);
    profile(canopy,color,[[.76,radius,radius],[.858,radius*.81,radius*.81],
      [.94,radius*.51,radius*.51],[.98,0,0]],32,a=>1+.018*cos(8*a));
    for(let i=0;i<8;i++) {
      const a=i*PI/4,x=sin(a)*radius,z=cos(a)*radius;
      cord(canopy,0x463b37,.004,[[0,.961,0],[.5*x,.926,.5*z],[.8*x,.84,.8*z],[1.025*x,.753,1.025*z]],7);
      rod(canopy,0x463b37,.004,[0,.696,0],[x*.5,.926,z*.5],5);
    }
    finish(canopy);
    return canopy;
  }

  function pedestrian(name,style) {
    const {size=1,mother,pupil,shade,offset=0}=style;
    const root=part(group,name), body=part(root,"Torso");
    root.scale.setScalar(size);
    blouse(body,style);
    if(pupil || mother) luggage(body,pupil);
    finish(body);
    const head=portrait(body,style);
    const arms=sides.map(s=>arm(body,s,style)), legs=sides.map(s=>leg(root,s,style));
    const parasol=shade && umbrella(body,shade,mother?.84:.56);
    const skirt=mother ? profile(root,cotton(),[[.14,.216,.233],[.17,.216,.228],[.29,.214,.212],
      [.44,.207,.185],[.59,.195,.16],[.73,.19,.152],[.82,.188,.146],[.93,.155,.111]],48,
      (a,y)=>1+.044*cos(9*a+3*y)+.027*sin(6*a-5*y)) :
      pupil && profile(root,0x89745d,[[.46,.242,.206],[.485,.238,.203],[.615,.207,.181],
        [.76,.194,.162],[.845,.18,.137],[.929,.15,.117]],64,(a,y)=>1+.058*cos(16*a)*(1.22-y));
    const cloth=skirt && skirt.geometry.attributes.position;
    const rest=cloth && cloth.array.slice();
    const stride=1.09;
    function pose(t,distance,walk,rain,chat=0) {
      const phase=(distance/(stride*size)+offset)%1;
      const beat=cos(tau*phase)*walk, sway=sin(tau*phase)*walk, talk=t*1.65+offset*9;
      const drop=walk*(.057*cos(tau*phase)**2-.013);
      const hip=.895-drop;
      body.position.set(.017*sway,hip-.895,0);
      body.rotation.y=.108*beat+.026*sin(talk);
      body.rotation.x=.021*walk;
      const glance=mother ? -1 : 1;
      const address=chat*(.82+.135*cos(talk));
      head.rotation.set(.022*sin(2*talk)-.26*glance*address,
        glance*address+.094*sin(talk),.039*cos(talk*.72),"YXZ");
      if(parasol) parasol.visible=rain;
      for(let i=0;i<2;i++) {
        const {upper,lower}=arms[i],s=sides[i];
        const lift=parasol && rain && s===-1;
        const carry=mother && s===1;
        const strap=pupil && s===-1;
        const gesture=style.speaker && s===-1 ? .5+.5*sin(talk) : 0;
        upper.rotation.x=lift ? .11 : carry ? -.08-.1*beat : .122-s*beat*(strap?.19:.32)-gesture*.37;
        upper.rotation.z=s*(carry?.23:strap?.19:.117);
        lower.rotation.x=lift ? -1.78 : carry ? -.53 : -.29-.066*sin(talk)-gesture*1.64;
        lower.rotation.z=-s*.12;
        step(legs[i],hip,stride,phase,walk);
      }
      if(cloth) {
        // The hem swings out over each advancing shin. Keep the waistband
        // close to the moving torso, even while the skirt is flaring.
        const bends=legs.map(({thigh,shin})=>{
          const a=thigh.rotation.x,b=a+shin.rotation.x;
          const knee=.895-thighLength*cos(a),z=-thighLength*sin(a);
          return y=>y>knee ? z*clamp((.895-y)/(.895-knee),0,1) : z-(knee-y)*Math.tan(b);
        });
        for(let i=0;i<cloth.count;i++) {
          const k=3*i,x=rest[k],y=rest[k+1],z=rest[k+2];
          const hem=1-smoothstep(y,.16,.9), side=clamp(.5+x*4,0,1);
          const a=bends[0](y), b=bends[1](y);
          const kick=.66*lerp(a,b,side)+.34*lerp(Math.min(a,b),Math.max(a,b),smoothstep(z,-.1,.1));
          cloth.setXYZ(i,x+.009*sway*(1-hem),y+hip-.895,
            z*(1+.11*hem*walk)+.8*kick-.01*sway*hem);
        }
        cloth.needsUpdate=true;
        skirt.geometry.computeVertexNormals();
      }
    }
    return {root,pose};
  }

  const blue=0x577da5, chrome=0xa9b8b8, engine=0x4e5053;
  function scooter(name,paint,parked) {
    const root=part(group,name);
    const frame=part(root);
    const wheels=[];
    function wheel(z) {
      const hub=part(root,"Wheel",0,.244,z);
      wheels.push(hub);
      function tyre(color,r,bore,n) {
        mesh(hub,color,new T.TorusGeometry(r,bore,n,32)).rotation.y=PI/2;
      }
      tyre(rubber,.191,.053,12);
      tyre(engine,.151,.018,8);
      tyre(chrome,.138,.007,6);
      for(const s of sides) {
        const disc=cylinder(hub,chrome,s*.036,0,0,.102,.102,.008,24);
        disc.rotation.z=PI/2;
        for(let i=0;i<10;i++) {
          const a=tau*i/10;
          cylinder(hub,engine,s*.042,.083*sin(a),.083*cos(a),.008,.008,.005,6).rotation.z=PI/2;
        }
      }
      for(let i=0;i<6;i++) {
        const a=tau*i/6;
        rod(hub,engine,.017,[0,0,0],[0,.143*sin(a),.143*cos(a)]);
      }
      cylinder(hub,engine,0,0,0,.049,.049,.16,16).rotation.z=PI/2;
      finish(hub);
    }
    wheel(-.641);
    wheel(.641);
    // Moulded panels run over the engine, below the saddle and up the
    // steering column. A swept footwell keeps the step-through open.
    profile(frame,paint,[[.242,.119,.182,-.185],[.35,.174,.339,-.319],[.465,.204,.387,-.411],
      [.562,.225,.428,-.435],[.628,.211,.427,-.448],[.694,.18,.365,-.416],[.701,0,0,-.415]],24);
    profile(frame,ink,[[.636,.18,.378,-.425],[.677,.199,.388,-.428],[.708,.209,.384,-.436],
      [.762,.181,.364,-.447],[.786,.119,.258,-.448],[.788,0,0,-.448]],24).rotation.x=.077;
    profile(frame,engine,[[.155,.125,.246,.056],[.19,.166,.34,.075],
      [.249,.175,.369,.073],[.262,0,0,.073]],18);
    profile(frame,paint,[[.207,.152,.096,.317],[.279,.178,.105,.36],[.547,.19,.118,.472],
      [.727,.205,.117,.459],[.824,.189,.104,.423],[.855,.086,.075,.405]],20);
    profile(frame,engine,[[.25,.148,.066,.288],[.56,.171,.083,.433],
      [.725,.177,.09,.423],[.818,.153,.102,.413]],18);
    for(const s of sides) {
      cord(frame,chrome,.009,[[.175*s,.231,-.158],[.178*s,.23,.265],
        [.187*s,.405,.42],[.208*s,.72,.44],[.184*s,.821,.405]],14);
      cord(frame,chrome,.007,[[s*.122,.484,-.105],[s*.222,.562,-.364],
        [s*.181,.598,-.688],[s*.115,.625,-.808]],12);
      rod(frame,chrome,.021,[s*.077,.25,.641],[s*.077,.661,.463]);
      rod(frame,engine,.029,[s*.077,.259,.641],[s*.077,.423,.57]);
      rod(frame,engine,.018,[s*.135,.245,-.641],[s*.155,.54,-.48]);
      for(let j=0;j<10;j++)
        mesh(frame,chrome,new T.TorusGeometry(.026,.005,5,10),s*(.138+j*.001),.302+j*.017,-.61+j*.009).rotation.x=1.99;
      // Mirror stalks, grips, cables, brake levers and indicator lenses.
      cord(frame,rubber,.015,[[0,.932,.395],[s*.188,.965,.373],[s*.325,.951,.291]]);
      rod(frame,ink,.023,[s*.224,.96,.344],[s*.342,.95,.284]);
      rod(frame,chrome,.006,[s*.208,.969,.371],[s*.333,.969,.345]);
      cord(frame,0x25282b,.008,[[s*.157,.972,.37],[s*.202,1.101,.38],[s*.306,1.182,.401]]);
      sphere(frame,rubber,s*.314,1.2,.399,.064,.053,.026).rotation.y=-s*.36;
      sphere(frame,chrome,s*.314,1.201,.387,.058,.046,.023).rotation.y=-s*.36;
      sphere(frame,0xe68c32,s*.151,.923,.47,.035,.023,.037);
      sphere(frame,0xe6842c,s*.121,.568,-.808,.031,.023,.024);
    }
    profile(frame,paint,[[.41,.054,.21,.642],[.469,.081,.204,.629],
      [.515,.075,.126,.623],[.538,0,0,.606]],18);
    sphere(frame,engine,0,.285,-.39,.169,.126,.271,14);
    sphere(frame,chrome,-.158,.268,-.476,.052,.109,.239,14);
    rod(frame,engine,.064,[.155,.218,-.301],[.155,.303,-.811],14);
    rod(frame,chrome,.067,[.155,.237,-.406],[.155,.296,-.779],14);
    rod(frame,ink,.022,[.155,.305,-.807],[.155,.314,-.847]);
    cylinder(frame,engine,0,.88,.4,.054,.054,.145);
    sphere(frame,paint,0,.943,.421,.19,.105,.119,16);
    sphere(frame,chrome,0,.949,.511,.106,.08,.048,16);
    sphere(frame,cream,0,.947,.529,.094,.069,.043,16);
    sphere(frame,rubber,0,.976,.345,.098,.056,.049);
    sphere(frame,0xb4c3b9,0,.987,.335,.087,.05,.046);
    box(frame,rubber,0,.484,-.862,.188,.263,.034).rotation.x=.24;
    box(frame,0xd4dce4,0,.445,-.889,.162,.09,.011).rotation.x=.24;
    box(frame,0x913329,0,.586,-.863,.176,.087,.045);
    sphere(frame,0xd32f25,0,.588,-.879,.086,.042,.026);
    cord(frame,engine,.018,[[-.17,.627,-.636],[-.18,.74,-.792],[0,.765,-.849],[.18,.74,-.792],[.17,.627,-.636]],14);
    if(parked) {
      rod(frame,rubber,.015,[.14,.222,-.21],[.294,-.026,-.289]);
      box(frame,rubber,.291,-.023,-.29,.055,.014,.078);
      frame.rotation.z=.092;
    } else courierRider(frame);
    finish(frame);
    if(parked) {
      const shell=frame.children.find(o=>o.isMesh);
      shell.material=shell.material.clone();
      shell.material.roughness=.54;
      shell.material.metalness=.16;
    }
    return {root,wheels};
  }

  function courierRider(frame) {
    const rider=part(frame,"",0,-.125,-.205);
    const style={skin:0xa05d40,shirt:0x28746e,hair:ink};
    blouse(rider,style);
    const head=portrait(rider,style);
    sphere(head,0x234f4d,0,.04,-.015,.127,.144,.146,16);
    sphere(head,0x393e41,0,.011,.072,.126,.087,.094,16);
    profile(rider,0xe7d987,[[1.103,.174,.13,.012],[1.14,.174,.132,.013]],16);
    for(const s of sides) {
      const knee=[s*.182,.603,.148],elbow=[s*.235,.951,.025];
      rod(frame,0x364052,.091,[s*.084,.772,-.202],knee,12);
      sphere(frame,0x364052,...knee,.09,.092,.087);
      rod(frame,0x364052,.066,knee,[s*.119,.328,.085],12);
      sphere(frame,ink,s*.119,.302,.13,.06,.053,.14);
      rod(frame,style.shirt,.064,[s*.156,1.175,-.201],elbow,12);
      sphere(frame,style.skin,...elbow,.046,.048,.045,10);
      rod(frame,style.skin,.044,elbow,[s*.277,.969,.319]);
      sphere(frame,rubber,s*.277,.969,.319,.058,.041,.046);
    }
    box(frame,0x9a4422,0,.964,-.655,.449,.372,.398);
    box(frame,0xc86434,0,1.15,-.655,.46,.045,.41);
    for(const s of sides) box(frame,cream,s*.127,.968,-.655,.029,.422,.424);
  }

  const [parkX,parkZ]=layout.parking||[-439.7,-159.9];
  const blocks=[{x:parkX,z:parkZ,yaw:1.50,w:.72,d:1.91}];
  const parked=scooter("Parked scooter",blue,true).root;
  const courier=scooter("Courier",0xb2482e,false);
  function place(node,x,z,yaw,pavement=true) {
    node.position.set(x,ground(x,z)+(pavement?.11:0),z);
    const dx=.62*sin(yaw), dz=.62*cos(yaw);
    const rise=ground(x+dx,z+dz)-ground(x-dx,z-dz);
    node.rotation.set(pavement && node!==parked ? 0 : -Math.atan2(rise,1.24),yaw,0,"YXZ");
  }
  place(parked,blocks[0].x,blocks[0].z,blocks[0].yaw);

  const mother=pedestrian("Mother",{mother:true,skin:0x9c5034,shirt:0xa3462c,hair:0x211c1a,shade:0x536e69});
  const pupil=pedestrian("Pupil",{pupil:true,skin:0x945033,shirt:0xeceaf2,hair:0x201818,size:.788,offset:.49});
  const friends=[
    pedestrian("Neighbour",{skin:0xbe7041,hair:ink,shirt:0x3c736e,pants:0x3d3b39,size:1.048,offset:.33,speaker:true}),
    pedestrian("Shopkeeper",{skin:0x693522,hair:0x6a5751,shirt:0xe2bc7d,pants:0x43556b,size:.954,offset:.75,hat:0xc8995a})
  ];
  place(friends[0].root,-432.44,-159.41+(layout.chatOffset||0),1.82);
  place(friends[1].root,-431.24,-159.58+(layout.chatOffset||0),-1.89);
  const visitors=[
    pedestrian("Market visitor",{skin:0x6e3c2b,hair:ink,shirt:0x69556e,pants:0xb49b77,size:.977,shade:0x974736}),
    pedestrian("School visitor",{skin:0xb37145,hair:ink,shirt:0x54779a,pants:0x3b4146,size:1.08,hat:0xaf8758,shade:0x32405c})
  ];

  function street(name,axis) {
    return explorerPath(data.roads.filter(r=>r.name===name)
      .flatMap(r=>r.points).sort((a,b)=>a[axis]-b[axis]));
  }
  const market=street("Market Street",0), school=street("School Lane",1);
  function pavement(path,x,z,side) {
    const p=path.nearest(x,z);
    return [p.x+3.8*side*cos(p.yaw),p.z+3.8*side*sin(p.yaw)];
  }
  function route(points,closed=false) {
    const curve=new T.CatmullRomCurve3(points.map(([x,z])=>new T.Vector3(x,0,z)),closed);
    curve.arcLengthDivisions=560;
    const length=curve.getLength();
    function at(distance) {
      const t=distance/length, {x,z}=curve.getPointAt(t), dir=curve.getTangentAt(t);
      return {x,z,yaw:Math.atan2(dir.x,dir.z)};
    }
    return {length,at};
  }
  const schoolRun=route([[-440.5,-166.725],[-437,-166.52],[-431,-166.12],[-429,-166.01],
    [-428,-166.22],[-427.37,-166.9],pavement(school,-424,-170,1),
    pavement(school,-423,-181,1),pavement(school,-418,-247,1)]);
  const walks=[
    route([pavement(market,-474,-129,1),pavement(market,-432,-135,1)]),
    route([pavement(school,-422,-211,-1),pavement(school,-425,-143,-1)])
  ];

  // The courier rides a continuous loop, with broad U turns at the ends
  // of Market Street beyond the walk. No timed despawn in the field of view.
  function deliveryRoute() {
    const start=market.nearest(-544,-117).along, end=market.nearest(-336,-142).along;
    const points=[];
    for(const s of [1,-1]) {
      const a=s>0?start:end,b=s>0?end:start;
      for(let d=a;s*(d-b)<0;d+=s*6) {
        const p=market.at(d);
        points.push([p.x+1.51*s*cos(p.yaw),p.z+1.51*s*sin(p.yaw)]);
      }
      const p=market.at(b);
      for(let i=0;i<8;i++) {
        const angle=p.yaw-PI*i/8;
        points.push([p.x+1.51*s*cos(angle),p.z+1.51*s*sin(angle)]);
      }
    }
    return route(points,true);
  }
  const delivery=deliveryRoute();

  // Integrate a short speed ramp at each end of the run. The two
  // semicircles are 1.51 m in radius, so the courier corners at walking pace.
  function ride(seconds) {
    const slow=1.85, cruise=5.1, ramp=2.5, coast=1.45;
    const half=delivery.length/2, duration=(half+(cruise-slow)*(2*coast+ramp))/cruise;
    const leg=Math.floor(seconds/duration), t=seconds%duration;
    const u=Math.min(t,duration-t);
    const rising=clamp(u-coast,0,ramp);
    courier.speed=slow+(cruise-slow)*rising/ramp;
    const d=slow*u+(cruise-slow)*(rising**2/(2*ramp)+Math.max(0,u-coast-ramp));
    const distance=leg*half+(t>duration/2 ? half-d : d)-1.51*PI/2;
    const p=delivery.at(distance%delivery.length);
    place(courier.root,p.x,p.z,p.yaw,false);
    courier.root.rotation.z=.2*(1-smoothstep(u,.91,1.66));
    for(const wheel of courier.wheels) wheel.rotation.x=distance/.244;
  }

  // Allow a second at each end for acceleration and deceleration. Two
  // seconds to turn back keeps shoulders, feet and luggage together.
  function stroll(path,seconds,speed) {
    const duration=path.length/speed+1, half=duration+2;
    const elapsed=seconds%(half*2), back=elapsed>=half;
    const t=elapsed%half, remaining=Math.max(0,duration-t);
    const d=t<1 ? .5*t*t*speed : remaining<1 ? path.length-.5*remaining*remaining*speed : (t-.5)*speed;
    const frame=path.at(back ? path.length-d : d);
    const turn=(back ? 1 : 0)+smoothstep(t,duration,half);
    return {...frame,turn:turn*PI,distance:(back?path.length:0)+d,walk:Math.min(t,1,remaining)};
  }

  function update(seconds,rain) {
    const t=Math.max(0,seconds), run=stroll(schoolRun,Math.max(0,t-4),.96);
    const chat=1-smoothstep(t,3.8,5.4)+.74*smoothstep(sin(t*.76),.59,1)*smoothstep(t,7,9);
    for(const [actor,s] of [[mother,1],[pupil,-1]]) {
      const x=run.x+s*.375*cos(run.yaw), z=run.z-s*.375*sin(run.yaw);
      const facing=chat*cos(run.turn);
      place(actor.root,x,z,run.yaw+run.turn-s*.17*facing);
      actor.pose(t,run.distance,run.walk,rain,facing);
    }
    for(const friend of friends) friend.pose(t,0,0,rain,.27);
    visitors.forEach((v,i)=>{
      const p=stroll(walks[i],t+13+25*i,1.03+.16*i);
      place(v.root,p.x,p.z,p.yaw+p.turn);
      v.pose(t,p.distance,p.walk,rain);
    });
    ride(t+11);
  }

  function midpoint(a,b) {
    const p=a.root.position, q=b.root.position;
    return {x:(p.x+q.x)/2,z:(p.z+q.z)/2};
  }
  function sources() {
    const {root,speed}=courier, {x,z}=root.position, yaw=root.rotation.y;
    return {
      motor:{x,z,speed,vx:speed*sin(yaw),vz:speed*cos(yaw)},
      family:midpoint(mother,pupil),
      neighbours:midpoint(...friends)
    };
  }
  update(0,false);
  return {group,blocks,update,sources};
};
