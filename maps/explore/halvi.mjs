import query from "../../data/journey-costs/query.cjs";

function ledger({ need, reserve, fares, balance, received, repeats }) {
  return { need, reserve, fares, balance, received, repeats };
}

// Keep R1's EPSG:32744 vertices intact. Local and regional coordinates use
// different precision at shared stops, so draw each leg independently.
export function readHalvi() {
  const { economy, engine, get, run } = query.make();
  const { halvi, retry } = economy.examples;
  const rain = run(halvi);
  const dry = run({ ...halvi, route: { ...halvi.route, weather: "dry" } });
  const { clock } = engine;

  function leg({ mode, from, to, xy, metres, start, end, line, depart, cutoff, ride }) {
    const result = { kind: mode, from, to, xy, metres, start: clock(start), end: clock(end) };
    if (mode === "ferry") {
      // Start includes waiting at the pier. End includes disembarkation.
      result.line = line;
      result.depart = clock(depart);
      result.cutoff = clock(cutoff);
      result.land = clock(depart + ride);
    }
    return result;
  }

  function itinerary({ timing }) {
    const { out, home, visit, nights } = timing;
    if (timing.status !== "complete") throw Error(timing.reason);
    // K1 keeps the successful return. Ask R1 for the departure day's gate
    // when the traveller instead returns the following morning.
    const options = out.options;
    const destination = engine.sites.get(options.site).place_id;
    const firstDay =
      nights === 0
        ? home
        : engine.trip(options, {
            [options.place]: get(options.place),
            [destination]: get(destination),
          }).home;
    const [gate] = firstDay.lastFerries;
    const outward = out.legs.map(leg);
    const back = home.legs.map(leg);
    outward[0].from = back.at(-1).to = "Home";
    return {
      out: outward,
      home: back,
      arrival: clock(out.arrival),
      visitEnd: clock(visit.end),
      visitMinutes: options.visit,
      returnAt: clock(home.arrival),
      nights,
      missed: firstDay.status === "no_service" && visit.end > gate.cutoff,
      cutoff: clock(gate.cutoff),
      lastFerry: clock(gate.depart),
    };
  }

  const [village, , crossing, , bank] = rain.timing.out.legs;
  return {
    edition: rain.edition,
    routing: rain.timing.out.edition,
    anchors: {
      home: village.xy[0],
      village: village.xy.at(-1),
      jetty: crossing.xy[0],
      port: crossing.xy.at(-1),
      harbour: bank.xy[0],
      bank: bank.xy.at(-1),
    },
    dry: itinerary(dry),
    rain: itinerary(rain),
    cash: { opening: rain.budget.opening, both: ledger(rain.cost), retry: ledger(run(retry).cost) },
  };
}
