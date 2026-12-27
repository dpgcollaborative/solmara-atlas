const assert=require("node:assert/strict");
const {before,test}=require("node:test");
require("../assets/atlas-data.js");
require("../assets/health-data.js");
require("../assets/registration-data.js");
for (const file of ["heights","land","relief","water","access","signal","model"]) require("../miniature/"+file+".js");

let transport,grid,nodes,edges,crossings,byId,byPlace;
before(async()=>{
  ({transport}=await import("../scripts/transport.mjs"));
  grid=solmaraModel(solmara,solmaraHeights,true);
  ({transport_nodes:nodes,transport_edges:edges,crossings}=transport(solmara,grid));
  byId=new Map(nodes.map(n=>[n.properties.node_id,n]));
  byPlace=new Map(nodes.filter(n=>n.properties.settlement_id).map(n=>[n.properties.settlement_id,n.properties.node_id]));
});

test("transport forms a noded WGS84 graph with verified source identifiers",()=>{
  assert.equal(byId.size,nodes.length);
  assert.equal(byPlace.size,66);
  assert.equal(new Set(edges.map(e=>e.properties.edge_id)).size,edges.length);
  const degree=new Map(nodes.map(n=>[n.properties.node_id,0]));
  const sources=new Set();
  for (const {geometry,properties:p} of edges) {
    assert.equal(geometry.type,"LineString");
    assert.notEqual(p.from_node,p.to_node);
    const line=geometry.coordinates;
    for (let i=1;i<line.length;i++) assert.notDeepEqual(line[i-1],line[i],p.edge_id);
    for (const [id,xy] of [[p.from_node,line[0]],[p.to_node,line.at(-1)]]) {
      assert.deepEqual(byId.get(id).geometry.coordinates,xy);
      degree.set(id,degree.get(id)+1);
    }
    assert.ok(p.length_m>0);
    if (p.source_layer==="roads") {
      assert.equal(p.class,solmara.atlas.roads.features[p.feature].properties.class);
      assert.equal(p.source_fid,p.feature+1);
      sources.add(p.feature+"/"+p.part);
      if (p.source_id===18) {
        assert.equal(p.name,"West Coast Road");
        assert.deepEqual([p.dry_road,p.rainy_road,p.dry_foot,p.rainy_foot],[1,0,1,1]);
      }
    }
  }
  assert.equal(sources.size,46);
  assert.ok(edges.some(e=>e.properties.source_id===18));
  for (const [id,node] of byId) {
    const {properties:p,geometry:g}=node;
    assert.equal(g.type,"Point");
    assert.ok(g.coordinates[0]>78 && g.coordinates[0]<81 && g.coordinates[1]<-9 && g.coordinates[1]>-12);
    assert.equal(p.degree,degree.get(id));
    assert.equal(!p.degree,["ST-0542","ST-0737"].includes(p.settlement_id));
    if(p.settlement_id) assert.deepEqual(g.coordinates,solmara.atlas.settlements.features
      .find(s=>s.properties.id===p.settlement_id).geometry.coordinates);
  }
});

function reachable(start,mode) {
  const visited=new Set([start]);
  for(const node of visited) for (const {properties:p} of edges) {
    if(!p[mode]) continue;
    if (p.from_node===node) visited.add(p.to_node);
    if (p.to_node===node) visited.add(p.from_node);
  }
  return visited;
}
test("regional components and all published service reachability agree in both seasons",()=>{
  assert.equal(reachable(byPlace.get("ST-0739"),"dry_ferry").size,nodes.length-2);
  const hospitals=solmaraHealth.features.filter(f=>f.properties.level.endsWith("-hospital"));
  const offices=solmaraRegistration.features;
  assert.equal(hospitals.length,14);
  assert.equal(offices.length,22);
  assert.ok(offices.every(f=>f.properties.id!=="PS-007"));
  let checked=0;
  for(const {properties:p} of solmara.travel.times.features) {
    if (p.mode==="ferry") continue;
    const start=byPlace.get(p.settlementId);
    const reached=reachable(start,p.season+"_"+p.mode);
    const sites=p.destinationType==="hospital"?hospitals:offices;
    const reachableSites=sites.filter(f=>reached.has(byPlace.get(f.properties.settlementId)));
    const available=reachableSites.length>0;
    if (p.status==="reachable") {
      assert.ok(reachableSites.some(f=>f.properties.id===p.destinationId), p.travelId);
    }
    const hasLink=edges.some(({properties:e})=>(e.from_node===start || e.to_node===start) && e["dry_"+p.mode]);
    assert.equal(available?"reachable":hasLink?"unreachable":"off-network",p.status,p.travelId);
    checked++;
  }
  assert.equal(checked,264);
});

test("the documented Davesa shore path joins Arindel only on foot",()=>{
  const {properties:p}=edges.find(e=>e.properties.name==="Davesa shore path");
  assert.equal(p.source_layer,"streets");
  assert.equal(p.source_fid,28);
  assert.ok(p.length_m>510 && p.length_m<530);
  for (const season of ["dry","rainy"]) {
    const here=byPlace.get("ST-0722"), there=byPlace.get("ST-0526");
    assert.ok(reachable(here,season+"_foot").has(there));
    assert.ok(!reachable(here,season+"_road").has(there));
  }
});

