"use strict";
const path = require("node:path"),
  fs = require("node:fs"),
  root = path.resolve(process.argv[2]);
const { run, economy, study, engine, get } = require(path.join(root, "query.cjs")).make();
const { costJourney } = require(path.join(root, "ledger.js"));
const alternatives = [];
const rows = [],
  places = new Map(study.places.map((p) => [p.key, p]));
// These comparisons start at settlement stops. Reuse the two directional
// clinic walks for the same endpoints, profile, weather and intervention.
let previous;
for (const { place, site, seconds } of [...economy.pairs].sort((a, b) =>
  a.site.localeCompare(b.site),
)) {
  const p = places.get(place);
  if (site !== previous) {
    previous = site;
    const graph = get(engine.sites.get(site).place_id).graph,
      plan = graph.plan.bind(graph),
      cache = new Map();
    graph.plan = (...args) => {
      const key = JSON.stringify(args);
      if (!cache.has(key)) cache.set(key, plan(...args));
      return cache.get(key);
    };
  }
  for (const weather of ["dry", "rain"]) {
    const { timing: t, cost: c } = run({
      route: { place, site, weather },
      prices: economy.surveyPrices,
    });
    const row = {
      place,
      name: p.name,
      zone: p.zone,
      site,
      weather,
      anchor_seconds: seconds,
      status: t.status,
      out_access: t.out.status,
      home_access: t.home?.status ?? null,
      nights: t.nights,
      minutes: t.seconds === null ? null : Math.round(t.seconds / 60),
    };
    for (const k of [
      "outward",
      "fares",
      "food",
      "lodging",
      "fees",
      "lost",
      "need",
      "gap",
      "total",
      "balance",
    ])
      row[k] = c[k] ?? null;
    rows.push(row);
    const options = { place, site, weather, status: t.status };
    for (const [id, changes] of Object.entries({
      refund: { support: "refund" },
      waiver: { support: "voucher" },
      host: { room: 0 },
      leave: { wage: 0 },
    })) {
      const result = costJourney(t, economy.budget, { ...economy.surveyPrices, ...changes });
      for (const key of ["need", "gap", "total", "balance"]) options[id + "_" + key] = result[key];
    }
    alternatives.push(options);
  }
}
rows.sort((a, b) => a.place.localeCompare(b.place));
alternatives.sort((a, b) => a.place.localeCompare(b.place));
fs.writeFileSync(path.join(root, "support.json"), JSON.stringify(alternatives) + "\n");
fs.writeFileSync(
  path.join(root, "survey.js"),
  "const survey=" +
    JSON.stringify(rows) +
    ";\nif(typeof module!=='undefined')module.exports=survey;\n",
);
console.log(Object.entries(Object.groupBy(rows, (r) => r.status)).map(([s, v]) => [s, v.length]));
