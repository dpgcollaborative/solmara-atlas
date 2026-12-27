// Export only the regional network used by the physical atlas. Household streets
// and private approaches are a separate layer in the country model.
import {execFileSync} from "node:child_process";
import {globSync,readFileSync} from "node:fs";
import {dirname,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {reachId} from "./hydrography.mjs";

export const travelSettings=JSON.parse(readFileSync(new URL("../data/source/travel.json", import.meta.url),"utf8"));

// Each portable edge is self-contained. In the combined mode people use
// a vehicle where available and walk on paths and at closed road sections.
function speeds(edge) {
  for (const [season,settings] of Object.entries(travelSettings.seasons)) {
    const vehicle=edge[season+"_road"], vessel=edge.kind==="ferry";
    const walking=settings.footKmh[edge.class];
    const driving=settings.roadKmh[edge.class];
    const combined=vessel ? settings.ferries[edge.ferry_id].speedKmh : vehicle ? driving : walking;
    for (const [mode,kmh] of Object.entries({foot:walking,road:driving,ferry:combined})) {
      const field=season+"_"+mode;
      if (edge[field] && !(Number.isFinite(kmh) && kmh>0)) throw new Error("Missing speed for "+edge.edge_id);
      edge[field+"_kmh"]=edge[field]?kmh:0;
    }
  }
  return edge;
}

const geographic=([x,z])=>[79.6+x/109.45,-10.4-z/110.61];
const distance=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1]);
const feature=(type,coordinates,properties)=>({type:"Feature",geometry:{type,coordinates},properties});
const key=p=>p.map(x=>Math.round(x*1e6)).join("_"); // millimetres in the model
const epsilon=.000001;

function sourceRows(file,sql) {
  const source=fileURLToPath(new URL("../data/source/"+file,import.meta.url));
  const args=["-f","GeoJSON","/vsistdout/",source,"-dialect","SQLite","-sql",sql,
              "-t_srs","EPSG:4326","-lco","COORDINATE_PRECISION=6"];
  let output;
  try {
    output=execFileSync("ogr2ogr",args);
  } catch (error) {
    // QGIS on macOS also ships the GDAL executable, outside the shell PATH.
    if (error.code!=="ENOENT" || process.platform!=="darwin") throw error;
    const exe=globSync("/Applications/QGIS*.app/Contents/MacOS/ogr2ogr").sort().at(-1);
    if (!exe) throw error;
    const proj=resolve(dirname(exe),"../Resources/qgis/proj");
    output=execFileSync(exe,args,{env:{...process.env,PROJ_DATA:proj}});
  }
  return JSON.parse(output).features;
}

// The web vectors omit names and source IDs, and simplify intermediate
// vertices. Match every original part's two endpoints at Atlas precision,
// including both pieces of the causeway. Never infer IDs from row order.
function sourceIndex() {
  const rows=sourceRows("solmara-2026.4.gpkg",
    `SELECT fid+0 AS source_fid,source_id,name,road_class,geom,
            NULL AS ferry_id,NULL AS from_port_id,NULL AS to_port_id FROM roads
       UNION ALL
       SELECT fid+0,NULL,name,'ferry',geom,ferry_id,from_port_id,to_port_id FROM ferry_routes`);
  function signature(type,geometry) {
    const lines=geometry.type==="LineString" ? [geometry.coordinates] : geometry.coordinates;
    return JSON.stringify([type,...lines.map(line=>[line[0],line.at(-1)])]);
  }
  const lookup=new Map();
  for (const {properties:p,geometry} of rows) {
    const id=signature(p.road_class,geometry);
    if (lookup.has(id)) throw new Error("Ambiguous transport source "+id);
    lookup.set(id,p);
  }
  return f=>{
    const id=signature(f.properties.class ?? "ferry",f.geometry);
    const match=lookup.get(id);
    if (!match || match.ferry_id!==(f.properties.code ?? null)) throw new Error("Unmatched transport source "+id);
    return match;
  };
}

function nearest(p,lines) {
  let best={distance:Infinity};
  for (const line of lines) {
    for (let i=1;i<line.points.length;i++) {
      const [x,z]=line.points[i-1],[u,v]=line.points[i];
      const dx=u-x,dz=v-z;
      const t=Math.max(0,Math.min(1,((p[0]-x)*dx+(p[1]-z)*dz)/(dx*dx+dz*dz)));
      const point=[x+dx*t,z+dz*t], d=distance(point,p);
      if (d<best.distance) best={line,point,distance:d,at:i-1+t};
    }
  }
  return best;
}

