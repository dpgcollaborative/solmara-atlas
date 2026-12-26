const {test}=require("node:test");
const assert=require("node:assert/strict");
require("../explorer/district.js");
require("../explorer/navigation.js");
require("../explorer/frontage.js");
require("../explorer/chart.js");

const data=explorerDistrict(marindiDistrict);
const nav=explorerNavigation(data,{},explorerFootprintVisible);
const chart=explorerChart(data,nav);
const player={x:120,z:-38,yaw:1.04,mode:"walk",closed:false,wet:false,trip:null};

function surface(w,h=w) {
  const ops=[],ctx={};
  for(const name of ["beginPath","closePath","moveTo","lineTo","arc","rect","clip","fillRect",
    "fill","stroke","save","restore","setTransform","translate","rotate","fillText",
    "strokeText","setLineDash","clearRect","drawImage"]){
    ctx[name]=(...args)=>{
      for(const value of args)if(typeof value==="number")assert.ok(Number.isFinite(value),name);
      ops.push(name==="fill"?[name,ctx.fillStyle]:[name,...args]);
    };
  }
  ctx.measureText=s=>({width:s.length*6});
  return {clientWidth:w,clientHeight:h,getContext:()=>ctx,ops,
    getBoundingClientRect(){return {left:20,top:15,width:w*.75,height:h*.75};},
    labels(){return ops.filter(o=>o[0]==="fillText").map(o=>o[1]);}};
}

test("north-up plans and mini preserve world metres through CSS scaling and high DPI",t=>{
  const old=globalThis.devicePixelRatio;
  t.after(()=>{globalThis.devicePixelRatio=old;});
  globalThis.devicePixelRatio=2;
  for(const [style,w] of [["mini",164],["plan",320],["plan",600]]){
    const c=surface(w);
    chart.draw(c,player,style);
    assert.equal(c.width,w*2);
    assert.equal(c.height,w*2);
    const center=20+w*.375,top=15+w*.375;
    const market=chart.point(c,center,top);
    assert.ok(Math.hypot(market.x,market.z)<1e-8);
    const east=chart.point(c,center+1,top);
    const south=chart.point(c,center,top+1);
    assert.ok(east.x>0 && Math.abs(east.x-south.z)<1e-7);
    const p=chart.point(c,center-451/east.x,top-174/east.x);
    assert.equal(nav.pick(p.x,p.z).id,data.home.addressId);
    assert.ok(c.ops.some(([op,a])=>op==="rotate"&&a===player.yaw));
    assert.ok(c.ops.filter(([op])=>op==="closePath").length>=367);
    assert.ok(c.ops.some(([op])=>op==="clip"));
    if(style==="plan"){
      for(const label of ["Market Street","Marindi River","Market Hall","N","100 m"])
        assert.ok(c.labels().includes(label),label);
    }
  }
});

test("rainy journey, closure and selected location appear over the same plan",()=>{
  const c=surface(600);
  chart.draw(c,{...player,closed:true,wet:true,trip:"wetWalk",selected:{x:235,z:114,title:"Selected home"}},"plan");
  assert.ok(c.labels().includes("Selected home"));
  assert.ok(c.labels().some(s=>/closed/i.test(s)));
  assert.equal(c.ops.filter(([op])=>op==="save").length,c.ops.filter(([op])=>op==="restore").length);
});

test("the smallest phone minimap keeps the river crossing clear of text",()=>{
  const c=surface(85);
  chart.draw(c,{...player,closed:true},"mini");
  assert.deepEqual(c.labels(),["N"]);
});

test("guided local paths take precedence over regional graph geometry",()=>{
  for(const style of ["mini","plan"]){
    const c=surface(300),localPath=[[-40,17],[83,21],[14,55]];
    chart.draw(c,{...player,trip:"walk",localPath},style);
    const k=300/(style==="mini"?1060:1030);
    const i=c.ops.findLastIndex(([op])=>op==="clip");
    const lines=c.ops.slice(i+1,i+5);
    assert.deepEqual(lines.slice(1),localPath.map(([x,z],j)=>[j?"lineTo":"moveTo",150+k*x,150+k*z]));
  }
});

