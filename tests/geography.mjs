// End-to-end GIS build. Supply a NEW directory; retained for inspection.
import {strict as assert} from "node:assert";
import {execFileSync} from "node:child_process";
import {readFileSync} from "node:fs";
import {resolve,join} from "node:path";
import {fileURLToPath} from "node:url";
const directory=resolve(process.argv[2]);
const run=(tool,...args)=>execFileSync(tool,args,{encoding:"utf8",maxBuffer:24*1024*1024});
const script=fileURLToPath(new URL("../scripts/export_geography.mjs",import.meta.url));
console.log(run(process.execPath,script,directory).trim());
const gpkg=join(directory,"solmara.gpkg");
const sql=statement=>run("sqlite3","-readonly",gpkg,statement).trim();
const count=table=>Number(sql("SELECT count(*) FROM "+table));
assert.equal(sql("PRAGMA integrity_check"),"ok");
assert.equal(sql("PRAGMA foreign_key_check"),"");
const layer=name=>JSON.parse(run("ogr2ogr","-f","GeoJSON","/vsistdout/",gpkg,name,"-t_srs","EPSG:4326")).features;
for(let level=0;level<=3;level++) {
  const name="adm"+level;
  const expected=JSON.parse(readFileSync(new URL("../data/administrative/solmara-"+name+".geojson",import.meta.url))).features;
  const actual=layer(name);
  assert.equal(actual.length,[1,4,12,66][level]);
  for(const [i,f] of expected.entries()) {
    const entry=actual[i];
    for(const key of ["admin_code","parent_code","seat_id","adm_level"])
      assert.equal(entry.properties[key]??"",f.properties[key]??"");
    const round=(key,n)=>typeof n==="number"?+n.toFixed(7):n;
    assert.equal(JSON.stringify(entry.geometry,round),JSON.stringify(f.geometry,round),f.properties.admin_code);
  }
}
assert.equal(count("places"),415);
assert.equal(count("rivers"),99);
assert.equal(sql("SELECT COUNT(DISTINCT source_id) FROM rivers"),"99");
assert.equal(sql("SELECT COUNT(*) FROM water_reaches w LEFT JOIN rivers r ON w.river_id=r.source_id WHERE w.river_id IS NOT NULL AND (r.name IS NULL OR w.river_name!=r.name OR r.basin_id!=w.basin_id)"),"0");
assert.equal(sql("SELECT count(*) FROM (SELECT river_id, count(*) AS n FROM water_reaches WHERE river_id IS NOT NULL GROUP BY river_id) w JOIN rivers r ON r.source_id=w.river_id AND w.n=r.reach_count"),"99");
assert.ok(count("street_crossings")>=3);
assert.equal(sql("SELECT count(*) FROM street_crossings c LEFT JOIN water_reaches r ON c.reach_id=r.reach_id WHERE r.reach_id IS NULL"),"0");
assert.equal(count("lakes"),2);
assert.equal(count("summits"),3);
assert.equal(count("communities"),33);
assert.equal(count("services"),70);
assert.equal(count("farm_plots"),JSON.parse(readFileSync(new URL("../data/country/farmland.geojson",import.meta.url))).features.length);
assert.ok(Number(sql("SELECT count(*) FROM farm_plots WHERE display=1"))>600);
assert.equal(sql("SELECT count(*) FROM places p JOIN adm3 a ON p.commune_code=a.admin_code JOIN basin_outlets b ON p.basin_id=b.basin_id"),"415");
assert.equal(sql("SELECT count(*) FROM crossings c LEFT JOIN water_reaches r ON c.reach_id=r.reach_id WHERE c.kind!='causeway' AND r.reach_id IS NULL"),"0");
assert.ok(count("masts")>24);
assert.ok(count("contours")>100);
assert.equal(sql("SELECT count(DISTINCT place_id) FROM places WHERE elevation_m>0"),"415");
for(const table of sql("SELECT table_name FROM gpkg_geometry_columns").split("\n")) {
  assert.match(table,/^[a-z0-9_]+$/);
  assert.equal(sql("SELECT count(*) FROM "+table+" WHERE geom IS NULL"),"0",table);
  const validity=run("ogrinfo","-ro","-q",gpkg,"-dialect","SQLite","-sql",
    "SELECT COUNT(*) AS bad FROM "+table+" WHERE NOT ST_IsValid(geom) OR ST_IsEmpty(geom)");
  assert.match(validity,/bad \(Integer\d*\) = 0/,table);
}
for (const [name,maximum] of [["elevation",3000],["mobile",4],["mobile_atlas",4],["landcover",6],["outlet",null],["flow_direction",8]]) {
  const path=join(directory,name+".tif");
  const info=JSON.parse(run("gdalinfo","-json","-mm",path));
  assert.deepEqual(info.size,[361,361]);
  assert.match(info.coordinateSystem.wkt,/EPSG",4326/);
  const [x,dx,,y,,dy]=info.geoTransform;
  assert.ok(Math.abs(x+180.5*dx-79.6)<1e-8 && Math.abs(y+180.5*dy+10.4)<1e-8);
  assert.ok(dx>0 && dy<0);
  if(maximum) assert.equal(info.bands[0].computedMax,maximum,name);
  assert.equal(info.bands[0].noDataValue,-9999);
}
assert.ok(count("water_reaches")>100 && count("transport_edges")>60);
const check=run("ogrinfo","-ro","-q",gpkg,"-dialect","SQLite","-sql",
  "SELECT COUNT(*) AS bad FROM crossings c JOIN water_reaches r ON c.reach_id=r.reach_id WHERE NOT ST_Intersects(c.geom,r.geom)");
assert.match(check,/bad \(Integer\d*\) = 0/);
assert.equal(sql("SELECT count(*) FROM water_reaches r LEFT JOIN water_nodes n ON r.to_id=n.node_id WHERE n.node_id IS NULL"),"0");
assert.equal(sql("SELECT count(*) FROM transport_edges r LEFT JOIN transport_nodes n ON r.to_node=n.node_id WHERE n.node_id IS NULL"),"0");
assert.throws(()=>execFileSync(process.execPath,[script,directory],{stdio:"pipe"}),/EEXIST/);
console.log("GeoPackage, administrative geometry, references, raster bounds and protected output passed.");
