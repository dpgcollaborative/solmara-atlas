"use strict";
const { readFileSync } = require("node:fs"),
  { join } = require("node:path"),
  { gunzipSync } = require("node:zlib");
function make(dir = __dirname) {
  const { regionalEngine, Graph, rules } = require(join(dir, "model.cjs"));
  function payload(file, start) {
    const raw = readFileSync(join(dir, file), "utf8").trim();
    if (!raw.startsWith(start) || !raw.endsWith(";")) throw Error("Invalid " + file);
    return JSON.parse(raw.slice(start.length, -1));
  }
  const study = payload("journeys.js", "const study="),
    table = payload("timetable.js", "const timetable=");
  const engine = regionalEngine(study, table, rules),
    data = new Map();
  function get(key) {
    if (!Object.hasOwn(study.network.places, key)) throw Error("Unknown place");
    if (!data.has(key)) {
      const raw = readFileSync(join(dir, "places", key + ".js"), "utf8");
      const m = /^receive\("([A-Za-z0-9+/=]+)"\);?\s*$/.exec(raw);
      if (!m) throw Error("Invalid place file");
      const d = JSON.parse(gunzipSync(Buffer.from(m[1], "base64")));
      if (d.key !== key) throw Error("Mismatched place");
      d.graph = new Graph(d);
      data.set(key, d);
      if (data.size > 3) data.delete(data.keys().next().value);
    }
    return data.get(key);
  }
  function run(input) {
    const o = engine.clean(input),
      target = engine.sites.get(o.site)?.place_id;
    const selected = {};
    if (o.door) selected[o.place] = get(o.place);
    if (target) selected[target] = get(target);
    return engine.trip(o, selected);
  }
  return { run, engine, study, table, get };
}
module.exports = { make };
if (require.main === module) {
  try {
    const app = make(),
      input = JSON.parse(process.argv[2] || readFileSync(0, "utf8"));
    console.log(JSON.stringify(Array.isArray(input) ? input.map(app.run) : app.run(input)));
  } catch (e) {
    console.error(e.message);
    process.exitCode = 2;
  }
}
