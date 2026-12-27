const assert = require("node:assert/strict");
const { test } = require("node:test");
require("../data/source/atlas-2026.4.js");
require("../miniature/access.js");

const project = ([lon,lat]) => [(lon - 79.6)*109.45, (-10.4 - lat)*110.61];
const geo = ([x,z]) => [79.6+x/109.45, -10.4-z/110.61];
const distance = (a,b) => Math.hypot(a[0]-b[0], a[1]-b[1]);

function ridge() {
  const size=41, step=.4, coord=i=>step*i-8;
  const metres=new Float64Array(size*size), coast=new Float32Array(size*size);
  for (let k=0;k<metres.length;k++) {
    const x=coord(k%size), z=coord(Math.floor(k/size));
    metres[k]=100+470*Math.exp(-4*(x*x+z*z));
    coast[k]=Math.hypot(x-1.6,z)-.35;
  }
  return {project, size, step, coord, metres, coast};
}
function sampleRoad(type,points) {
  return {properties:{class:type},geometry:{type:"LineString",coordinates:points.map(geo)}};
}

test("a road contours around a steep spur and clears a lake, in either travel direction", () => {
  const road=sampleRoad("main road",[[-3,0],[3,0]]);
  const sample={roads:{features:[road]},settlements:{features:[]}};
  const {roads,leg}=solmaraAccess(ridge(),sample,{rivers:[]});
  const [start,end]=road.geometry.coordinates;
  const points=roads[0].points;
  assert.ok(points.length>2);
  assert.deepEqual(points[0],project(start));
  assert.deepEqual(points.at(-1),project(end));
  for (let i=1;i<points.length;i++) {
    const [x,z]=points[i-1],[u,v]=points[i];
    for (let t=0;t<=1;t+=.1) {
      const p=[x+(u-x)*t,z+(v-z)*t];
      assert.ok(distance(p,[0,0])>.65,"miss the summit");
      assert.ok(distance(p,[1.6,0])>.35,"stay clear of lake");
    }
  }
  const route=leg(start,end);
  assert.equal(route.length,points.length);
  assert.deepEqual(route[0],start);
  assert.deepEqual(route.at(-1),end);
  assert.deepEqual(leg(end,start),route.slice().reverse());
  route.forEach((p,i)=>assert.ok(distance(project(p),points[i])<1e-8));
  const port=geo([4,1]);
  assert.deepEqual(leg(end,port),[end,port]);
});

test("crossing types come from the actual intersections and mapped causeways", () => {
  const sample={settlements:{features:[]},roads:{features:[
    sampleRoad("local road",[[-4,-3],[4,-3]]),
    sampleRoad("trail",[[-4,3],[4,3]]),
    sampleRoad("causeway",[[1,0],[2,0]]),
  ]}};
  const water={rivers:[[[0,-6],[0,-3],[0,6]]]};
  const {crossings,roads}=solmaraAccess(ridge(),sample,water);
  assert.deepEqual(crossings.map(c=>c.kind).sort(),["bridge","causeway","footbridge"]);
  for (const crossing of crossings) {
    const {point,feature,part,angle,kind}=crossing;
    assert.equal(part,0);
    assert.ok(Number.isFinite(angle));
    assert.equal(crossing.class,roads[feature].class);
    if (kind!=="causeway") assert.ok(Math.abs(point[0])<1e-9);
  }
  assert.deepEqual(roads[2].points,sample.roads.features[2].geometry.coordinates.map(project));
});

test("a narrow inlet missed by the grid cannot become a shortcut", () => {
  const sample={settlements:{features:[]},roads:{features:[
    sampleRoad("local road",[[-3,0],[3,0]]),
  ]}};
  const ring=[[-1,-1.5],[-1,-.15],[1,-.15],[1,-1.5],[-1,-1.5]];
  sample.lakes={features:[{geometry:{coordinates:[ring.map(geo)]}}]};
  const {roads}=solmaraAccess(ridge(),sample,{rivers:[]});
  for (const [x,z] of roads[0].points) {
    if (Math.abs(x)<1) assert.ok(z>-.15);
  }
});

require("../miniature/heights.js");
require("../miniature/land.js");
require("../miniature/relief.js");
require("../miniature/water.js");
const {atlas,gazetteer,context,travel}=solmara;
const grid=solmaraLand(atlas,solmaraHeights,gazetteer,volcanicRelief);
const original=structuredClone(atlas.roads);
const {roads,crossings,leg}=solmaraAccess(grid,atlas,grid.water);

function near(p,points,tolerance) {
  for (let i=1;i<points.length;i++) {
    const [x,z]=points[i-1], dx=points[i][0]-x, dz=points[i][1]-z;
    const t=Math.max(0,Math.min(1,((p[0]-x)*dx+(p[1]-z)*dz)/(dx*dx+dz*dz)));
    if (Math.hypot(p[0]-x-t*dx,p[1]-z-t*dz)<=tolerance) return true;
  }
  return false;
}

