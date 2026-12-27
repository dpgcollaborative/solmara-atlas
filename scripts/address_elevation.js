// A schematic elevation, fitted to the sidebar. Illustrative details are not survey data.
window.elevation=function(ctx,profile) {
  "use strict";
  const {kind,roof,form,wall,base,finish,detail,floors,seed,setting}=profile;
  const ink="#304e49",paper="#fff9e6",shade="#203c4250",light="#fffbd776";
  const glass="#416468",wood="#956743",red="#b7563a",blue="#407aa6",ground=111;

  function shape(fill,stroke,width,x,y,...p) {
    ctx.beginPath();
    ctx.moveTo(x,y);
    for(let i=0;i<p.length;i+=2) ctx.lineTo(p[i],p[i+1]);
    if(fill) {
      ctx.closePath();
      ctx.fillStyle=fill;
      ctx.fill();
    }
    if(stroke) {
      ctx.strokeStyle=stroke;
      ctx.lineWidth=width;
      ctx.stroke();
    }
  }
  const face=(c,...p)=>shape(c,ink,.85,...p);
  const wash=(c,...p)=>shape(c,null,0,...p);
  const line=(c,w,...p)=>shape(null,c,w,...p);
  function box(c,x,y,w,h) {
    ctx.fillStyle=c;
    ctx.fillRect(x,y,w,h);
  }
  function dot(c,x,y,r) {
    ctx.beginPath();
    ctx.arc(x,y,r,0,Math.PI*2);
    ctx.fillStyle=c;
    ctx.fill();
  }
  function leaves(x,y,s) {
    for(let i=-3;i<=3;i++) {
      const h=s*(1.15-Math.abs(i)*.16+Math.sin(i*7+seed*3)*.14);
      const dx=i*s*.28;
      wash(i%2?"#508170":"#86a16f",x,y,x+dx*.38-s*.14,y-h*.65,
        x+dx,y-h,x+dx*.55+s*.13,y-h*.53);
    }
  }
  function scene() {
    box("#f3f6eb",0,0,340,130);
    dot("#f9e8ba",277,30,17);
    const ridge=setting==="highland", city=["city","port","extension"].includes(setting);
    if (ridge) {
      wash("#c4dad2",0,47,38,23,63,42,87,27,160,79,231,45,272,62,325,20,340,31,340,105,0,105);
      wash("#afc9bd",0,67,46,51,95,72,200,86,249,71,307,45,340,64,340,100,0,100);
    }
    if (city) {
      for (let i=0;i<11;i++) {
        const x=i*31,y=39+Math.round(13*(1+Math.sin(i*37+seed*3)));
        box("#d6e3de",x,y,30,96-y);
        box("#c4d6cd",x+5,y-5,10,5);
        for(let v=y+4;v<78;v+=11) for(let u=x+4;u<x+26;u+=8) box("#b2ccc5",u,v,4,6);
      }
    }
    wash("#dfeadf",0,82,31,68,57,79,107,61,163,71,216,65,278,81,314,63,340,70,340,111,0,111);
    wash("#cedfce",0,86,33,90,75,82,138,84,255,90,294,81,340,84,340,111,0,111);
    if (setting==="island" || setting==="coastal") {
      box("#a9d5d3",0,82,340,16);
      for(let i=0;i<9;i++) box("#dcf0e2",8+i*36,86+(i*5)%9,17,1);
    }
    box("#ebe8d3",0,111,340,19);
    line("#80947e",.8,0,111,340,111);
    wash("#3d554b35",49,111,250,109,312,115,256,118,92,116);
    // Foliage and figure share a scale with the ground floor.
    const s=floors?Math.min(1,1.55/floors):1;
    const tx=47+seed*9,ty=111-54*s;
    line(wood,4*s,tx-7*s,111,tx-3*s,ty+24*s,tx,ty);
    line(ink,s,tx-9*s,111,tx-5*s,ty+24*s,tx-2*s,ty);
    if(ridge || city || setting==="farm" || setting==="irrigated") {
      dot("#638b77",tx,ty+3*s,19*s);
      dot("#7ca480",tx-11*s,ty-4*s,12*s);
      dot("#97b576",tx+4*s,ty-10*s,11*s);
    } else for(let i=-3;i<=3;i++) {
      const u=i*10*s,v=ty-(3-Math.abs(i))*7*s;
      wash(i%2?"#628f74":"#86a970",tx,ty+3*s,tx+u*.44-5*s,v-7*s,
        tx+u,v+12*s,tx+u*.5+3*s,v+1*s);
      line("#456e5d",s*.55,tx,ty,tx+u*.48,v-2*s,tx+u,v+12*s);
    }
    leaves(tx-9,112,17*s);
    leaves(310,112,19*s);
    for(let i=0;i<17;i++) {
      const x=17+i*18,y=118+Math.sin(i*5+seed)*4;
      line("#a3a586",.7,x,y,x+2+i%4,y);
    }
    const x=detail==="tank"?318:288;
    dot(wood,x,111-25*s,2.4*s);
    line(ink,2*s,x-3*s,111,x,111-12*s,x+3*s,111);
    wash(red,x-3*s,111-22*s,x+3*s,111-22*s,x+4*s,111-10*s,x-3*s,111-10*s);
    line(wood,1.5*s,x-3*s,111-20*s,x-5*s,111-13*s);
  }
  function tank(x,y,w,h) {
    box(ink,x-1,y-3,w+2,3);
    face("#468581",x,y-3,x,y-h+4,x+4,y-h,x+w-4,y-h,x+w,y-h+4,x+w,y-3);
    box(shade,x+w*.7,y-h+3,w*.28,h-6);
    box(light,x+3,y-h+4,w*.11,h-8);
    for(let i=6;i<h-3;i+=5) line(ink,.65,x,y-h+i,x+w,y-h+i);
    box(ink,x+w*.28,y-h-2,w*.44,3);
  }
  function relief() {
    if(kind==="tent" || kind==="tarp") {
      const tarp=kind==="tarp",c=tarp?blue:"#d9bc89",top=tarp?46:32;
      for(const [x,dx] of [[85,-22],[167,19],[248,22]]) {
        line(wood,1,x,73,x+dx,112);
        line(ink,2,x+dx-1,107,x+dx+1,113);
      }
      if(tarp) {
        for(const x of [88,167,205,247]) line(wood,3,x,70,x,111);
        line(wood,2,88,108,122,69,166,108);
        box("#b39d77",173,87,72,23);
        box(shade,181,87,6,23);
      } else {
        face("#b89b70",166,70,247,70,254,110,162,110);
        for(let x=175;x<=243;x+=17) line(shade,1,x,70,x+5,110);
        face("#efe2bd",78,110,85,70,125,top,166,70,173,110);
        face(ink,104,110,109,67,125,56,143,69,148,110);
        wash("#c3a778",109,67,125,56,117,95,103,109);
        line(paper,1.5,83,104,101,104,109,67,125,56,143,69,149,104,170,104);
      }
      face(c,78,73,125,top,206,top,255,73,167,73,125,top+5);
      wash(shade,125,top,167,73,255,73,206,top);
      for(let x=131;x<207;x+=15) line(light,1,x,top+2,x+42,71);
      line(paper,1.4,79,72,125,top+1,167,72,208,74,254,72);
      if(tarp) line(wood,3,125,top+5,125,110);
    } else if(kind==="water") {
      tank(94,111,64,69);
      line(glass,4,158,103,190,103,190,73,227,73,227,78);
      line(blue,1.6,227,81,227,94);
      box(ink,180,108,68,3);
      face("#da9a42",216,93,238,93,235,108,219,108);
      line(ink,1,216,95,226,101,238,95);
      line(red,3,218,69,231,69);
      box(ink,223,70,2,4);
    } else {
      const washroom=kind==="wash",x=washroom?117:91,w=340-2*x;
      face(washroom?"#8cb9b3":"#c3c6b7",x,111,x,43,x+w,52,x+w,111);
      for(let i=4;i<w;i+=5) line(shade,.85,x+i,45+9*i/w,x+i,110);
      line(ink,5,x-7,42,x+w+7,53);
      line(light,2,x-7,41,x+w+7,52);
      for(const u of washroom?[135,181]:[109]) {
        box(ink,u,60,28,51);
        box(washroom?"#567a72":wood,u+2,62,24,48);
        dot(paper,u+21,88,1.4);
        for(let i=0;i<3;i++) box(ink,u+4,65+i*3,20,1.3);
      }
      if(!washroom) for(const u of [154,201]) {
        box(glass,u,63,31,26);
        for(let i=0;i<5;i++) box(light,u,65+i*5,31,1);
        line(paper,1.4,u+16,63,u+16,89);
      }
      box(ink,x-3,108,w+6,3);
    }
    leaves(73,114,10);
  }
  function building() {
    // Bay count and span describe the frontage. Higher buildings zoom out.
    const [bays,span]=({
      house:[3,155],"shop-house":[3,146],apartments:[6,202],farmhouse:[4,184],
      "terrace house":[2,108],"island house":[3,138],"coastal house":[4,164],
      "courtyard house":[5,195],office:[6,189],service:[3,171],market:[5,203],workshop:[4,189]
    })[kind];
    const s=Math.min(1,1.55/floors);
    const w=span*(.98+seed*.04)*(.46+.54*s),x=170-w/2,r=x+w;
    const lift=(base==="piers"?18:base==="stone"?9:4)*s;
    const rise=(form==="flat"?5:roof==="thatch"?32:23)*s;
    const headroom=detail==="tank"?Math.max(14,24*s+4):12;
    const floor=ground-lift,h=Math.min(47,(floor-rise-headroom)/floors),y=floor-h*floors;
    const bay=w/bays,door=kind==="shop-house" || kind==="workshop"?0:Math.floor(bays/2);
    const entrance=x+bay*(door+.5);
    const c=({concrete:"#b7b9aa",metal:finish,tile:"#b65f46",thatch:"#b18b52"})[roof];

    if(base==="piers") {
      for(let i=0;i<=bays;i++) {
        const a=x+i*(w-4)/bays;
        box(wood,a,floor,4,lift);
        if(i<bays) line(ink,s,a,111,a+bay-2,floor);
      }
    } else {
      box("#948b76",x,floor,w,lift);
      if(base==="stone") for(let i=0;i<2;i++) {
        const v=floor+i*lift/2;
        line(paper,.5,x,v,r,v);
        for(let a=x+6*i;a<r;a+=11) line(paper,.55,a,v,a,v+lift/2);
      }
    }
    for(let i=0;i<Math.ceil(lift/4);i++) {
      const width=h*.5+2*i;
      box(wood,entrance-width/2,floor+i*4,width,Math.min(4,lift-i*4));
      line(paper,.8,entrance-width/2,floor+i*4,entrance+width/2,floor+i*4);
    }
    if(wall!=="open") {
      box(wall==="woven"?"#d9b780":wall==="masonry"?"#efe5cf":"#ddd3b8",x,y,w,floor-y);
      if(wall==="sheet") for(let a=x;a<r;a+=4) line(shade,.7,a,y,a,floor);
      if(wall==="timber" || wall==="woven")
        for(let v=y;v<floor;v+=5) line(shade,.7,x,v,r,v);
      if(wall==="woven") for(let a=x;a<r-4;a+=6)
        for(let v=y;v<floor-5;v+=10) line(shade,.7,a,v,a+3,v+4,a,v+8);
      box(shade,r-w*.1,y,w*.1,floor-y);
    }
    for(let row=0;row<floors;row++) {
      const bottom=floor-h*row;
      box(ink,x-1,bottom-1,w+2,2);
      for(let i=0;i<bays;i++) {
        const a=x+bay*i,mid=a+bay/2;
        box(wood,a,bottom-h,2*s,h);
        if(wall==="open") continue;
        const entry=row===0 && i===door;
        const broad=kind==="office" || (!row && ["market","shop-house","workshop"].includes(kind));
        const width=broad?bay*.86:Math.min(bay*.58,h*(entry ? .42 : .56));
        const u=mid-width/2,v=bottom-h*.77,tall=h*((entry || broad) ? .77 : .46);
        box(ink,u-1*s,v-s,width+2*s,tall+2*s);
        box(entry?wood:glass,u,v,width,tall);
        if(entry) {
          box(glass,u+width*.14,v+2*s,width*.72,tall*.34);
          dot(paper,u+width*.84,v+tall*.62,1.2*s);
        } else {
          wash("#bfddd648",u,v,u+width*.77,v,u,v+tall*.8);
          line(paper,s,mid,v,mid,v+tall);
          line(paper,s,u,v+tall*.28,u+width,v+tall*.28);
          if(!broad && s>.6) for(const side of [-1,1]) {
            const z=side<0?u-width*.25:u+width;
            box(finish,z,v,width*.25,tall);
            for(let j=1;j<6;j++) box(shade,z,v+tall*j/6,width*.25,.9);
          }
          box(paper,u-2*s,v+tall,width+4*s,1.5*s);
        }
      }
      box(ink,r-2*s,bottom-h,2*s,h);
      if(row && kind==="apartments") {
        for(let a=x;a<r;a+=5) box(ink,a,bottom-h*.29,.7,h*.29);
        box(ink,x,bottom-h*.29,w,1);
      }
    }
    box(shade,x,y,w,h*.16);
    const left=x-8*s,right=r+8*s,top=y-rise;
    const inset=form==="flat"?0:form==="hip"?w*.19:(right-left)/2;
    face(c,left,y,left+inset,top,right-inset,top,right,y);
    if(form==="gable") {
      wash("#fff5d66b",left,y,170,top,right,y);
      line(ink,s*2,left,y,170,top,right,y);
      for(let i=0;i<3;i++) box(ink,170-(4+i)*s,top+(11+i*3)*s,(8+i*2)*s,s);
    } else {
      wash(shade,right-inset,top,right,y,right-inset,y);
      if(roof==="tile") for(let v=top+4;v<y;v+=4) {
        const dx=inset*(y-v)/(y-top);
        line(shade,.85,left+dx,v,right-dx,v);
      }
      if(roof==="metal") for(let a=left+inset;a<right-inset;a+=6)
        line(light,.8,a,top,a,y);
      if(roof==="thatch") for(let i=1;i<=5;i++) {
        const v=top+i*rise/5,dx=inset*(1-i/5);
        line(shade,1.3,left+dx,v,right-dx,v);
        for(let a=left+dx+inset/5;a<right-dx-inset/5;a+=2.6) {
          const jitter=Math.sin(a*7+i+seed*3);
          line(jitter>0?light:"#69462270",.9,a,v-rise/5,a+jitter,v+1+jitter);
        }
      }
    }
    box(ink,left,y-1,right-left,2);
    if(detail==="tank") {
      tank(r-w*.28,top+2,Math.max(10,21*s),Math.max(11,22*s));
    } else if(detail==="solar") {
      const z=top+3*s;
      face("#2c5368",147,z,151,z-8*s,190,z-8*s,186,z);
      for(let a=155;a<186;a+=8) line(light,.6,a,z,a+4,z-8*s);
    } else if(detail==="patched") {
      box("#887966",163,top+s,13,Math.min(y-top-1,8*s));
    } else if(detail==="vent") {
      box(ink,166,top-5*s,8,6*s);
      box(c,163,top-7*s,14,2*s);
    } else if(["veranda","awning","woven"].includes(detail)) {
      const v=floor-h*.84;
      box(shade,x,v,w,h*.2);
      if(detail==="veranda") for(let i=0;i<=bays;i++) {
        const a=x-1+i*bay;
        box(wood,a,v,3*s,floor-v);
        box(light,a,v,s,floor-v);
        if(i<bays && i!==door) {
          line(wood,2*s,a,floor-.31*h,a+bay,floor-.31*h);
          for(let j=1;j<6;j++) box(wood,a+bay*j/6,floor-.31*h,s,h*.31);
        }
      }
      box(detail==="woven"?"#be9965":finish,x-4,v,w+8,h*.12);
      if(detail!=="veranda") for(let a=x-4;a<r;a+=detail==="awning"?14:4)
        box(detail==="awning"?paper:shade,a,v,detail==="awning"?6:1,h*.12);
      line(ink,.9,x-4,v+h*.12,r+4,v+h*.12);
    }
    leaves(x-6,114,11*s);
    leaves(r-2,113,8*s);
  }
  ctx.save();
  ctx.lineJoin="round";
  ctx.lineCap="round";
  scene();
  if(["tent","tarp","core","water","wash"].includes(kind)) relief();
  else building();
  ctx.restore();
};
