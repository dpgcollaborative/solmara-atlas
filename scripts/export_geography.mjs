// Build a new, independent national dataset. Never modify a source GeoPackage.
import {execFileSync} from "node:child_process";
import {mkdirSync,mkdtempSync,readFileSync,writeFileSync,unlinkSync,rmdirSync} from "node:fs";
import {tmpdir} from "node:os";
import {resolve,join} from "node:path";
import {fileURLToPath} from "node:url";
import {nameRivers} from "./river_names.mjs";
import {hydrography} from "./hydrography.mjs";
import "../data/source/atlas-2026.4.js";
import "../miniature/heights.js";
import "../miniature/land.js";
import "../miniature/relief.js";
import "../miniature/water.js";
import "../miniature/access.js";
import "../miniature/signal.js";
import "../miniature/model.js";
import "../miniature/details.js";
import "../miniature/cover.js";

if(process.argv.length!==3) throw Error("Supply a new output directory");
const root=fileURLToPath(new URL("../",import.meta.url));
const dir=resolve(process.argv[2]);
mkdirSync(dir);
const gpkg=join(dir,"solmara.gpkg");
const grid=solmaraModel(solmara,solmaraHeights,true);
const {size,metres,project,step,water,coast}=grid;
const atlas=solmaraModel(solmara,solmaraHeights,false);
const geo=([x,z])=>[79.6+x/109.45,-10.4-z/110.61];
const point=(xy,properties)=>({type:"Feature",geometry:{type:"Point",coordinates:geo(xy)},properties});
const source=file=>JSON.parse(readFileSync(join(root,"data",file),"utf8")).features;
function call(tool,args,input) {
  const run=a=>execFileSync(tool,a,{env:{...process.env,GDAL_PAM_ENABLED:"NO"},encoding:"utf8",maxBuffer:24*1024*1024});
  if(!input) return run(args);
  // GDAL probes input formats with seeks. Provide a seekable input even
  // on platforms where pipes can block during a large raster conversion.
  const scratch=mkdtempSync(join(tmpdir(),"solmara-"));
  const file=join(scratch,tool==="ogr2ogr"?"layer.geojson":"grid.asc");
  writeFileSync(file,input,{flag:"wx"});
  try {
    return run(args.map(a=>a==="INPUT"?file:a));
  } finally {
    unlinkSync(file);
    rmdirSync(scratch);
  }
}
const catalog={title:"Solmara physical geography",status:"Canonical fictional geography",baseline:"2026-01-01",
  version:"2026.5",vector_crs:"EPSG:4326",raster_crs:"EPSG:4326",vertical_reference:"Fictional mean sea level, metres",
  grid:{origin:"northwest cell centre",centre:geo([0,0]),nominal_spacing_m:400,size},layers:{},grids:{}};

function layer(name,features,description) {
  if(!features.length) throw Error("Empty layer "+name);
  const first=Object.keys(catalog.layers).length===0;
  call("ogr2ogr",["-f","GPKG",...first?[]:["-update"],gpkg,"INPUT","-nln",name,
    "-a_srs","EPSG:4326","-lco","DESCRIPTION="+description,"-lco","SPATIAL_INDEX=YES",
    "-lco","GEOMETRY_NAME=geom","-lco","FID=ogc_fid"],
    JSON.stringify({type:"FeatureCollection",features}));
  catalog.layers[name]={count:features.length,description};
}

