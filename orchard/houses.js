// The survey locates the doors, gates and walls. The joinery, furnishings and
// later additions are imagined for a walk at eye level. +Z faces the street.
globalThis.orchardHouses = function(T, kit, data, ground) {
  const {box, cylinder, sphere, beam, mesh} = kit;
  const group = new T.Group(), blocks = [], random = kit.random(514);
  const pi = Math.PI, sides = [-1,1], choose = a => a[Math.floor(a.length*random())];
  const ivory = "#fff4d8", white = "#f4f2e7", stone = "#a39d8b", teal = "#1e5954",
    wood = "#794834", dark = "#29292a", ochre = "#edb96e", iron = "#484538";
  function frame(parent,x,y,z,yaw=0) {
    const f = new T.Group();
    f.position.set(x,y,z);
    f.rotation.y = yaw;
    parent.add(f);
    return f;
  }
  function obstacle(parent,x,z,w,d) {
    const p = parent.localToWorld(new T.Vector3(x,0,z));
    const yaw = new T.Euler().setFromRotationMatrix(parent.matrixWorld,"YXZ").y;
    blocks.push({x:p.x,z:p.z,yaw,w,d});
  }
  function surface(parent,color,triangles) {
    const g = new T.BufferGeometry();
    g.setAttribute("position",new T.Float32BufferAttribute(triangles.flat(),3));
    return mesh(parent,color,g);
  }
  function tube(parent,color,points,r,n=10) {
    const curve = new T.CatmullRomCurve3(points.map(p => new T.Vector3(...p)));
    return mesh(parent,color,new T.TubeGeometry(curve,n,r,6,false));
  }
  function ring(parent,color,x,y,z,r,wire,n=32) {
    return mesh(parent,color,new T.TorusGeometry(r,wire,6,n),x,y,z);
  }
  function pier(f,x,h=1.65,w=.34,color=ivory) {
    box(f,color,x,h/2-.07,0,w,h+.14,w);
    box(f,stone,x,h-.025,0,w+.024,.052,w+.024);
    box(f,white,x,h+.037,0,w+.098,.08,w+.098);
    obstacle(f,x,0,w,w);
  }
  function plate(f,x,y,z,text,yaw=0) {
    const p = frame(f,x,y,z,yaw);
    const w = text.length===1 ? .255 : .32;
    box(p,"#726f63",0,0,0,w+.018,.327,.032);
    kit.sign(p,text,0,0,.018,w,.311,{bg:"#fffdf1",ink:"#152b35",font:"bold 88px Georgia",border:"#314c51"});
    for (const s of sides) sphere(p,iron,s*(w/2-.023),0,.021,.006,.006,.005,6);
  }
  function boundary(f,a,b,h,color) {
    const x=(a+b)/2,w=b-a;
    box(f,color,x,h/2-.1,0,w,h+.2,.21);
    box(f,stone,x,h-.05,0,w,.045,.243);
    box(f,ivory,x,h+.016,0,w,.085,.29);
    obstacle(f,x,0,w,.24);
  }

  // Irregular, bevelled pieces set into a dark mortar bed.
  function plinth(f,a,b,h) {
    const palette = ["#4c4844","#534f4a","#57544a","#635d50","#6e6458","#454445"];
    box(f,"#393733",(a+b)/2,h/2-.05,.024,b-a,h+.1,.071);
    for(let i=0;i<3;i++) {
      const row = h/3;
      for(let x=a;x<b-.018;) {
        const w=Math.min(b-x,.19+random()*.34);
        const rock = [], y=i*row, z=.074+random()*.026;
        const outline = [[0,.22],[.17,0],[.83,0],[1,.21],[1,.75],[.79,1],[.18,1],[0,.8]]
          .map(([u,v]) => [x+.004+u*(w-.008),y+.004+v*(row-.008)+random()*.019-.009,.056]);
        for(let j=0;j<outline.length;j++) {
          const p=outline[j],q=outline[(j+1)%outline.length];
          const bevel=([u,v])=>[.89*u+.11*(x+w/2),.89*v+.11*(y+row/2),z];
          const r=bevel(p),s=bevel(q);
          rock.push(p,q,r,r,q,s,r,s,[x+w/2,y+row/2,z+.011]);
        }
        surface(f,choose(palette),rock);
        x+=w;
      }
    }
  }

  function planter(f,x,y,z,size,hanging=false) {
    const p=frame(f,x,y,z);
    p.scale.setScalar(size);
    cylinder(p,hanging ? "#996734" : "#b56241",0,.215,0,.233,.15,.43,18);
    cylinder(p,hanging ? "#85552b" : "#cf835b",0,.407,0,.255,.253,.061,18);
    cylinder(p,"#493c26",0,.441,0,.227,.227,.014,18);
    for(const level of [.06,.364]) cylinder(p,"#96462a",0,level,0,.16+.2*level,.16+.2*level,.018,18);
    if(hanging) {
      for(let i=0;i<3;i++) beam(p,iron,[.232*Math.sin(i*2*pi/3),.4,.232*Math.cos(i*2*pi/3)],[0,1.29,0],.011);
      for(let i=0;i<9;i++) ring(p,"#c28b56",0,.04*i+.04,0,.164+.0074*i,.012,16).rotation.x=pi/2;
    }
    for(let i=0;i<26;i++) {
      const a=i*2.39, h=.36+random()*.47, spread=.07+random()*(hanging ? .48 : .31);
      const leaf=[],vein=[];
      const at = (u,s=0) => {
        const r=.063+spread*u, w=.062*s*Math.sin(pi*u);
        return [r*Math.cos(a)-w*Math.sin(a),.432+h*u-(hanging ? .93 : .23)*u**2-.013*Math.abs(s),
                r*Math.sin(a)+w*Math.cos(a)];
      };
      for(let k=0;k<6;k++) for(const s of sides) {
        const u=k/6,v=(k+1)/6;
        leaf.push(at(u),at(u,s),at(v),at(v),at(u,s),at(v,s));
        vein.push(at(u,s),at(v,s),at(v,.87*s),at(u,s),at(v,.87*s),at(u,.87*s));
      }
      surface(p,choose(["#416119","#709831","#486e26","#30581f","#617e22"]),leaf);
      if(!hanging) surface(p,"#d4b947",vein);
    }
  }

  function windowAt(f,x,open=false,color=teal) {
    const w=frame(f,x,0,0);
    if(!open) box(w,"#152827",0,1.736,.021,1.19,1.52,.05);
    box(w,ivory,0,.96,.04,1.44,.108,.325);
    box(w,stone,0,.901,.042,1.29,.032,.24);
    box(w,color,0,2.52,.031,1.35,.105,.17);
    box(w,color,0,2.183,.03,1.16,.045,.094);
    for(const s of sides) {
      box(w,color,.608*s,1.755,.036,.086,1.485,.17);
      box(w,color,.207*s,2.345,.023,.034,.287,.058);
      const leaf=frame(w,.624*s,1.747,.117,-s*(open ? .083+random()*.22 : .094));
      const paint= s===-1 ? color : "#296361";
      for(const edge of sides) box(leaf,paint,s*(.302+edge*.262),0,0,.071,1.49,.065);
      for(const h of [-.676,0,.676]) box(leaf,paint,s*.302,h,0,.488,.128,.064);
      for(let i=0;i<15;i++) {
        if(i===7) continue;
        box(leaf,paint,s*.302,(i-7)*.083,0,.491,.032,.103).rotation.x=.737;
      }
      for(const y of [-.542,.54]) {
        cylinder(leaf,iron,0,y,.034,.014,.014,.109,8);
        box(leaf,iron,s*.095,y,.037,.19,.021,.01);
      }
      if(open) {
        for(const y of [-.621,.621]) box(leaf,"#548782",s*.302,y,.04,.488,.018,.024);
        for(const u of [.071,.532]) box(leaf,"#376f69",s*u,0,.039,.017,1.26,.025);
        box(w,"#386e66",.55*s,1.756,.066,.029,1.478,.165);
        box(w,ivory,.62*s,1.78,-.08,.111,1.595,.178);
      }
    }
    if(open) {
      box(w,ivory,0,2.619,.044,1.478,.077,.24);
      box(w,"#488478",0,2.563,.138,1.409,.04,.052);
      box(w,"#31584b",0,1.043,.061,1.192,.042,.147);
    }
    if(!open) {
      for(let i=-1;i<=1;i++) box(w,color,i*.31,1.58,.067,.039,1.151,.041);
      for(let i=0;i<2;i++) box(w,ivory,0,1.345+i*.456,.065,1.138,.034,.048);
    }
  }
  function door(f,color) {
    box(f,wood,0,1.34,.016,1.284,2.427,.065);
    for(const s of sides) {
      box(f,color,.623*s,1.343,.061,.116,2.44,.183);
      for(const y of [.688,1.665]) {
        box(f,"#532d22",s*.262,y,.061,.427,.803,.062);
        box(f,"#915138",s*.262,y,.083,.355,.726,.047);
      }
    }
    box(f,color,0,2.154,.072,1.187,.09,.13);
    box(f,color,0,2.576,.068,1.466,.121,.189);
    box(f,"#192524",0,2.355,.058,1.12,.314,.043);
    for(let i=-3;i<=3;i++) box(f,color,.145*i,2.355,.097,.032,.323,.044);
    box(f,iron,.489,1.115,.092,.057,.243,.052);
    sphere(f,"#d6a564",.489,1.147,.151,.044,.044,.049);
    box(f,stone,0,.142,.118,1.43,.284,.598);
    box(f,ivory,0,.096,.521,1.605,.193,.31);
  }

  // A pierced timber fringe. Both holes and scallops cast shadows on the plaster.
  function lace(f,a,b,y,z) {
    const motif=new T.Shape();
    motif.moveTo(-.112,0);
    motif.lineTo(-.112,-.087);
    motif.quadraticCurveTo(-.09,-.158,-.054,-.114);
    motif.quadraticCurveTo(-.054,-.177,0,-.196);
    motif.quadraticCurveTo(.054,-.177,.054,-.114);
    motif.quadraticCurveTo(.09,-.158,.112,-.087);
    motif.lineTo(.112,0);
    motif.closePath();
    for(const x of [-.079,.079,0]) {
      const hole=new T.Path();
      hole.absarc(x,-.073,x===0 ? .032 : .013,0,pi*2,true);
      motif.holes.push(hole);
    }
    const cutout=new T.Path();
    cutout.moveTo(0,-.115);
    cutout.lineTo(.015,-.139);
    cutout.lineTo(0,-.162);
    cutout.lineTo(-.015,-.139);
    cutout.closePath();
    motif.holes.push(cutout);
    const geometry=new T.ShapeGeometry(motif,4),n=Math.ceil((b-a)/.224);
    for(let i=0;i<n;i++) mesh(f,white,geometry,a+(b-a)*(i+.5)/n,y,z).scale.x=(b-a)/(.224*n);
  }
  function column(f,x,z) {
    box(f,white,x,.488,z,.245,.916,.245);
    cylinder(f,white,x,1.772,z,.07,.092,1.687,16);
    for(const [y,r,h] of [[.9,.16,.098],[1,.113,.09],[1.08,.099,.042],[2.36,.083,.062],
      [2.431,.098,.049],[2.5,.117,.086],[2.612,.148,.143]]) cylinder(f,ivory,x,y,z,r,r,h,16);
    box(f,white,x,2.76,z,.218,.36,.218);
    for(const s of sides) {
      beam(f,white,[x,2.407,z],[x+.491*s,2.906,z],.05,.082);
      ring(f,white,x+.194*s,2.735,z,.088,.023,12);
    }
    obstacle(f,x,z,.245,.245);
  }

  // Each sheet has a profiled leading edge. The veranda projects farther
  // than the enclosed rooms, with a shallower second pitch at the joint.
  function canopy(f,a,b,front,back,low,high,finish) {
    const count=Math.ceil((b-a)/.83),dx=(b-a)/count;
    const palette=finish ? [1.12,1.26,1.21,1.16,1.38].map(t=>new T.Color(finish).multiplyScalar(t).getHex()) :
      ["#a34235","#b95042","#b24b3e","#ab4639","#c1614c"];
    for(let i=0;i<count;i++) {
      const points=[];
      function at(j,t) {
        return [a+dx*(i+j/48),low+(high-low)*t+.019*Math.cos(pi*j/3),front+(back-front)*t];
      }
      for(let j=0;j<48;j++) points.push(at(j,0),at(j+1,0),at(j+1,1),at(j,0),at(j+1,1),at(j,1));
      surface(f,choose(palette),points);
      for(const t of [.09,.55,.95]) {
        const [x,y,z]=at(6,t);
        cylinder(f,"#6e4537",x,y+.004,z,.014,.014,.016,6);
      }
      beam(f,wood,at(0,0).map((v,j)=>j===1?v-.092:v),at(0,1).map((v,j)=>j===1?v-.092:v),.077,.127);
    }
    const center=(a+b)/2;
    box(f,ivory,center,(low+high)/2-.104,(front+back)/2,b-a,.092,
      Math.hypot(high-low,front-back)).rotation.x=Math.atan2(high-low,front-back);
    box(f,ivory,center,low-.14,front-.099,b-a,.176,.127);
    box(f,stone,center,low-.06,front-.099,b-a,.031,.149);
    for(const x of [a,b]) beam(f,ivory,[x,low-.098,front],[x,high-.098,back],.079,.184);
  }

  function bicycle(f) {
    const bike=frame(f,-2.696,.113,.487,.065);
    const tire=bike.localToWorld(new T.Vector3());
    bike.position.y+=ground(tire.x,tire.z)-f.position.y;
    obstacle(bike,0,0,1.88,.518);
    bike.rotation.x=-.133;
    const steel="#b3b4ac", paint="#245454", tyre="#272526";
    function wheel(x,yaw) {
      const axle=frame(bike,x,.35,0,yaw);
      ring(axle,tyre,0,0,0,.329,.024,48);
      ring(axle,steel,0,0,0,.301,.014,48);
      cylinder(axle,steel,0,0,0,.036,.036,.16).rotation.x=pi/2;
      for(let i=0;i<32;i++) {
        const a=i*pi/16;
        beam(axle,steel,[0,0,i%2 ? .047 : -.047],[.302*Math.sin(a),.302*Math.cos(a),0],.0032);
      }
      const guard=[];
      for(let i=0;i<=12;i++) {
        const a=-.9+i*.21;
        guard.push([.386*Math.sin(a),.386*Math.cos(a),0]);
      }
      tube(axle,paint,guard,.021,25);
      for(const s of sides) {
        beam(axle,steel,[0,0,.068*s],[.377,.046,.023*s],.009);
        beam(axle,paint,[0,0,.066*s],[x<0 ? .144 : -.315,x<0 ? .418 : .462,.038*s],.022);
      }
    }
    wheel(-.547,.347);
    wheel(.549,0);
    for(const s of sides) {
      beam(bike,paint,[.055,.292,.036*s],[.549,.35,.066*s],.022);
      beam(bike,iron,[.549,.35,.075*s],[.674,.819,.098*s],.011);
      beam(bike,iron,[.273,.812,.095*s],[.875,.812,.095*s],.013);
    }
    for(let i=0;i<7;i++) beam(bike,iron,[.281+.096*i,.815,-.099],[.281+.096*i,.815,.099],.011);
    beam(bike,paint,[.048,.282,0],[.227,.952,0],.045);
    beam(bike,paint,[-.421,.717,0],[-.343,1.009,0],.046);
    for(const t of [0,.16]) tube(bike,paint,[[-.411+t*.27,.75+t,0],[-.154,.408+t,0],[.069,.299+t,0]],.02);
    beam(bike,steel,[.214,.862,0],[.251,1.037,0],.032);
    sphere(bike,"#602e1c",.257,1.046,0,.152,.051,.097);
    sphere(bike,"#79462e",.163,1.049,0,.116,.032,.056);
    beam(bike,steel,[-.369,.928,0],[-.322,1.143,0],.028);
    for(const s of sides) {
      tube(bike,steel,[[-.322,1.142,0],[-.37,1.168,.11*s],[-.331,1.179,.21*s],[-.19,1.182,.271*s]],.014);
      beam(bike,tyre,[-.308,1.18,.226*s],[-.174,1.187,.28*s],.033);
      tube(bike,tyre,[[-.296,1.16,.228*s],[-.438,.969,.15*s],[-.4,.797,.025*s]],.005);
      beam(bike,steel,[.051,.292,.103*s],[.168*s+.051,.29+.103*s,.113*s],.021);
      box(bike,iron,.168*s+.051,.295+.103*s,.171*s,.089,.028,.124);
      beam(bike,tyre,[.051,.292+.087*s,.087],[.549,.35+.041*s,.087],.011);
    }
    ring(bike,steel,.051,.292,.087,.092,.012);
    ring(bike,steel,.549,.35,.087,.041,.009);
    // Woven rattan basket with a rolled edge and two steel stays.
    const basket=frame(bike,-.606,.826,.029,.21);
    for(const s of sides) beam(basket,iron,[.026,0,.146*s],[.237,.144,.068*s],.013);
    cylinder(basket,"#88532e",0,.125,0,.206,.149,.245,18).scale.x*=.837;
    cylinder(basket,"#4f351d",0,.247,0,.199,.199,.009,18).scale.x*=.837;
    for(let i=0;i<13;i++) {
      const rim=ring(basket,i%2 ? "#b6824c" : "#b98b57",0,.02*i+.005,0,.154+.0049*i,i===12 ? .013 : .0065,20);
      rim.rotation.x=pi/2;
      rim.scale.x=.837;
    }
    for(let i=0;i<24;i++) {
      const a=i*pi/12;
      beam(basket,"#8c5c37",[.128*Math.sin(a),0,.157*Math.cos(a)],[.18*Math.sin(a),.245,.213*Math.cos(a)],.009);
    }
  }

  function sittingRoom(f) {
    box(f,"#624334",0,1.6,-2.95,6.12,3,.12);
    box(f,"#68412e",0,.856,-.599,1.497,.082,.603);
    for(const s of sides) box(f,"#542d1a",s*.638,.524,-.541,.082,.658,.082);
    for(let i=-5;i<=5;i++) box(f,"#8e5432",i*.106,1.007,-.858,.033,.661,.036);
    box(f,wood,0,1.34,-.856,1.194,.098,.064);
    planter(f,-.09,.901,-.48,.591);
    beam(f,dark,[.312,3,-.33],[.312,2.1,-.33],.017);
    const lamp=frame(f,.312,1.967,-.33);
    cylinder(lamp,dark,0,.116,0,.041,.045,.089,8);
    for(let i=0;i<16;i++) {
      const a=pi*i/8;
      beam(lamp,"#995427",[.062*Math.sin(a),.108,.062*Math.cos(a)],[.219*Math.sin(a),-.101,.219*Math.cos(a)],.009);
    }
    for(let i=0;i<8;i++) ring(lamp,"#d49048",0,.107-i*.03,0,.061+i*.022,.009,16).rotation.x=pi/2;
    sphere(lamp,new T.MeshBasicMaterial({color:"#ffdc96"}),0,-.132,0,.052,.082,.052);
  }
  function wicket(f,x,z,yaw) {
    const gate=frame(f,x,.156,z,yaw);
    for(const d of sides) box(gate,white,d*.505,.645,0,.076,1.29,.082);
    for(const y of [.123,.938]) box(gate,white,0,y,0,.977,.083,.061);
    for(let i=-4;i<=4;i++) {
      const h=1.154+.0059*i*i;
      box(gate,white,i*.101,h/2,0,.038,h,.037);
    }
    for(let i=-5;i<5;i++) beam(gate,white,[i*.1,1.139+.0059*i*i,0],[(i+1)*.1,1.139+.0059*(i+1)**2,0],.061,.071);
    for(const y of [.123,.938]) cylinder(gate,iron,.542,y,0,.02,.02,.095,8);
    obstacle(gate,0,0,1.063,.093);
  }

  // The straight public footway meets a slightly oblique house wall.
  function paving(parent,[left,back],[right,end]) {
    const n=Math.ceil((right-left)/.73);
    function point(i,t) {
      const x=left+(right-left)*i/n, rear=back+(end-back)*i/n;
      const z=rear+(-168.032-rear)*t;
      return [x,ground(x,z)+.114,z];
    }
    for(let i=0;i<n;i++) {
      const a=point(i,0),b=point(i+1,0),c=point(i,1),d=point(i+1,1);
      surface(parent,choose(["#948c7b","#a29a8c","#a49b88","#998f7f"]),[a,c,b,c,d,b]);
      beam(parent,"#746b5f",a,c,.007);
    }
  }

  function four(f,b) {
    // Rooms along the irregular east return follow the surveyed ring.
    const plan=b.ring.map(([x,z])=>f.worldToLocal(new T.Vector3(x,0,z)));
    for(let i=0;i<plan.length;i++) {
      if(i===2) continue;
      const p=plan[i],q=plan[(i+1)%plan.length],dx=q.x-p.x,dz=q.z-p.z;
      const side=frame(f,(p.x+q.x)/2,0,(p.z+q.z)/2,-Math.atan2(dz,dx));
      const w=Math.hypot(dx,dz);
      box(side,ochre,0,1.539,-.091,w+.037,3.151,.179);
      if(w>5) for(let j=0;j<Math.floor(w/4);j++) windowAt(side,(j+.5)*w/Math.floor(w/4)-w/2);
    }
    const a=plan[2].x;
    box(f,"#977358",-10.647,.079,-4.513,25.18,.31,9.033);
    box(f,stone,-11.131,3.084,-5.944,24.527,.226,6.486);
    box(f,ivory,-11.131,3.209,-8.988,24.621,.245,.224);
    const windows=[-21.19,-17.628,-13.492,-9.793,-6.12,-2.687];
    let last=a;
    for(const x of windows) {
      const w=x-.568-last;
      box(f,ochre,last+w/2,1.528,-.086,w,3.162,.172);
      box(f,ochre,x,.489,-.086,1.136,1.043,.172);
      box(f,ochre,x,2.768,-.086,1.136,.682,.172);
      windowAt(f,x,true);
      if(x===windows.at(-1)) sittingRoom(frame(f,x,0,0));
      else box(f,"#423331",x,1.625,-1.902,4.35,2.709,.192);
      last=x+.568;
    }
    box(f,ochre,(last+2)/2,1.534,-.086,2-last,3.166,.172);
    door(f,teal);
    plinth(f,a,-.71,.636);
    plinth(f,.71,2,.636);
    // The registered roof height includes the folded ridge cap.
    const finish=b.housing?.finish;
    const ridge=b.housing?.height_m ? b.housing.height_m-.123/2 : 5.675;
    canopy(f,a-.334,2.659,.538,-3.294,3.174,ridge-.002,finish);
    canopy(f,a-.334,2.659,-6.798,-3.294,3.273,ridge-.002,finish);
    box(f,finish ?? "#95392e",(a+2.325)/2,ridge,-3.294,2.993-a,.123,.155);
    for(const x of [a-.311,2.61]) surface(f,"#c58b50",[
      [x,3.079,.538],[x,ridge-.062,-3.294],[x,3.079,-6.798]]);
    lace(f,a-.312,-1.568,2.957,.477);
    canopy(f,-1.598,2.638,1.573,-.344,3.026,3.771);
    lace(f,-1.591,2.638,2.816,1.507);
    column(f,-1.417,1.215);
    column(f,2.285,.056);
    box(f,ivory,.457,2.849,1.26,4.125,.13,.129);
    box(f,ivory,2.285,2.977,.622,.19,.261,1.412);
    beam(f,white,[2.285,2.481,.056],[2.285,2.862,1.219],.102);
    box(f,white,2.285,3.105,.056,.242,.409,.242);
    beam(f,iron,[-1.12,2.778,.854],[-1.12,3.239,.854],.012);
    planter(f,-1.12,1.829,.854,.817,true);
    planter(f,1.37,.124,.435,.832);
    bicycle(f);
    paving(f.parent,b.ring[2],b.ring[3]);

    const g=frame(f.parent,b.gate[0],f.position.y,b.gate[1]);
    const west=frame(g,-1.145,0,.413);
    pier(west,0,1.421,.312,ochre);
    boundary(west,-1.943,0,1.072,ochre);
    wicket(g,-1.836,.604,.05);
    const east=frame(g,1.189,0,-.56);
    pier(east,0,2.058,.414,ochre);
    plate(east,-.226,1.816,.034,"4",-pi/2);
    boundary(east,0,1.803,1.423,ochre);
    plinth(frame(east,0,0,.099),.199,1.798,.655);
    pier(east,1.803,1.704,.315,ochre);
    wicket(east,.815,.223,.036);
    planter(g,-3.123,.111,.665,1.025);
    obstacle(g,-3.123,.665,.474,.474);
  }

  // Curved pantiles overlap at the foot of every course. Keep the two
  // roof planes separate so the dark underside is visible from the path.
  function tileRoof(f,x,z,w,d,base,defaultRise,profile) {
    const roof=frame(f,x,base,z);
    const rise=profile?.height_m ? profile.height_m-base-.016-.108 : defaultRise;
    const palette=profile?.finish ? [1,1.19,.87].map(t=>new T.Color(profile.finish).multiplyScalar(t).getHex()) :
      ["#bd5739","#ce6f4a","#b4543c"];
    box(roof,ivory,0,-.077,0,w,.164,d);
    const cols=Math.ceil(w/.286),rows=Math.ceil(d/.788);
    for(const s of sides) {
      for(let j=0;j<rows;j++) {
        const strips=[[],[],[]];
        for(let i=0;i<cols;i++) {
          const points=choose(strips);
          function point(k,t) {
            const u=(i+k/4)/cols, v=(j+t)/rows;
            return [(u-.5)*w,rise*v+.026*(1-t)+.029*Math.cos(pi*k/2),s*d*(1-v)/2];
          }
          for(let k=0;k<4;k++) {
            const a=point(k,0),b=point(k+1,0),c=point(k,1),e=point(k+1,1);
            points.push(a,b,c,b,e,c,a,[a[0],a[1]-.033,a[2]],b,b,[a[0],a[1]-.033,a[2]],[b[0],b[1]-.033,b[2]]);
          }
        }
        strips.forEach((v,i)=>surface(roof,palette[i],v));
      }
      const xx=s*(w/2-.133);
      surface(roof,"#e1c4a0",[[xx,0,-d/2],[xx,rise,0],[xx,0,d/2]]);
      for(const end of sides) beam(roof,ivory,[s*w/2,rise,0],[s*w/2,0,end*d/2],.109,.168);
    }
    cylinder(roof,profile?.finish ?? "#a3432f",0,rise+.016,0,.108,.108,w+.17).rotation.z=pi/2;
  }
  function six(f,b) {
    const sand="#edc994";
    const w=22.677, d=9.635;
    box(f,sand,w/2,1.547,-d/2,w,3.187,d);
    box(f,stone,w/2,.143,-d/2,w+.134,.434,d+.149);
    for(const side of sides) {
      const wall=frame(f,w/2,0,side>0 ? 0 : -d,side>0 ? 0 : pi);
      for(const x of [-7.923,-4.886,-1.419,2.964,5.917,9.2]) windowAt(wall,x,false,"#316c72");
      const end=frame(f,side>0 ? w : 0,0,-d/2,side*pi/2);
      for(const x of [-2.428,1.44]) windowAt(end,x);
    }
    // A diagonal threshold turns the door towards the corner gate.
    const porch=frame(f,0,0,0,-pi/4);
    box(porch,sand,0,1.556,-.592,1.637,3.095,1.18);
    door(porch,"#2f6657");
    tileRoof(f,w/2,-d/2,w+1.079,d+1.054,3.208,2.297,b.housing);
    canopy(f,1.563,21.671,1.892,-.188,2.861,3.215);
    for(const x of [1.894,5.067,8.52,11.704,15.292,18.483,21.425]) column(f,x,1.571);
    boundary(frame(f,0,0,1.576),1.844,21.431,.677,sand);
    const g=frame(f.parent,b.gate[0],f.position.y,b.gate[1],-1.159);
    for(const s of sides) pier(g,1.279*s,1.61,.327,sand);
    plate(g,1.279,1.344,.188,"6");
    cylinder(g,"#a66547",-1.047,-.034,-.281,.154,.135,.117,16);
    planter(g,-1.047,.015,-.281,.812);
    const rail=frame(g,1.279,0,0,.718);
    boundary(rail,0,2.151,1.066,sand);
  }

  function breezeBlocks(f,a,b) {
    const count=Math.ceil((b-a)/.33),w=(b-a)/count;
    // Four petals cut through each cast block. A second face and the
    // returns of the openings reveal the depth of the wall from the side.
    const shape=new T.Shape();
    shape.moveTo(-.5,-.5);
    shape.lineTo(.5,-.5);
    shape.lineTo(.5,.5);
    shape.lineTo(-.5,.5);
    shape.closePath();
    for(const u of sides) for(const v of sides) {
      const hole=new T.Path();
      hole.moveTo(.068*u,.068*v);
      hole.quadraticCurveTo(.443*u,.013*v,.429*u,.427*v);
      hole.quadraticCurveTo(.013*u,.443*v,.068*u,.068*v);
      shape.holes.push(hole);
    }
    const block=new T.ExtrudeGeometry(shape,{depth:.405,bevelEnabled:false,curveSegments:4});
    for(let i=0;i<count;i++) for(let j=0;j<2;j++) {
      const o=mesh(f,choose(["#c4bfae","#ded5be","#cfcaba"]),block,a+(i+.5)*w,1.168+.304*j,-.06);
      o.scale.set(w,.304,w);
    }
    box(f,stone,(a+b)/2,1.671,0,b-a,.097,.25);
  }
  function laundry(f) {
    const height=u=>2.664-.18*Math.sin(pi*u);
    for(let i=0;i<12;i++)
      beam(f,iron,[5*i/12,height(i/12),0],[5*(i+1)/12,height((i+1)/12),0],.014);
    let offset=.206;
    for(const [color,w,h] of [["#d08867",.613,1.004],["#f2eee2",.774,1.3],["#b6cbd6",.771,.908],
      ["#c56245",.577,.954],["#fcf2ce",1.022,1.429]]) {
      const cloth=[];
      function at(i,j) {
        const x=offset+w*i/22,t=j/7;
        return [x+.029*t*t,height(x/5)-h*t+.015*Math.sin(i),.047*Math.sin(i*1.12+.54*t)+t*t*.182];
      }
      for(let i=0;i<22;i++) for(let j=0;j<7;j++) cloth.push(
        at(i,j),at(i+1,j),at(i,j+1),at(i+1,j),at(i+1,j+1),at(i,j+1));
      surface(f,color,cloth);
      for(const x of [offset+.06,offset+w-.06]) box(f,wood,x,height(x/5),.01,.026,.097,.071);
      offset+=w+.147;
    }
  }
  function tank(f) {
    const black="#272e34";
    for(const s of sides) for(const t of sides) box(f,stone,s*.687,.299,t*.687,.203,.598,.203);
    box(f,"#cdc4ac",0,.626,0,1.809,.166,1.796);
    cylinder(f,black,0,1.441,0,.725,.711,1.456,32);
    cylinder(f,black,0,2.258,0,.497,.725,.181,32);
    cylinder(f,"#333c42",0,2.399,0,.359,.381,.139,24);
    for(let i=0;i<7;i++) ring(f,"#353c41",0,.864+.198*i,0,.711,.044).rotation.x=pi/2;
    tube(f,"#737566",[[.33,2.209,0],[.82,2.217,0],[.88,2.162,0],[.913,.127,0]],.04);
  }
  function jade(f,b) {
    const cream="#dbd0b9";
    const plan=b.ring.map(([x,z])=>f.worldToLocal(new T.Vector3(x,0,z)));
    for(let i=0;i<plan.length;i++) {
      const p=plan[i],q=plan[(i+1)%plan.length],dx=q.x-p.x,dz=q.z-p.z;
      const wall=frame(f,(p.x+q.x)/2,0,(p.z+q.z)/2,-Math.atan2(dz,dx));
      const w=Math.hypot(dx,dz);
      box(wall,cream,0,1.563,-.079,w+.061,3.287,.155);
      if(i===0) {
        windowAt(f,-2.681);
        windowAt(f,1.939);
      } else if(w>4) windowAt(wall,0);
    }
    door(f,"#1f655b");
    tileRoof(f,-.674,-3.246,8.646,7.127,3.243,1.442,b.housing);
    tileRoof(f,-1.792,-8.664,6.102,4.974,3.243,1.093,{finish:b.housing?.finish});
    const g=frame(f.parent,b.gate[0],f.position.y,b.gate[1],f.rotation.y);
    for(const s of sides) pier(g,s*1.089,1.516,.277,cream);
    plate(g,-1.089,1.208,.166,"38");

    const t=frame(f.parent,-441.55,ground(-441.55,-158.66),-158.66,pi);
    box(t,cream,1,1.628,-4.485,7.402,3.316,.19);
    box(t,cream,4.592,1.628,-2.422,.24,3.316,4.291);
    box(t,cream,-2.592,1.628,-2.422,.24,3.316,4.291);
    obstacle(t,1,-2.422,7.421,4.291);
    box(t,stone,1,.053,-2.341,7.641,.317,4.53);
    box(t,"#b9b29f",1,3.226,-2.289,7.989,.319,4.917);
    box(t,"#d1cebb",1,3.383,-2.289,8.014,.055,4.939);
    for(const x of [-2.528,2.472,4.551]) box(t,cream,x,1.609,-.279,.316,3.151,.316);
    for(const x of [-.977,2.591]) windowAt(frame(t,0,0,-4.386),x);
    laundry(frame(t,-2.528,0,-.236));
    tank(frame(t,-1.955,3.412,-.719));
    planter(t,3.803,.207,-.467,1.225);

    const wall=frame(f.parent,-446,f.position.y,-159.1,pi);
    for(const x of [-7,-2.384,-.773,.773,5.741,10.223,14]) pier(wall,x,1.743,.307,cream);
    boundary(wall,-7,-.773,.957,cream);
    boundary(wall,.773,14,1.099,cream);
    breezeBlocks(wall,-6.854,-2.53);
    breezeBlocks(wall,-2.225,-.921);
    for(let i=-6;i<=6;i++) box(wall,teal,i*.098,.74,0,.083,1.425,.053);
    for(const y of [.163,1.328]) box(wall,"#286968",0,y,.041,1.42,.056,.042);
    obstacle(wall,0,0,1.465,.074);
  }

  for(const [label,build] of [["4 Orchard Lane",four],["6 Orchard Lane",six],["38 Jade Way",jade]]) {
    const b=data.buildings.find(o=>o.label===label);
    const lot=frame(group,0,0,0);
    lot.name=label;
    const [x,z]=b.entrance, i=build===jade ? 0 : 2;
    const [u,v]=b.ring[i], [a,c]=b.ring[i+1];
    const house=frame(lot,x,ground(x,z),z,Math.atan2(v-c,a-u));
    build(house,b);
    kit.finish(lot);
  }
  return {group,blocks};
};
