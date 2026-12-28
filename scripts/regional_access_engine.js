"use strict";
// Seconds from local midnight. A call at a junction does not imply a built platform.
function regionalEngine(study, table, rules) {
  const { edges, places } = study.network,
    labels = table.labels,
    sites = new Map(study.sites.filter((s) => s.source === "authored").map((s) => [s.site_id, s]));
  const names = new Set([...table.lines.map((l) => l.id), ...edges.map((e) => e.id)]);
  const trips = new Set(),
    id = (line, d, t) => line.id + "-" + (d ? "B" : "A") + "-" + t;
  for (const l of table.lines)
    l.times.forEach((ts, d) => ts.forEach((t) => trips.add(id(l, d, t))));
  const clock = (t) =>
    String(Math.floor(t / 3600)).padStart(2, "0") +
    ":" +
    String(Math.floor(t / 60) % 60).padStart(2, "0");
  const secs = (t) => +t.slice(0, 2) * 3600 + +t.slice(3) * 60;
  const pick = (departures, at, buffer) => departures.findIndex((t) => t * 60 >= at + buffer);
  const level = ["accessible", "assistance", "unknown", "blocked"];
  const edge = (i) => edges[Math.abs(i) - 1];
  function coords(refs) {
    return refs.flatMap((ref, j) => {
      const xy = edge(ref).xy;
      return (ref > 0 ? xy : [...xy].reverse()).slice(j ? 1 : 0);
    });
  }
  function clean(input) {
    const keys = new Set(
      "place door to site profile weather proposal mode closed full day departure crew landing delay walkLimit visit".split(
        " ",
      ),
    );
    for (const k of Object.keys(input)) if (!keys.has(k)) throw Error("Unknown option " + k);
    for (const field of ["place", "to", "site", "door", "departure"])
      if (Object.hasOwn(input, field) && (typeof input[field] !== "string" || !input[field]))
        throw Error("Invalid " + field);
    const o = {
      day: 2,
      departure: "05:30",
      mode: "public",
      weather: "dry",
      profile: "walk",
      proposal: false,
      closed: [],
      full: [],
      crew: "unknown",
      landing: "unknown",
      walkLimit: 480,
      visit: 30,
      delay: 0,
      ...input,
    };
    if (
      !Object.hasOwn(places, o.place) ||
      !!o.to === !!o.site ||
      (o.to && !Object.hasOwn(places, o.to)) ||
      (o.site && !sites.has(o.site))
    )
      throw Error("Choose one G2 place and a named J1 service or a destination stop");
    if (
      !Number.isInteger(o.day) ||
      o.day < 1 ||
      o.day > 7 ||
      !/^([01]\d|2[0-3]):[0-5]\d$/.test(o.departure)
    )
      throw Error("Use days 1 to 7 and local time HH:MM");
    for (const [k, allowed] of Object.entries({
      mode: ["walk", "public"],
      profile: Object.keys(rules.profiles),
      weather: ["dry", "rain", "storm"],
      landing: ["unknown", "level", "island", "mainland"],
      crew: ["unknown", "booked", "unavailable"],
      proposal: [true, false],
    }))
      if (!allowed.includes(o[k])) throw Error("Unknown " + k);
    for (const k of ["walkLimit", "visit", "delay"])
      if (!Number.isInteger(o[k]) || o[k] < 0 || o[k] > (k === "delay" ? 120 : 1440))
        throw Error("Invalid " + k);
    if (!Array.isArray(o.closed) || o.closed.some((k) => !names.has(k)))
      throw Error("Unknown closure");
    if (!Array.isArray(o.full) || o.full.some((k) => !trips.has(k)))
      throw Error("Unknown departure");
    return o;
  }
  function schedule(o) {
    const wet = +(o.weather !== "dry"),
      off = new Set(o.closed),
      calls = new Map(),
      foot = new Map(),
      physical = new Map(),
      canceled = [];
    const add = (map, k, v) => {
      if (!map.has(k)) map.set(k, []);
      map.get(k).push(v);
    };
    const factor = Math.max(1, rules.profiles.walk.speed_mps / rules.profiles[o.profile].speed_mps);
    edges.forEach((e, i) => {
      if (off.has(e.id)) return;
      for (const [a, b, ref] of [
        [e.a, e.b, i + 1],
        [e.b, e.a, -i - 1],
      ]) {
        if (e.ferry) {
          if (o.mode === "public" && o.weather !== "storm" && !off.has(e.ferry))
            add(physical, a, b);
        } else {
          // Salvet has a mixed-only pier connector. It is never a walk-only sea crossing.
          const t =
            e.walk[wet] ??
            (o.mode === "public" && e.kind === "terminal_link" ? e.mixed[wet] : null);
          if (t != null) {
            add(physical, a, b);
            add(foot, a, { b, ref, t: t * factor });
          }
        }
      }
    });
    const assisted = ["chair", "stretcher"].includes(o.profile);
    for (const line of table.lines) {
      const sea = line.mode === "ferry";
      if (
        o.mode === "walk" ||
        off.has(line.id) ||
        (sea && o.weather === "storm") ||
        line.edges.some((i) => off.has(edge(i).id) || (!sea && !edge(i).vehicle[wet]))
      ) {
        canceled.push(line.id);
        continue;
      }
      for (const dir of [0, 1]) {
        const refs = dir
          ? line.edges
              .slice()
              .reverse()
              .map((x) => -x)
          : line.edges;
        const stops = (dir ? line.calls.slice().reverse() : line.calls).map((i) => ({
          k: line.nodes[i],
          index: dir ? refs.length - i : i,
        }));
        let offset = 0;
        for (const [j, c] of stops.entries()) {
          if (j) {
            for (const ref of refs.slice(stops[j - 1].index, c.index)) {
              const e = edge(ref);
              offset += sea ? e.mixed[wet] - e.wait[wet] : 1.12 * e.mixed[wet];
            }
            if (sea) offset += o.delay * 60;
          }
          c.arr = offset;
          if (j && !sea && j < stops.length - 1) offset += 60;
          c.dep = offset;
          if (j === stops.length - 1) continue;
          const runs = line.times[dir]
            .map((t, index) => ({ t, trip: id(line, dir, t), index, depart: t * 60 + offset }))
            .filter((r) => sea || o.day !== 7 || r.index % 2 === 0);
          add(calls, c.k, { line, dir, stops, refs, j, runs });
        }
      }
    }
    return { calls, foot, physical, canceled, assisted };
  }
  function reachable(net, a, b, banSea = false) {
    const q = new Set([a]);
    for (const k of q) {
      if (k === b) return true;
      for (const x of (banSea ? net.foot : net.physical).get(k) || []) q.add(banSea ? x.b : x);
    }
    return false;
  }
  // A walk can start at the origin or after alighting. Passing another stop on
  // foot never resets the walk allowance. Only a ride starts a new allowance.
  function walks(net, start, limit) {
    const paths = new Map([[start, { t: 0, refs: [] }]]),
      q = [start];
    for (let i = 0; i < q.length; i++) {
      const k = q[i],
        v = paths.get(k);
      for (const { b, t, ref } of net.foot.get(k) || []) {
        const at = v.t + t;
        if (at > limit || at >= (paths.get(b)?.t ?? Infinity)) continue;
        paths.set(b, { t: at, refs: [...v.refs, ref] });
        q.push(b);
      }
    }
    return paths;
  }
  function failure(status, reason) {
    return { status, reason, legs: [], seconds: null, arrival: null, window: "no_arrival" };
  }
  function regional(net, o, start, end, time) {
    if (!reachable(net, start, end))
      return failure("disconnected", "No physical link for these closures, weather and mode.");
    const need = net.assisted;
    if (need && !reachable(net, start, end, true)) {
      if (["island", "mainland"].includes(o.landing))
        return failure("blocked", "Steps at the " + o.landing + " landing prevent this transfer.");
      if (o.crew === "unavailable")
        return failure("blocked", "No boarding team for this profile on the crossing.");
    }
    let finish = 86400,
      best = null;
    const arrivals = new Map([[start, { at: time, legs: [] }]]),
      pending = new Set([start]),
      boarded = new Map();
    const reasons = new Set();
    while (pending.size) {
      let k;
      for (const v of pending)
        if (k === undefined || arrivals.get(v).at < arrivals.get(k).at) k = v;
      pending.delete(k);
      const { at, legs } = arrivals.get(k);
      if (at >= finish) continue;
      for (const [node, path] of walks(net, k, Math.min(o.walkLimit * 60, finish - at))) {
        const ready = at + path.t;
        if (ready >= finish || (node !== end && !net.calls.has(node))) continue;
        const prev = path.refs.length
          ? [...legs, segment("walk", path.refs, k, node, at, ready)]
          : legs;
        if (node === end) {
          finish = ready;
          best = prev;
          continue;
        }
        if ((boarded.get(node) ?? Infinity) <= ready) continue;
        boarded.set(node, ready);
        for (const { line, dir, stops, refs, j, runs } of net.calls.get(node)) {
          const sea = line.mode === "ferry";
          if (need && o.crew === "unavailable") {
            reasons.add("boarding crew unavailable");
            continue;
          }
          const buffer = 60 * (sea ? 30 + (need ? 10 : 0) : need ? 10 : 4);
          const release = 60 * (sea ? 8 + (need ? 6 : 0) : need ? 5 : 2);
          const first = pick(
            runs.map((r) => r.depart / 60),
            ready,
            buffer,
          );
          if (first < 0) {
            reasons.add("Last check-in passed");
            continue;
          }
          let index = first;
          const skipped = [];
          while (index < runs.length) {
            const r = runs[index];
            const why = o.full.includes(r.trip)
              ? "full"
              : need && !sea && r.index % 2
                ? "stepped vehicle"
                : "";
            if (!why) break;
            skipped.push({ trip: r.trip, reason: why });
            reasons.add(why);
            index++;
          }
          if (index === runs.length) continue;
          const run = runs[index];
          for (const stop of stops.slice(j + 1)) {
            const arrival = run.t * 60 + stop.arr + release;
            if (arrival >= finish || arrival >= (arrivals.get(stop.k)?.at ?? Infinity)) continue;
            const section = refs.slice(stops[j].index, stop.index);
            const leg = segment(line.mode, section, node, stop.k, ready, arrival);
            Object.assign(leg, {
              line: line.id,
              trip: run.trip,
              depart: run.depart,
              cutoff: run.depart - buffer,
              margin: run.depart - buffer - ready,
              boardNode: node,
              alightNode: stop.k,
              buffer,
              release,
              wait: run.depart - ready,
              ride: arrival - run.depart - release,
              skipped,
              missed: runs
                .filter((r) => r.depart >= ready && r.depart - buffer < ready)
                .map((r) => r.trip),
              equipment: sea ? "Passenger ferry" : run.index % 2 ? "Stepped bus" : "Low-entry bus",
              boarding: sea ? landing(dir ? "mainland" : "island") : "Stop height unverified",
              alighting: sea
                ? landing(dir ? "island" : "mainland")
                : "Kerb and clearance unverified",
              crew: o.crew,
            });
            arrivals.set(stop.k, { at: arrival, legs: [...prev, leg] });
            pending.add(stop.k);
          }
        }
      }
    }
    function landing(side) {
      return (
        side +
        " · " +
        (o.landing === side
          ? "steps"
          : o.landing === "level"
            ? "level gangway assumed"
            : "gangway unknown")
      );
    }
    function segment(mode, refs, a, b, t, u) {
      return {
        mode,
        from: labels[a],
        to: labels[b],
        start: t,
        end: u,
        seconds: u - t,
        metres: refs.reduce((m, i) => m + edge(i).m, 0),
        edges: refs.map((i) => edge(i).id),
        xy: coords(refs),
      };
    }
    if (!best)
      return failure(
        "no_service",
        "No itinerary before midnight within the walking and boarding limits." +
          (reasons.size
            ? " Checks along the search included " + [...reasons].join(", ") + "."
            : ""),
      );
    return {
      status: "unknown",
      seconds: finish - time,
      arrival: finish,
      legs: best,
      reason: "Regional paths, boarding and transfers remain unverified.",
    };
  }
  function trip(input, data = {}) {
    const o = clean(input),
      site = sites.get(o.site),
      dest = site?.place_id || o.to;
    const net = schedule(o),
      graphs = new Map();
    const closures = new Set(o.closed.filter((id) => id.startsWith("NE-")));
    function local(key, door, target, reverse) {
      const d = data[key],
        row = d?.doors.find((r) => r[1] === door);
      if (!row) throw Error("Door does not belong to " + key + ": " + door);
      const node = target ? d.doors.find((r) => r[1] === target)?.[0] : d.stop;
      if (node == null) throw Error("Missing destination door");
      const a = reverse ? node : row[0],
        b = reverse ? row[0] : node;
      // M2 splits G2 roads. Retain edge indices for diagnostics and exclude every
      // piece of a closed alignment in both layouts (phase masks 1 and 2).
      if (!graphs.has(key)) {
        let graph = d.graph;
        if (closures.size && d.edges.some((e) => closures.has(e[3]))) {
          const edges = d.edges.map((e) => (closures.has(e[3]) ? [...e.slice(0, 12), 3] : e));
          graph = new d.graph.constructor({ ...d, edges });
        }
        graphs.set(key, graph);
      }
      const plan = graphs.get(key).plan(a, b, o.profile, o.weather, +o.proposal);
      const name = door === site?.door_id ? site.name : row[2],
        other = target ? site.name : d.name;
      return {
        door,
        mode: "walk",
        from: reverse ? other : name,
        to: reverse ? name : other,
        seconds: plan.time,
        steps: plan.steps,
        unchecked: plan.unchecked,
        status: level[plan.status],
        metres: plan.length,
        xy: [a, ...plan.parts.map((p) => p.b)].map((i) => d.nodes[i].slice(0, 2)),
        edges: plan.parts.map((p) => key + "/E" + p.index),
      };
    }
    function one(back, time) {
      const direct = o.place === dest,
        first = o.door ? local(o.place, o.door, direct ? site?.door_id : null, back) : null;
      const last = site && !(direct && first) ? local(dest, site.door_id, null, !back) : null;
      const [a, b] = back ? [last, first] : [first, last];
      if (!direct && !reachable(net, places[o.place], places[dest]))
        return failure("disconnected", "No physical link for these closures, weather and mode.");
      for (const leg of [a, b])
        if (leg?.status === "blocked")
          return failure(
            "blocked",
            "No usable local path from " + leg.from + " to " + leg.to + ".",
          );
      const enter = time + (a?.seconds || 0);
      const regionalTrip = direct
        ? {
            legs: [],
            arrival: enter,
            status: level[Math.max(...[a, b].map((l) => (l ? level.indexOf(l.status) : 0)))],
            reason: "Direct M2 journey.",
          }
        : regional(net, o, places[back ? dest : o.place], places[back ? o.place : dest], enter);
      if (regionalTrip.arrival === null) return regionalTrip;
      const arrival = regionalTrip.arrival + (b?.seconds || 0);
      if (arrival >= 86400) return failure("no_service", "This journey runs past midnight.");
      if (a) Object.assign(a, { start: time, end: enter });
      if (b) Object.assign(b, { start: regionalTrip.arrival, end: arrival });
      const legs = [a, ...regionalTrip.legs, b].filter(Boolean);
      let window = back ? "return" : "stop";
      if (!back && site)
        window =
          site.category === "shelter"
            ? "activation_unknown"
            : site.special_hours === "early_ferry_days" && arrival < secs(site.opens)
              ? "early_opening_unknown"
              : site.days.includes(String(o.day)) &&
                  arrival >= secs(site.opens) &&
                  arrival < secs(site.closes)
                ? "in_session"
                : "outside_session";
      return {
        status: regionalTrip.status,
        reason: regionalTrip.reason,
        window,
        arrival,
        seconds: arrival - time,
        legs,
      };
    }
    const out = one(false, secs(o.departure));
    const home = out.arrival == null ? null : one(true, out.arrival + o.visit * 60);
    // A sailing's gate can close before a traveller even reaches the service.
    // This is a latest bound at the pier, not a feasible departure from the door.
    if (home)
      home.lastFerries = out.legs
        .filter((l) => l.mode === "ferry")
        .reverse()
        .map((l) => {
          const reverse = net.calls.get(l.alightNode).find((c) => c.line.id === l.line);
          const last = reverse.runs.findLast((r) => !o.full.includes(r.trip));
          return {
            line: l.line,
            from: l.to,
            depart: last?.depart ?? null,
            cutoff: last ? last.depart - l.buffer : null,
          };
        });
    return {
      ...out,
      visitFits:
        out.window === "in_session" ? out.arrival + 60 * o.visit <= secs(site.closes) : null,
      home,
      edition: table.edition,
      options: o,
      destination_door: site?.door_id || null,
      canceled: net.canceled,
    };
  }
  return { trip, clean, pick, schedule, walks, regional, clock, secs, sites };
}