// One sample per model vertex. Preserve the native angular spacings instead
// of resampling through UTM and breaking the receiver-cell addresses.
function raster(name,description,value,type="Float32") {
  const corner=geo([-(size/2)*step,(size/2)*step]);
  const rows=["ncols "+size,"nrows "+size,"xllcorner "+corner[0],"yllcorner "+corner[1],
    "dx "+step/109.45,"dy "+step/110.61,"NODATA_value -9999"];
  for(let j=0;j<size;j++) {
    rows.push(Array.from({length:size},(_,i)=>{
      const v=value(i+j*size);
      if(v==null) return -9999;
      if(!Number.isFinite(v)) throw Error("Non-numeric "+name);
      return v;
    }).join(" "));
  }
  call("gdal_translate",["-q","-of","GTiff","-ot",type,"-a_srs","EPSG:4326",
    "-mo","DESCRIPTION="+description,"-co","TILED=YES","-co","COMPRESS=DEFLATE",
    "INPUT",join(dir,name+".tif")],rows.join("\n")+"\n");
  catalog.grids[name]={type,nodata:-9999,description};
}
const {downstream,area}=water;
const outlet=new Int32Array(metres.length).fill(-1);
for(let k=0;k<outlet.length;k++) {
  if(downstream[k]<0) continue;
  let q=k;
  while(downstream[q]>=0) q=downstream[q];
  outlet[k]=q;
}
const directions=[1,size+1,size,size-1,-1,-size-1,-size,1-size];
raster("elevation","Modelled ground and lake levels in metres",k=>outlet[k]<0?null:metres[k]);
raster("outlet","Receiving sea cell for each catchment, prefix BAS- for joins",k=>outlet[k]<0?null:outlet[k],"Int32");
raster("flow_direction","Receiver direction clockwise from east, codes 1 to 8",k=>outlet[k]<0?null:1+directions.indexOf(downstream[k]-k),"Int16");
raster("contributing_area","Upstream area in nominal square kilometres, including this cell",k=>outlet[k]<0?null:area[k]);
for(const [name,model] of [["mobile_atlas",atlas],["mobile",grid]])
  raster(name,"0 unknown, 1 no service, 2 voice and SMS, 3 patchy 4G, 4 reliable 4G",k=>coast[k]>0?model.coverage[k]:null,"Int16");

const {fields,cover}=solmaraCover(grid,solmaraDetails);
raster("landcover","1 lake, 2 settlement, 3 cropland, 4 open vegetation, 5 woodland, 6 bare rock",k=>cover[k]||null,"Int16");
for(let i=0;i<4;i++) layer("adm"+i,source("administrative/solmara-adm"+i+".geojson"),"Unmodified Atlas administrative level "+i);
layer("islands",solmara.atlas.land.features,"Atlas coastlines with inland water holes");
layer("places",solmara.gazetteer.features.map(f=>{
  const xy=project(f.geometry.coordinates),k=grid.index(...xy);
  return {...f,properties:{...f.properties,elevation_m:+grid.elevation(...xy).toFixed(1),basin_id:"BAS-"+outlet[k],
    mobile:grid.classes[grid.coverage[k]]??"unknown"}};
}),"Atlas gazetteer, interpolated heights and nearest-cell catchments and service");
layer("communities",source("context/communities.geojson"),"Authoritative scenario anchors for access and mobile service");
const displayed=new Set(fields.map(f=>f.source));
layer("farm_plots",source("country/farmland.geojson").map((f,i)=>({
  ...f,properties:{...f.properties,display:+displayed.has(i)}
})),"Valley fields. Display=1 indicates a visible field symbol at miniature scale");
layer("services",source("country/services.geojson"),"Illustrative facility addresses, distinct from regional settlement anchors");
layer("masts",grid.towers.map(t=>point([t.x,t.z],{site_id:"M-"+t.id,name:t.name,service:t.mobile,
  height_m:30,frequency_mhz:900,ground_m:metres[grid.index(t.x,t.z)],kind:t.id.startsWith("ST-")?"community":"relay"})),
  "Illustrative radio sites, not an installed network");