// Both directions share the same permissions. "ferry" is the Atlas combined
// mode, with walking or available road travel on land and one booked crossing.
function permissions(type,closed,boarding) {
  const vessel=type==="ferry", vehicle=!vessel && type!=="trail";
  return {
    dry_road:+vehicle,rainy_road:+(vehicle && !closed),
    dry_foot:+(!vessel && !boarding),rainy_foot:+(!vessel && !boarding),
    dry_ferry:1,rainy_ferry:1,
  };
}

export function transport(data,grid) {
  if (!grid.access || !grid.water) throw new Error("Transport requires the current network and drainage grid");
  const atlas={...data.atlas,...data.atlas.derivation};
  const sourceFor=sourceIndex();
  const lines=grid.access.roads.map(road=>{
    const meta=sourceFor(atlas.roads.features[road.feature]);
    return {...road,meta,cuts:new Map()};
  });
  const nodes=new Map(),transport_edges=[],crossings=[];
  function node(p,kind="junction",extra={},xy=geographic(p)) {
    const id=key(p);
    if (!nodes.has(id)) {
      const node_id="TN-"+(extra.settlement_id ?? extra.port_id ?? id);
      nodes.set(id,feature("Point",xy,{node_id,kind,settlement_id:null,port_id:null,name:null,
        elevation_m:grid.elevation(...p),degree:0,...extra}));
    }
    return nodes.get(id);
  }
  function cut({line,at,point}) {
    // A projected connector can be a fraction of a millimetre short of
    // an existing vertex. Split exactly once at the shared coordinate.
    const vertex=Math.round(at);
    if (key(line.points[vertex])===key(point)) at=vertex;
    const n=node(point);
    line.cuts.set(n.properties.node_id,{at,n});
    return n;
  }
  function link(from,to,coordinates,kind,type,extra={},closed=false,boarding=false) {
    const from_node=from.properties.node_id,to_node=to.properties.node_id;
    if (from_node===to_node) throw new Error("Transport loop at "+from_node);
    const xy=[from.geometry.coordinates,...coordinates,to.geometry.coordinates];
    let length=0;
    for(let i=1;i<xy.length;i++) length+=distance(grid.project(xy[i-1]),grid.project(xy[i]));
    // The local road and Murek trail share both end nodes near South Cape.
    const edge_id="TE-"+kind+"-"+(extra.source_fid ?? "link")+"-"+from_node+"-"+to_node;
    from.properties.degree++;
    to.properties.degree++;
    transport_edges.push(feature("LineString",xy,speeds({edge_id,from_node,to_node,kind,class:type,
      bidirectional:1,length_m:length*1000,name:null,source_layer:null,source_fid:null,source_id:null,
      feature:null,part:null,ferry_id:null,dry_wait_min:0,rainy_wait_min:0,
      ...permissions(type,closed,boarding),...extra})));
  }

  // Register exact anchors before splitting. Edor and Corga intentionally
  // remain isolated points so a join to all 66 settlements is lossless.
  for (const {geometry,properties:p} of atlas.settlements.features) {
    const xy=geometry.coordinates, point=grid.project(xy);
    const n=node(point,"settlement",{settlement_id:p.id,name:p.name},xy);
    const target=nearest(point,lines);
    if (target.distance>.1) continue;
    const junction=cut(target);
    if (junction!==n) link(n,junction,[],"settlement_link",target.line.class,{},target.line.closedInRain);
  }

  // This is the one local path needed to join a regional component. The
  // Arindel road terminates just outside Davesa. The last few metres from
  // Davesa to the eastern road are already covered by its settlement link.
  const streets=JSON.parse(readFileSync(new URL("../data/country/streets.geojson",import.meta.url))).features
    .map((f,i)=>({...f,properties:{source_fid:i+1,name:f.properties.name,kind:f.properties.kind}}))
    .filter(f=>f.properties.name==="Davesa shore path" && f.properties.kind==="path");
  if (streets.length!==1) throw new Error("Missing or ambiguous Davesa shore path");
  const [shore]=streets;
  const path=shore.geometry.coordinates;
  const west=nearest(grid.project(path[0]),lines);
  const east=nodes.get(key(grid.project(path[2])));
  if (west.distance>.02 || east?.properties.settlement_id!=="ST-0526") {
    throw new Error("Davesa shore path does not reach the Arindel road");
  }
  link(cut(west),east,path.slice(1,2),"local_path","trail",{source_layer:"streets",source_fid:shore.properties.source_fid,name:shore.properties.name});

  // Ferry terminals use the Atlas port IDs. The 186 m Carrowen approach
  // is the authored walking connection. Salvet Quay has a short boarding link.
  function wait(ferry,season) {
    const waits=new Set(data.travel.times.features
      .filter(({properties:p})=>p.ferryRouteId===ferry && p.season===season && p.status==="reachable")
      .map(f=>f.properties.ferryWaitMinutes));
    const [minutes]=waits;
    if (waits.size!==1 || !Number.isFinite(minutes) || minutes<0) {
      throw new Error("Ambiguous or missing ferry wait for "+ferry+" in "+season);
    }
    const current=travelSettings.seasons[season].ferries[ferry].waitMinutes;
    if (!Number.isFinite(current) || current<0) throw new Error("Invalid wait for "+ferry);
    return current;
  }
  for (const f of atlas.ferries.features) {
    const {source_fid,name,ferry_id,from_port_id,to_port_id}=sourceFor(f);
    const points=f.geometry.coordinates;
    function landing(xy,port_id,name) {
      const p=grid.project(xy), n=node(p,"port",{port_id,name},xy);
      const approach=port_id==="PT-0271";
      const target=nearest(p,lines);
      if (target.distance>(approach ? .3 : .02)) throw new Error("Disconnected landing "+port_id);
      const junction=cut(target);
      if (junction!==n) link(n,junction,[],"terminal_link","trail",{ferry_id},false,!approach);
      return n;
    }
    const a=landing(points[0],from_port_id,f.properties.origin);
    const b=landing(points.at(-1),to_port_id,f.properties.destination);
    const dry_wait_min=wait(ferry_id,"dry"), rainy_wait_min=wait(ferry_id,"rainy");
    link(a,b,points.slice(1,-1),"ferry","ferry",{name,source_layer:"ferry_routes",
      source_fid,ferry_id,dry_wait_min,rainy_wait_min});
  }

  // The fitter pins intersections on both alignments. Split at shared
  // vertices, and retain separate short links for the 20 m travel snaps.
  const seen=new Map();
  for (const line of lines) {
    for (const [at,point] of line.points.entries()) {
      const current={line,at,point}, other=seen.get(key(point));
      if (other) cut(other);
      if (other || !at || at===line.points.length-1) cut(current);
      seen.set(key(point),current);
    }
  }
  for (const line of lines) for (const p of [line.points[0],line.points.at(-1)]) {
    const target=nearest(p,lines.filter(l=>l!==line));
    if (target.distance>epsilon && target.distance<=.02) {
      const type=[line.class,target.line.class].includes("trail") ? "trail" : line.class;
      link(node(p),cut(target),[],"junction_link",type,{},line.closedInRain || target.line.closedInRain);
    }
  }

  const reaches=grid.water.rivers.map((points,i)=>({points,i}));
  for (const {feature:sourceFeature,part,point,kind} of grid.access.crossings) {
    const line=lines.find(r=>r.feature===sourceFeature && r.part===part);
    const onRoad=nearest(point,[line]);
    if (onRoad.distance>epsilon) throw new Error("Crossing outside alignment at "+point);
    const n=cut(onRoad);
    const {source_fid,source_id,name}=line.meta;
    let reach_id=null, season=null;
    if (kind!=="causeway") {
      const water=nearest(point,reaches);
      if (water.distance>epsilon) throw new Error("Crossing outside reach at "+point);
      reach_id=reachId(grid,water.line.points);
      season=grid.water.seasonal[water.line.i]?"intermittent":"perennial";
    }
    const {node_id}=n.properties;
    crossings.push(feature("Point",n.geometry.coordinates,{crossing_id:"TC-"+node_id,kind,node_id,
      class:line.class,name,feature:sourceFeature,part,source_layer:"roads",source_fid,source_id,reach_id,season}));
    if (n.properties.kind==="junction") n.properties.kind=kind;
  }

  for (const line of lines) {
    const {feature:sourceFeature,part,class:type,points,closedInRain,meta}=line;
    const {source_fid,source_id,name}=meta;
    const closed=season=>travelSettings.seasons[season].closedRoads.some(
      item=>item.sourceId===source_id && item.roadClass===type);
    if(closed("dry") || closed("rainy")!==closedInRain) throw new Error("Viewer and travel closures disagree for "+name);
    const cuts=[...line.cuts.values()].sort((a,b)=>a.at-b.at);
    for(let i=1;i<cuts.length;i++) {
      const a=cuts[i-1], b=cuts[i];
      const inner=points.slice(Math.floor(a.at)+1,Math.ceil(b.at)).map(geographic);
      link(a.n,b.n,inner,"alignment",type,{source_layer:"roads",source_fid,source_id,name,
        feature:sourceFeature,part},closedInRain);
    }
  }
  for (const n of nodes.values()) {
    if (n.properties.kind==="junction" && n.properties.degree===1) n.properties.kind="road_end";
  }
  return {transport_nodes:[...nodes.values()],transport_edges,crossings};
}