test("outer island ferry edges retain source landing IDs, access and waiting times",()=>{
  const sea=edges.filter(e=>e.properties.kind==="ferry");
  assert.equal(sea.length,2);
  for (const [id,from,to,dry,rain] of [["FR-01","PT-0208","PT-0187",10,25],["FR-02","PT-0271","PT-0739",25,65]]) {
    const {properties:p,geometry}=sea.find(e=>e.properties.ferry_id===id);
    assert.equal(byId.get(p.from_node).properties.port_id,from);
    assert.equal(byId.get(p.to_node).properties.port_id,to);
    assert.deepEqual([p.dry_wait_min,p.rainy_wait_min],[dry,rain]);
    assert.deepEqual([p.dry_road,p.rainy_road,p.dry_foot,p.rainy_foot,p.dry_ferry,p.rainy_ferry],[0,0,0,0,1,1]);
    assert.deepEqual(geometry.coordinates,solmara.atlas.ferries.features.find(f=>f.properties.code===id).geometry.coordinates);
  }
});

test("crossings refer to actual transport nodes and hydrographic reaches",async()=>{
  const {reachId}=await import("../scripts/hydrography.mjs");
  const reaches=new Set(grid.water.rivers.map(line=>reachId(grid,line)));
  assert.equal(crossings.length,grid.access.crossings.length);
  assert.equal(new Set(crossings.map(c=>c.properties.crossing_id)).size,crossings.length);
  for(const {properties:p,geometry:g} of crossings) {
    assert.deepEqual(g,byId.get(p.node_id).geometry);
    const [x,z]=grid.project(g.coordinates);
    assert.ok(grid.access.crossings.some(c=>c.kind===p.kind && c.feature===p.feature &&
      Math.hypot(x-c.point[0],z-c.point[1])<.000001),"viewer and graph agree "+p.crossing_id);
    assert.equal(p.source_fid,p.feature+1);
    assert.ok(edges.some(({properties:e})=>e.source_fid===p.source_fid && e.part===p.part &&
      [e.from_node,e.to_node].includes(p.node_id)));
    if (p.kind==="causeway") assert.equal(p.reach_id,null);
    else assert.ok(reaches.has(p.reach_id));
  }
});

test("every geometric intersection is an explicit graph connection",()=>{
  const segments=[];
  for(const {geometry,properties:p} of edges) {
    const points=geometry.coordinates.map(grid.project);
    for(let i=1;i<points.length;i++) {
      const a=points[i-1],b=points[i],x=b[0]-a[0],z=b[1]-a[1];
      assert.ok(Math.hypot(x,z)>1e-6,p.edge_id);
      for(const {c,d,q} of segments) {
        const u=d[0]-c[0],v=d[1]-c[1],det=x*v-z*u;
        if(Math.abs(det)<1e-12) continue;
        const t=((c[0]-a[0])*v-(c[1]-a[1])*u)/det;
        const s=((c[0]-a[0])*z-(c[1]-a[1])*x)/det;
        if(t<0 || s<0 || t>1 || s>1 || p===q) continue;
        const crossing=[a[0]+x*t,a[1]+z*t];
        const shared=[p.from_node,p.to_node].some(id=>{
          if(id!==q.from_node && id!==q.to_node) return false;
          const xy=grid.project(byId.get(id).geometry.coordinates);
          return Math.hypot(xy[0]-crossing[0],xy[1]-crossing[1])<1e-6;
        });
        assert.ok(shared,p.edge_id+" crosses "+q.edge_id+" without a node");
      }
      segments.push({c:a,d:b,q:p});
    }
  }
});

test("each permitted mode carries its own effective speed for offline routing",()=>{
  for (const {properties:p} of edges) {
    for (const season of ["dry", "rainy"]) {
      for (const mode of ["road", "foot", "ferry"]) {
        const field=season+"_"+mode;
        if(p[field]) assert.ok(p[field+"_kmh"]>0,p.edge_id+" "+field);
        else assert.equal(p[field+"_kmh"],0);
      }
    }
    if (p.kind==="ferry" && p.ferry_id==="FR-02") assert.equal(p.rainy_ferry_kmh,20);
    if (p.dry_road && !p.rainy_road) assert.equal(p.rainy_ferry_kmh,3);
  }
});

test("source identities and seasonal wait times must be unambiguous",()=>{
  const atlas=structuredClone(solmara.atlas);
  atlas.derivation.roads.features[0].geometry.coordinates[0][0]+=.001;
  assert.throws(()=>transport({...solmara,atlas},grid),/Unmatched transport source/);
  const travel=structuredClone(solmara.travel);
  const trip=travel.times.features.find(f=>f.properties.ferryRouteId==="FR-01" && f.properties.season==="rainy");
  trip.properties.ferryWaitMinutes++;
  assert.throws(()=>transport({...solmara,travel},grid),/Ambiguous or missing ferry wait/);
});
