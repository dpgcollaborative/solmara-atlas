"use strict";
const economy = require("./economy.js"),
  { costJourney } = require("./ledger.js"),
  { journeyCostTime } = require("./time.js");
function make() {
  const { engine, study, get } = require("./r1/query.cjs").make();
  function run(input) {
    if (
      !input ||
      !input.route ||
      Object.keys(input).some((k) => !["route", "prices", "budget", "household"].includes(k))
    )
      throw Error("Expected route, prices, budget or household");
    const { route, prices, household, budget } = input;
    if (household !== undefined && budget !== undefined)
      throw Error("Use one household or a comparison budget");
    if (
      budget &&
      Object.keys(budget).some((k) => !["opening", "cash", "income", "spending"].includes(k))
    )
      throw Error("Unknown budget field");
    const b =
      household !== undefined
        ? economy.homes.find((h) => h.id === household)
        : { ...economy.budget, ...budget };
    if (!b) throw Error("Unknown household");
    const data = {},
      dest = engine.sites.get(route.site)?.place_id;
    if (route.door) data[route.place] = get(route.place);
    if (dest) data[dest] = get(dest);
    const timing = journeyCostTime(engine, study, data, route);
    return { edition: economy.edition, budget: b, timing, cost: costJourney(timing, b, prices) };
  }
  return { economy, study, get, engine, run };
}
module.exports = { make };
if (require.main === module) {
  try {
    const { run } = make(),
      input = JSON.parse(process.argv[2] || require("node:fs").readFileSync(0, "utf8"));
    console.log(JSON.stringify(Array.isArray(input) ? input.map(run) : run(input)));
  } catch (e) {
    console.error(e.message);
    process.exitCode = 2;
  }
}