test("an approach fits the complete address path and building on wide and narrow canvases",()=>{
  const home=nav.doors.find(d=>d.id===data.home.addressId);
  const shortest=nav.doors.reduce((a,b)=>a.path.length<b.path.length?a:b);
  const far=nav.doors.reduce((a,b)=>a.path.length>b.path.length?a:b);
  const gap=d=>Math.hypot(d.gate[0]-d.x,d.gate[1]-d.z);
  const close=nav.doors.reduce((a,b)=>gap(a)<gap(b)?a:b);
  for(const c of [surface(330,240),surface(218,175)]){
    for(const selected of [home,shortest,far,close,nav.doors.find(d=>d.siteId==="AT-002")]){
      c.ops.length=0;
      chart.draw(c,{selected},"approach");
      const {clientWidth:w,clientHeight:h}=c;
      const a=chart.point(c,20,15),b=chart.point(c,20+w*.75,15+h*.75);
      assert.ok(Math.abs((b.x-a.x)/w-(b.z-a.z)/h)<1e-8);
      const fit=[...selected.building.ring,...selected.path];
      if(selected===home)fit.push(data.home.stop);
      for(const [x,z] of fit){
        const u=(x-a.x)*w/(b.x-a.x),v=(z-a.z)*h/(b.z-a.z);
        assert.ok(u>=15&&v>=15&&w-u>=15&&h-v>=15,selected.title);
      }
      assert.ok(c.labels().includes("N"));
      assert.ok(c.labels().some(s=>/^\d+ m$/.test(s)));
      const fills=c.ops.filter(([op])=>op==="fill").map(o=>o[1]);
      assert.ok(fills.includes("#df532f")&&fills.includes("#e5a331")&&fills.includes("#116c68"));
      assert.equal(fills.includes("#306ca0"),selected===home);
      assert.ok(!c.ops.some(([op,n])=>op==="rotate"&&n===player.yaw));
    }
  }
});

test("the plan can show a gate without inventing a missing approach",()=>{
  const c=surface(330,240),selected={...nav.doors[0],path:[]};
  chart.draw(c,{selected},"approach");
  const fills=c.ops.filter(([op])=>op==="fill").map(o=>o[1]);
  assert.ok(fills.includes("#df532f")&&fills.includes("#e5a331"));
  assert.ok(!fills.includes("#116c68"));
});

test("every registered approach fits a single projection without cropping its path",()=>{
  const c=surface(330,240);
  for(const selected of nav.doors){
    c.ops.length=0;
    chart.draw(c,{selected},"approach");
    const a=chart.point(c,20,15),b=chart.point(c,20+330*.75,15+240*.75);
    for(const [x,z] of [...selected.building.ring,...selected.path]){
      assert.ok(x>a.x&&x<b.x&&z>a.z&&z<b.z,selected.doorId);
    }
  }
});

test("the base is cached and every building with an in-bounds door can be picked",()=>{
  const c=surface(600),base=surface(600);
  let created=0;
  c.ownerDocument={createElement(){created++;return base;}};
  chart.draw(c,player,"plan");
  chart.draw(c,{...player,yaw:2,trip:"open"},"plan");
  assert.equal(created,1);
  assert.equal(c.ops.filter(([op])=>op==="drawImage").length,2);
  const x0=245,y0=240,metres=chart.point(c,x0+1,y0).x;
  for(const d of nav.doors){
    const ring=d.building.ring;
    const mid=i=>ring.reduce((s,p)=>s+p[i],0)/ring.length;
    const p=chart.point(c,x0+mid(0)/metres,y0+mid(1)/metres);
    assert.equal(nav.pick(p.x,p.z).building.id,d.building.id);
  }
});

test("regional chart shows both full paths at the same scale and indicates closure",()=>{
  for(const closed of [false,true]){
    const c=surface(308,145);
    chart.draw(c,{...player,closed,wet:true},"route");
    const labels=c.labels();
    for(const text of ["Marindi","Varen","8.3 km","51.5 km"])assert.ok(labels.includes(text),text);
    assert.equal(labels.some(s=>/closed/i.test(s)),closed);
    const lines=c.ops.filter(([op])=>op==="lineTo");
    assert.ok(lines.length>=data.journeys.open.points.length+data.journeys.closed.points.length-2);
    for(const [,x,z] of lines)assert.ok(x>=0&&x<=308&&z>=0&&z<=145);
    const directLabel=c.ops.findIndex(([op,text])=>op==="fillText"&&text==="8.3 km");
    const [,u,v]=c.ops.slice(0,directLabel).findLast(([op])=>op==="moveTo");
    assert.ok(v>110 && u>120,"direct distance leader starts on the southern alignment");
  }
});