layer("summits",solmaraHeights.filter(p=>[2470,3000,2410].includes(p[2])).map(([lon,lat,h],i)=>{
  const k=grid.index(...project([lon,lat]));
  return point([grid.coord(k%size),grid.coord(Math.floor(k/size))],{peak_id:"SUM-"+(i+1),elevation_m:metres[k],
    source_lon:lon,source_lat:lat,cell:k});
}),"Model summit cells with original Atlas anchor coordinates");
const hydro=hydrography(solmara,grid);
const {transport,travelSettings}=await import("./transport.mjs");
catalog.travel=travelSettings;
const network=transport(solmara,grid);
// Preserve the exact point on both geometries. Floating-point line intersection
// alone is not sufficient for an ST_Intersects join at a bridge. A crossing
// does not create a hydrological junction or a transfer between travel modes.
const streams=new Map(hydro.water_reaches.map(f=>[f.properties.reach_id,f.geometry.coordinates]));
// Detailed streets are independently noded in the facility model. Express
// these crossings as points too, without adding spurious regional transfers.
const streetCrossings=[];
for(const [s,street] of source("country/streets.geojson").entries()) {
  const path=street.geometry.coordinates;
  for(const reach of hydro.water_reaches) {
    const {reach_id,season,kind}=reach.properties;
    if(kind!=="river") continue;
    const line=reach.geometry.coordinates;
    for(let i=1;i<path.length;i++) for(let j=1;j<line.length;j++) {
      const [x,y]=path[i-1],[u,v]=line[j-1];
      const dx=path[i][0]-x,dy=path[i][1]-y,du=line[j][0]-u,dv=line[j][1]-v;
      const det=dx*dv-dy*du;
      if(Math.abs(det)<1e-18) continue;
      const t=((u-x)*dv-(v-y)*du)/det,h=((u-x)*dy-(v-y)*dx)/det;
      if(t<0||t>1||h<0||h>1) continue;
      const coordinates=[x+t*dx,y+t*dy];
      if(streetCrossings.some(f=>f.properties.source_fid===s+1 &&
        f.geometry.coordinates.every((z,k)=>Math.abs(z-coordinates[k])<1e-10))) continue;
      streetCrossings.push({type:"Feature",geometry:{type:"Point",coordinates},properties:{
        crossing_id:"SC-"+(s+1)+"-"+reach_id,source_fid:s+1,name:street.properties.name,
        kind:street.properties.kind==="path"?"footbridge":"bridge",reach_id,season}});
    }
  }
}
for(const crossing of [...network.crossings,...streetCrossings]) {
  const {reach_id,kind}=crossing.properties;
  if(kind==="causeway") continue;
  const line=streams.get(reach_id);
  const point=crossing.geometry.coordinates;
  const [x,z]=project(point);
  let nearest=Infinity,split;
  for(let i=1;i<line.length;i++) {
    const [a,b]=project(line[i-1]),[c,d]=project(line[i]);
    const u=c-a,v=d-b;
    const t=Math.max(0,Math.min(1,((x-a)*u+(z-b)*v)/(u*u+v*v)));
    const distance=Math.hypot(x-a-t*u,z-b-t*v);
    if(distance<nearest) {nearest=distance;split=i;}
  }
  if(!(nearest<1e-6)) throw Error("Crossing off its reach "+reach_id);
  if(!line.some(([lon,lat])=>lon===point[0]&&lat===point[1])) line.splice(split,0,point);
}
const reference=JSON.parse(call("ogr2ogr",["-f","GeoJSON","/vsistdout/",join(root,"data/source/solmara-2026.4.gpkg"),
  "rivers","-t_srs","EPSG:4326"])).features;
const rivers=nameRivers(hydro,reference);
for(const [name,features] of Object.entries(hydro)) layer(name,features,"Drainage network, downstream by vertex order");
layer("rivers",rivers,"Named paths in downstream order. Lake links are connections through open water.");
layer("street_crossings",streetCrossings,"Year-round street crossings. Join to streets using source_fid.");
const contours=JSON.parse(call("gdal_contour",["--quiet","-i","100","-a","height_m","-of","GeoJSON",join(dir,"elevation.tif"),"/vsistdout/"]));
layer("contours",contours.features,"100 m contours from the elevation grid");
const outlets=[];
for(let k=0;k<area.length;k++) {
  if(area[k]===0 || downstream[k]!==-1) continue;
  const xy=[grid.coord(k%size),grid.coord(Math.floor(k/size))];
  outlets.push(point(xy,{basin_id:"BAS-"+k,cell:k,area_km2:+area[k].toFixed(2)}));
}
layer("basin_outlets",outlets,"All receiving sea cells, including direct coastal runoff below channel threshold");
for(const [name,features] of Object.entries(network)) layer(name,features,"Regional transport network, permissions are scenario attributes");
writeFileSync(join(dir,"catalog.json"),JSON.stringify(catalog,null,2)+"\n");
console.log("Wrote "+Object.keys(catalog.layers).length+" layers and "+Object.keys(catalog.grids).length+" rasters in "+dir);
