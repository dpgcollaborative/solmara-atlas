"use strict";
// Route once, then replay the sealed K1 ledger with each independent form of help.
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const folder = process.argv[2];
const { run } = require(join(folder, "query.cjs")).make();
const { costJourney } = require(join(folder, "ledger.js"));
const { requests, prices, policies, budgets } = JSON.parse(readFileSync(0, "utf8"));

function price(timing, fees, party, policy) {
  const options = { ...prices[party], fee: fees, ...policy };
  let result;
  for (const { id, label, ...budget } of budgets) {
    const b = { ...budget, id: "example" };
    const c = costJourney(timing, b, options);
    const { events, fares, relief, net, total, food, lodging, care, fees, lost, shifts, need } = c;
    const record = {
      fares,
      relief,
      net,
      total,
      food,
      lodging,
      care,
      fees,
      lost,
      shifts,
      need,
      events: events.map(({ at, label, amount }) => ({ at, label, amount })),
    };
    if (result && JSON.stringify(record) !== JSON.stringify(result)) throw Error("Budget changed trip");
    if (
      c.balance !== b.opening + b.income - b.spending - total ||
      c.gap !== Math.max(0, need - b.cash) ||
      c.received !== 0
    )
      throw Error("Unexpected correction or receipt");
    result = record;
  }
  return result;
}

function calculate({ route, fee }) {
  const { edition, timing: t, cost } = run({ route, prices: { ...prices.solo, fee } });
  if (
    edition !== "2026.8-K1" ||
    Object.keys(route).some((k) => JSON.stringify(route[k]) !== JSON.stringify(t.options[k]))
  )
    throw Error("Wrong journey or edition");
  const { status, reason, nights, visit, seconds, out, home } = t;
  const trip = {
    status,
    reason,
    nights,
    visit,
    seconds,
    outward: cost.outward,
    local_help:
      status === "complete"
        ? [...out.legs, ...home.legs].some((leg) => leg.status === "assistance")
        : null,
    plans: null,
    home: home && { arrival: home.arrival, status: home.status, offset: home.offset },
  };
  if (status === "complete") {
    trip.plans = {};
    for (const party of Object.keys(prices)) {
      trip.plans[party] = Object.fromEntries(
        Object.entries(policies).map(([key, policy]) => [key, price(t, fee, party, policy.changes)]),
      );
    }
    if (cost.total !== trip.plans.solo.none.total) throw Error("K1 query and ledger disagree");
  } else if (cost.total !== null || cost.need !== null) throw Error("Incomplete trip priced");
  return {
    trip,
    out: {
      status: out.status,
      arrival: out.arrival,
      seconds: out.seconds,
      window: out.window,
      destination_door: out.destination_door,
      legs: out.legs.map(({ mode, from, to, seconds, line, door }) => ({
        mode,
        from,
        to,
        seconds,
        line,
        door,
      })),
    },
  };
}
process.stdout.write(JSON.stringify(requests.map(calculate)));
