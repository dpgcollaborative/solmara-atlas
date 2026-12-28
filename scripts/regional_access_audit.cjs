"use strict";
// All 415 settlement anchors, not population-weighted door journeys.
const { join, resolve } = require("node:path"),
  { writeFileSync } = require("node:fs");
const folder = resolve(process.argv[2]);
const { study, engine, table } = require(join(folder, "query.cjs")).make();
const rows = study.places.map(({ key, name, residents }) => ({ key, name, residents }));
const times = [
  [
    "weather",
    "day",
    "line",
    "trip",
    "sequence",
    "node_id",
    "stop",
    "arrival_s",
    "departure_s",
    "cutoff_s",
    "vehicle",
  ],
];
const places = [
  [
    "place_id",
    "name",
    "residents",
    "weather",
    "board_node",
    "stop",
    "metres",
    "walking_s",
    "wait_s",
    "line",
    "departure_s",
  ],
];
function csv(name, records) {
  writeFileSync(
    join(folder, name),
    records
      .map((r) => r.map((x) => '"' + String(x ?? "").replaceAll('"', '""') + '"').join(","))
      .join("\n") + "\n",
  );
}
for (const weather of ["dry", "rain", "storm"]) {
  const start = 330 * 60;
  for (const day of [2, 7]) {
    const net = engine.schedule(engine.clean({ place: "ST-0739", to: "ST-0271", weather, day }));
    for (const [node, departures] of net.calls)
      for (const c of departures)
        for (const r of c.runs) {
          const sea = c.line.mode === "ferry",
            section = c.stops[c.j],
            end = c.stops.at(-1);
          const prefix = [weather, day === 2 ? "Mon-Sat" : "Sun", c.line.id, r.trip];
          const vehicle = sea ? "ferry" : r.index % 2 ? "stepped" : "low-entry";
          times.push([
            ...prefix,
            c.j,
            node,
            table.labels[node],
            c.j ? Math.round(r.t * 60 + section.arr) : "",
            Math.round(r.depart),
            Math.round(r.depart - (sea ? 1800 : 240)),
            vehicle,
          ]);
          if (c.j === 0)
            times.push([
              ...prefix,
              c.stops.length - 1,
              end.k,
              table.labels[end.k],
              Math.round(r.t * 60 + end.arr),
              "",
              "",
              vehicle,
            ]);
        }
    if (day === 7) continue;
    for (const row of rows) {
      let best = null;
      for (const [node, w] of engine.walks(net, study.network.places[row.key], 480 * 60)) {
        for (const c of net.calls.get(node) || []) {
          const sea = c.line.mode === "ferry";
          const run = c.runs.find(
            (r) => r.depart >= start + w.t + (sea ? 1800 : 240) && r.depart < 86400,
          );
          if (
            !run ||
            (best && (w.t > best.walk || (w.t === best.walk && run.depart >= best.depart)))
          )
            continue;
          best = {
            node,
            name: table.labels[node],
            metres: w.refs.reduce((m, i) => m + study.network.edges[Math.abs(i) - 1].m, 0),
            walk: w.t,
            wait: run.depart - start - w.t,
            line: c.line.id,
            depart: run.depart,
          };
        }
      }
      row[weather] = best;
      places.push([
        row.key,
        row.name,
        row.residents,
        weather,
        best?.node,
        best?.name,
        best?.metres,
        best?.walk,
        best?.wait,
        best?.line,
        best?.depart,
      ]);
    }
  }
  console.log(
    weather,
    "within 30 min / any / no boarding",
    rows.filter((p) => p[weather]?.walk <= 1800).length,
    rows.filter((p) => p[weather]).length,
    rows.filter((p) => !p[weather]).length,
  );
}
csv("access.csv", places);
const [header, ...body] = times;
csv("calls.csv", [
  header,
  ...body.sort((a, b) => a.slice(0, 4).join().localeCompare(b.slice(0, 4).join()) || a[4] - b[4]),
]);
writeFileSync(join(folder, "access.js"), "const access=" + JSON.stringify(rows) + ";\n");