// Reconstruct the regional graph independently from the displayed lines.
// Source snap distances are 20 m for a junction, 100 m for a settlement.
function connected(a,b) {
  if (near(a[0],b,.02) || near(a.at(-1),b,.02) || near(b[0],a,.02) || near(b.at(-1),a,.02)) return true;
  const side=(p,q,r)=>(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]);
  for (let i=1;i<a.length;i++) for (let j=1;j<b.length;j++) {
    const p=a[i-1],q=a[i],r=b[j-1],s=b[j];
    if (side(p,q,r)*side(p,q,s)<0 && side(r,s,p)*side(r,s,q)<0) return true;
  }
  return false;
}

test("all Atlas junctions, anchor points and both causeways survive realignment", () => {
  assert.deepEqual(atlas.roads,original);
  assert.equal(roads.length,46);
  const old=roads.map(({feature,part,class:type,points})=>{
    const f=original.features[feature];
    const line=f.geometry.type==="LineString" ? f.geometry.coordinates : f.geometry.coordinates[part];
    assert.equal(type,f.properties.class);
    let k=0;
    for (let i=1;i<line.length;i++) {
      const path=leg(line[i-1],line[i]);
      for (const [j,p] of path.entries()) assert.ok(distance(project(p),points[k+j])<1e-8);
      k+=path.length-1;
    }
    assert.equal(k,points.length-1);
    const source=line.map(project);
    assert.deepEqual(points[0],source[0]);
    assert.deepEqual(points.at(-1),source.at(-1));
    if (type==="causeway") assert.deepEqual(points,source);
    return source;
  });
  assert.equal(crossings.filter(c=>c.kind==="causeway").length,2);
  for (let i=0;i<roads.length;i++) for (let j=0;j<i;j++) {
    assert.equal(connected(roads[i].points,roads[j].points),connected(old[i],old[j]),"junction "+i+"/"+j);
  }
  for (const f of atlas.settlements.features) {
    const p=project(f.geometry.coordinates);
    const linked=roads.some(r=>near(p,r.points,.1));
    assert.equal(linked,!["Edor","Corga"].includes(f.properties.name),f.properties.name);
  }
});

test("the Orivale–Sarga road skirts the spur and the Arnyr junction still allows the road to contour", () => {
  const place=name=>project(atlas.settlements.features.find(f=>f.properties.name===name).geometry.coordinates);
  const south=roads.find(r=>near(place("Orivale"),r.points,.001) && near(place("Sarga"),r.points,.001));
  assert.ok(Math.max(...south.points.map(p=>grid.elevation(...p)))<140);
  const arnyr=roads.find(r=>near(place("Arnyr"),r.points,.001));
  const main=roads.find(r=>r.class==="main road" && connected(arnyr.points,r.points));
  for (let i=1;i<main.points.length;i++) {
    const d=distance(main.points[i-1],main.points[i]);
    assert.ok(d<1,"a junction should not freeze an entire long segment");
  }
});

test("mapped dry and rainy access to hospitals and offices survives the West Coast vehicle closure", () => {
  const closures=roads.filter(r=>r.closedInRain);
  assert.equal(closures.length,1);
  const place=name=>project(atlas.settlements.features.find(f=>f.properties.name===name).geometry.coordinates);
  for (const name of ["Osnor","Turga","Lydessa"]) assert.ok(near(place(name),closures[0].points,.001));
  let checked=0;
  for (const season of ["dry","rainy"]) for (const mode of ["road","foot"]) {
    const network=roads.filter(r=>mode==="foot" || r.class!=="trail");
    const open=network.filter(r=>mode==="foot" || season==="dry" || !r.closedInRain);
    for (const destination of ["hospital","office"]) {
      const sites=context.facilities.features.filter(f=>destination==="hospital"
        ? f.properties.level.endsWith("-hospital") : f.properties.level==="cr-office");
      const reachable=new Set(open.filter(r=>sites.some(f=>near(project(f.geometry.coordinates),r.points,.1))));
      for (const route of reachable) for (const r of open) {
        if (!reachable.has(r) && connected(route.points,r.points)) reachable.add(r);
      }
      for (const {properties:p,geometry} of travel.times.features) {
        if (p.season!==season || p.mode!==mode || p.destinationType!==destination) continue;
        const here=project(geometry.coordinates);
        const status=[...reachable].some(r=>near(here,r.points,.1)) ? "reachable"
          : network.some(r=>near(here,r.points,.1)) ? "unreachable" : "off-network";
        assert.equal(status,p.status,p.travelId);
        checked++;
      }
    }
  }
  assert.equal(checked,264);
});

test("proposed bridges sit on both a road or trail and an actual river", () => {
  for (const kind of ["bridge","footbridge"]) {
    const group=crossings.filter(c=>c.kind===kind);
    assert.ok(group.length);
    for (const {feature,part,point} of group) {
      const road=roads.find(r=>r.feature===feature && r.part===part);
      assert.equal(kind==="footbridge",road.class==="trail");
      assert.ok(near(point,road.points,1e-7));
      assert.ok(grid.water.rivers.some(line=>near(point,line,1e-7)));
    }
  }
});

