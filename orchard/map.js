// Both the small locator and the full plan use north-up metre coordinates.
globalThis.orchardMap=function(s,street,data){
  const half=57;
  let cx=-456,cz=-156;
  function draw(canvas,p,large=false){
    const c=canvas.getContext("2d"),w=canvas.width,h=canvas.height;
    const k=large?w/(half*2):w/85;
    if(large){
      // Follow a visitor who has stepped beyond the route map's default frame.
      cx=Math.max(p.x-49,Math.min(p.x+49,-456));
      cz=Math.max(p.z-37,Math.min(p.z+37,-156));
    }
    const x0=large?cx:p.x,z0=large?cz:p.z;
    const x=u=>w*.5+(u-x0)*k,y=v=>h*.5+(v-z0)*k;
    function trace(points,color,width=0){
      c.beginPath();
      for(const [a,b] of points)c.lineTo(x(a),y(b));
      if(width){c.strokeStyle=color;c.lineWidth=width;c.stroke()}
      else{c.closePath();c.fillStyle=color;c.fill()}
    }
    function disk(u,v,r,color){
      c.beginPath();c.arc(x(u),y(v),r,0,Math.PI*2);c.fillStyle=color;c.fill();
    }
    c.fillStyle="#304940";c.fillRect(0,0,w,h);
    c.lineCap=c.lineJoin="round";
    for(const t of s.trunks)disk(t.x,t.z,k*2.35,"#425f50");
    for(const line of street.lines)trace(line.path.points,line.walk?"#889387":"#60796b",k*(line.half*2+line.walk));
    for(const b of data.buildings)trace(b.ring,[s.four,s.six,s.jade].includes(b)?"#e9dfbc":"#aeb4a3");
    trace(s.route.points,"#49351c",large?13:10);
    trace(s.route.points,"#ffcc6d",large?8:6);
    if(large){
      function label(txt,u,v,rot=0){
        c.save();c.translate(x(u),y(v));c.rotate(rot);
        c.textAlign="center";c.textBaseline="middle";c.font="600 23px sans-serif";
        c.lineWidth=6;c.strokeStyle="#304940";c.strokeText(txt,0,0);
        c.fillStyle="#fff6e3";c.fillText(txt,0,0);c.restore();
      }
      label("School Lane",-418.2,-166,-1.505);
      label("Market Street",-453,-126,-.16);
      label("Orchard Lane",-451,-181,-.06);
      label("N",cx-51,cz-37);
      c.font="bold 23px sans-serif";c.textAlign="center";c.textBaseline="middle";
      for(const [i,stop] of s.stops.entries()){
        const a=s.route.at(stop.metres);
        disk(a.x,a.z,21,"#142922");disk(a.x,a.z,18,"#ffcf74");
        c.fillStyle="#132d28";c.fillText(i+1,x(a.x),y(a.z)+1);
      }
    }
    c.save();c.translate(x(p.x),y(p.z));c.rotate(p.yaw);
    c.beginPath();c.moveTo(0,0);c.arc(0,0,large?86:64,-2.16,-.98);c.closePath();
    c.fillStyle="#ffeda060";c.fill();
    const r=large?13:16;
    c.beginPath();c.moveTo(0,-r*1.52);c.lineTo(r,r);c.lineTo(0,r*.57);c.lineTo(-r,r);c.closePath();
    c.fillStyle="#fff9ed";c.strokeStyle="#17392e";c.lineWidth=5;c.stroke();c.fill();c.restore();
    if(!large){
      c.font="bold 25px sans-serif";c.textAlign="center";c.lineWidth=6;c.strokeStyle="#304940";
      c.strokeText("N",w/2,36);c.fillStyle="#fff9ed";c.fillText("N",w/2,36);
    }
  }
  function position(bounds,x,y){
    return s.route.nearest(cx+(x-bounds.left-bounds.width/2)*half*2/bounds.width,
      cz+(y-bounds.top-bounds.height/2)*half*2/bounds.width).along;
  }
  return {draw,position};
};
