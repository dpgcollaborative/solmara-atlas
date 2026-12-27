// Illustrated market day. As in marindi/scene.js, x is east and z is south
// in metres from MK-001. The register owns the doors, parcels and routes.
window.drawMarket = function(ctx, X, Y, zoom, marketX, marketY, selectedUnit) {
  "use strict";
  const u=X(marketX), v=Y(marketY);
  if (u+38*zoom<0 || u-38*zoom>ctx.canvas.clientWidth ||
      v+65*zoom<0 || v-40*zoom>ctx.canvas.clientHeight) return;
  const sides=[-1,1], tau=2*Math.PI;
  const jade="#26796e", iron="#24514f", cream="#fff1ce", gold="#e9b251";
  const cloth=["#b95036",jade,"#da982e","#526996","#c66a44","#649254"];
  const shade="#4e392b38";
  function box(color,x,z,w,h) {
    ctx.fillStyle=color;
    ctx.fillRect(x-w/2,z-h/2,w,h);
  }
  function disc(color,x,z,r) {
    ctx.beginPath();
    ctx.arc(x,z,r,0,tau);
    ctx.fillStyle=color;
    ctx.fill();
  }
  function face(color,...points) {
    ctx.beginPath();
    ctx.moveTo(points[0],points[1]);
    for (let i=2;i<points.length;i+=2) ctx.lineTo(points[i],points[i+1]);
    ctx.closePath();
    ctx.fillStyle=color;
    ctx.fill();
  }
  function paving() {
    // Clip out the hall lot so the map's parcel and access layers survive.
    ctx.save();
    ctx.beginPath();
    ctx.rect(-36,-38,72,102);
    ctx.rect(-15.25,-20.25,30.5,40.5);
    ctx.clip("evenodd");
    box("#e7cda7ad",0,13,72,102);
    if (zoom>=3) {
      for (let row=0;row<68;row++) {
        const z=-38+row*1.5;
        box("#99785426",0,z,72,.09);
        for (let x=-36+(row%2)*1.5;x<36;x+=3) {
          box("#fff4d630",x,z+.75,.12,1.5);
        }
      }
    }
    for (const s of sides) {
      box("#c28b56",s*3.47,39,.32,42);
      box(cream,s*3.25,39,.12,42);
      for (let z=9;z<=54;z+=9) {
        box("#ce9462",s*12.7,z,18,.21);
        box("#ffebc5",s*12.7,z+.2,18,.15);
      }
      box("#cfb792",s*35,12,2,104);
      for (const z of [-37,63]) box("#cfb792",s*19.5,z,28,2);
    }
    ctx.restore();
  }
  // The peripheral verandas from marindi/square.js are scenery only. Leave
  // breaks on the east side for the two approaches in the address map.
  function veranda(x,z,angle,i,shop) {
    ctx.save();
    ctx.translate(x,z);
    ctx.rotate(angle);
    box("#ccb28f",0,.45,9.3,12.4);
    box(cream,0,6.18,3,.48);
    const tile=["#bd785b","#c48162","#b67159","#cc8a66"][i%4];
    box(tile,0,-.8,9.5,10.4);
    face("#fff2d638",-4.75,-6,0,-2.5,0,.9,-4.75,4.4);
    face("#582f2736",4.75,-6,0,-2.5,0,.9,4.75,4.4);
    face("#54272124",-4.75,4.4,0,.9,4.75,4.4);
    box("#945a42",0,-.8,.22,3.55);
    box(shop?cloth[i%cloth.length]:"#c99a72",0,5.25,8.6,1.7);
    if (shop && zoom>2) {
      for (let j=-3;j<=3;j++) box(cream,j*1.14,5.25,.48,1.7);
    }
    ctx.restore();
  }
  function palm(x,z) {
    disc(shade,x+1.4,z+2,2.4);
    disc("#b97a4e",x,z,1.65);
    disc("#4f7349",x,z,1.45);
    if (zoom<1.6) return;
    ctx.save();
    ctx.translate(x,z);
    ctx.rotate(x+z);
    for (let i=0;i<11;i++) {
      ctx.rotate(2.4);
      const r=2.3+(i%4)*.36;
      face(i%2?"#51774c":"#608555",0,0,r*.58,-.58,r,0,r*.48,.6);
      face("#b2bc64aa",0,0,r*.58,-.58,r,0);
    }
    ctx.restore();
  }
  function parasol(x,z,color) {
    disc(shade,x+.7,z+1,2.03);
    disc(color,x,z,1.98);
    if (zoom<2) return;
    for (let i=0;i<12;i++) {
      const a=i*tau/12,b=a+tau/12;
      face(i%2?"#ffeac582":"#fff7dd16",x,z,
        x+1.98*Math.cos(a),z+1.98*Math.sin(a),x+1.98*Math.cos(b),z+1.98*Math.sin(b));
    }
    disc(cream,x,z,.23);
  }
  function truck() {
    ctx.save();
    ctx.translate(7.7,31);
    ctx.rotate(.83);
    box(shade,.7,.14,2.2,5.3);
    box(iron,0,0,2,5.1);
    box(gold,0,1.37,1.82,2.16);
    box("#284451",0,1.44,1.65,.53);
    box(cream,0,.73,1.76,1.17);
    for (const s of sides) for (let i=0;i<3;i++) {
      box(["#93aa54","#cb6836",gold][(i+s+1)%3],.45*s,-.4-i*.81,.82,.72);
    }
    ctx.restore();
  }
  function hall() {
    // Leave the viewer's footprint outline visible under both roof variants.
    box("#98553e",0,0,25.6,35.6);
    for (const s of sides) {
      box(s<0?"#d77b51":"#bf6141",s*6.4,0,12.5,35.4);
      if (zoom>2) {
        for (let i=1;i<=21;i++) box("#783b2d42",s*i*.58,0,.09,35.4);
        for (let z=-17.4;z<=17.41;z+=1.45) box("#fff2cb36",s*6.4,z,12.5,.09);
      }
      box("#733a2f88",s*5.74,0,.45,35.4);
      box(cream,s*5.45,0,.14,35.4);
      for (let i=0;i<6;i++) {
        const z=5.8*i-14.5;
        box(cream,s*4.37,z,1.68,2.9);
        box("#91bcbf",s*4.37,z,1.4,2.61);
        box(cream,s*4.37,z,1.4,.12);
      }
    }
    box("#984933",0,0,.43,35.6);
    if (selectedUnit!=="Stall 12" || zoom<2.25) return;
    // Lift the nave roof and keep the two outer eaves. The twelve striped
    // side bays have no assigned unit numbers in the illustrated hall.
    box(iron,0,0,20,35.45);
    box("#e6cba3",0,0,19.5,34.8);
    for (const s of sides) {
      box("#ad7652",s*2.92,0,.5,34.8);
      box(cream,s*2.92,0,.24,34.8);
      for (let i=0;i<7;i++) box(iron,s*4.68,5.8*i-17.4,.69,.69);
      for (let i=0;i<6;i++) {
        const z=5.8*i-14.5;
        const color=cloth[((s>0?2:5)+i)%6];
        box(shade,s*6.23+.32,z+.41,3.96,4.63);
        box(color,s*6.23,z,3.84,4.62);
        for (let j=-4;j<=4;j+=2) box(cream,s*6.23,z+j*.42,3.84,.42);
        box("#723c2c45",s*7.7,z,.89,4.62);
        for (const end of sides) disc("#b99665",s*9.15,z+end*1.28,.43);
      }
    }
    // Corgan Produce, with the canvas and two crates from marindi/stall.js.
    box(shade,.46,-9.96,6.5,3.68);
    box(jade,0,-10.565,6.46,3.61);
    for (let j=-7;j<=7;j+=2) box(cream,j*.38,-10.565,.38,3.61);
    box("#154c4c57",0,-9.8,6.46,2.09);
    for (const s of sides) {
      box("#945331",1.77*s,-8.53,.94,.58);
      disc("#ec842e",1.77*s-.18,-8.53,.22);
      disc("#839147",1.77*s+.18,-8.54,.19);
    }
    const r=Math.max(1.09,10/zoom);
    disc(cream,0,-10,r+Math.max(.09,1.7/zoom));
    disc(iron,0,-10,r);
    ctx.textAlign="center";
    ctx.textBaseline="middle";
    ctx.font='bold '+(1.14*r)+'px "Avenir Next","Segoe UI",sans-serif';
    ctx.fillStyle=cream;
    ctx.fillText("12",0,-10);
  }
  ctx.save();
  ctx.translate(u,v);
  ctx.scale(zoom,zoom);
  paving();
  for (const s of sides) {
    const row=s<0 ? [-24,-13.8,-3.6,6.6,16.8,27,37.2,47.4] : [-24,-13.8,10.8,21,39.5,49.7];
    row.forEach((z,i)=>veranda(s*30.4,z,s*Math.PI/2,i+(s>0?3:0),i>1));
    for (let i=0;i<2;i++) {
      veranda(s*(6+i*10.4),-31.5,0,3+i,true);
      veranda(s*(11.2+i*10.4),57,Math.PI,1+i,false);
    }
    for (const z of [-18,-3,10,22,44]) palm(s*17,z);
    palm(s*9.5,36);
    if (zoom>3) for (const z of [21.5,34,48]) {
      disc(iron,s*13,z,.44);
      disc(cream,s*13,z,.23);
    }
  }
  parasol(-8.1,21.5,"#db5324");
  parasol(-9.5,28,"#eeae34");
  parasol(9,26.5,"#1e9882"); // 1.7 m south of the film position to clear the walk
  parasol(13,40,"#dc562b");
  parasol(19.9,14,"#d3451d");
  truck();
  hall();
  ctx.restore();
};