// Compare sustained grade over one 400 m grid interval. Avoid inferring
// construction-scale cuts or switchbacks from individual mesh facets.
function steepest(points) {
  let maximum=0, offset=0;
  const samples=[];
  for (let i=1;i<points.length;i++) {
    const [x,z]=points[i-1],[u,v]=points[i], run=distance(points[i-1],points[i]);
    for (;offset<run;offset+=.025) {
      const h=grid.elevation(x+(u-x)*offset/run,z+(v-z)*offset/run);
      if (samples.length>=16) maximum=Math.max(maximum,Math.abs(h-samples.at(-16))/400);
      samples.push(h);
    }
    offset-=run;
  }
  return maximum;
}

test("contour routing reduces sustained grades in each class on identical terrain", () => {
  for (const [type,limit] of [["main road",.14],["local road",.16],["trail",.20]]) {
    let before=0,after=0;
    for (const road of roads.filter(r=>r.class===type)) {
      const {geometry:g}=original.features[road.feature];
      const line=g.type==="LineString" ? g.coordinates : g.coordinates[road.part];
      before=Math.max(before,steepest(line.map(project)));
      after=Math.max(after,steepest(road.points));
    }
    assert.ok(after<before*.8 && after<limit,type+" "+before+" to "+after);
  }
});

test("published foot and vehicle legs follow the fitted network even when split at junctions", () => {
  for (const {geometry,properties} of travel.routes.features) {
    if (properties.mode==="ferry") continue;
    const points=geometry.coordinates;
    let last=points[0];
    for (let i=1;i<points.length;i++) {
      const line=leg(points[i-1],points[i]);
      assert.deepEqual(line[0],last,properties.travelId);
      last=line.at(-1);
      for (let j=1;j<line.length;j++) {
        const a=project(line[j-1]),b=project(line[j]);
        assert.ok(distance(a,b)>.0001,"avoid duplicate vertices at rounded junctions");
        const p=[(a[0]+b[0])/2,(a[1]+b[1])/2];
        assert.ok(roads.some(r=>near(p,r.points,.02)),properties.travelId+" "+i);
      }
    }
    assert.deepEqual(last,points.at(-1));
  }
});

test("only mapped causeways and ferry lines span Atlas water", () => {
  const rings=[atlas.land,atlas.lakes].flatMap(layer=>layer.features.map(f=>f.geometry.coordinates[0].map(project)));
  const onLand=([x,z])=>{
    let inside=false;
    for (const ring of rings) for (let i=1;i<ring.length;i++) {
      const [a,b]=ring[i-1],[u,v]=ring[i];
      if ((b>z)!==(v>z) && x<a+(u-a)*(z-b)/(v-b)) inside=!inside;
    }
    return inside;
  };
  const ferries=atlas.ferries.features.map(f=>{
    const route=f.geometry.coordinates;
    for (let i=1;i<route.length;i++) {
      assert.deepEqual(leg(route[i-1],route[i]),route.slice(i-1,i+1));
    }
    return {points:route.map(project),class:"ferry",feature:f.properties.code};
  });
  for (const {class:type,feature,points} of roads.concat(ferries)) {
    if (type==="causeway") continue;
    for (let i=1;i<points.length;i++) {
      const a=points[i-1],b=points[i],n=Math.ceil(distance(a,b)/.05);
      // Midpoints avoid rounding ambiguity at a landing on the shore.
      for (let j=0;j<n;j++) {
        const p=a.map((v,k)=>v+(b[k]-v)*(j+.5)/n);
        assert.equal(onLand(p),type!=="ferry",type+" "+feature+" "+i);
      }
    }
  }
});

test("fitted regional roads keep authored urban street intersections within travel tolerance",()=>{
  const source=JSON.parse(require("node:fs").readFileSync(require.resolve("../data/country/streets.geojson")));
  for (const {geometry,properties} of source.features) {
    const local=geometry.coordinates.map(project);
    for(const road of roads) {
      const g=original.features[road.feature].geometry;
      const line=(g.type==="LineString" ? g.coordinates : g.coordinates[road.part]).map(project);
      for (let i=1;i<local.length;i++) for(let j=1;j<line.length;j++) {
        const a=local[i-1],b=local[i],c=line[j-1],d=line[j];
        const dx=b[0]-a[0],dz=b[1]-a[1],u=d[0]-c[0],v=d[1]-c[1];
        const det=dx*v-dz*u;
        if(Math.abs(det)<1e-12) continue;
        const t=((c[0]-a[0])*v-(c[1]-a[1])*u)/det;
        const s=((c[0]-a[0])*dz-(c[1]-a[1])*dx)/det;
        if(t<0 || t>1 || s<0 || s>1) continue;
        assert.ok(near([a[0]+t*dx,a[1]+t*dz],road.points,.02),properties.name);
      }
    }
  }
});
