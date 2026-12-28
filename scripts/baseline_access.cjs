"use strict";
// Re-run G2 regional walks with measured M2 exclusions along each path.
// Keep rides on their own alignments. Never infer step-free travel in the gap.
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const length = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]);
const point = (p) => p.slice(0, 2);

function locate(xy) {
  let total = 0;
  const line = [];
  for (const [i, p] of xy.slice(1).entries()) {
    const a = xy[i],
      m = length(p, a);
    if (m) line.push([a, p[0] - a[0], p[1] - a[1], m, total]);
    total += m;
  }
  if (!total) throw Error("Zero-length alignment");
  return (p) => {
    let best = 0.002,
      fraction = null; // millimetre-rounded local coordinates
    for (const [a, dx, dy, m, start] of line) {
      const x = p[0] - a[0],
        y = p[1] - a[1];
      const u = Math.min(1, Math.max(0, (x * dx + y * dy) / (m * m)));
      const d = Math.hypot(x - u * dx, y - u * dy);
      if (d < best) {
        best = d;
        fraction = (start + u * m) / total;
      }
    }
    return fraction;
  };
}

function overlaps(d, e, o, reverse) {
  const match = locate(e.xy);
  const links = [],
    nodes = new Map();
  d.edges.forEach(([a, b, , id, , , , , , , , , phase], i) => {
    if (id !== e.id || (phase && phase !== 1 + Number(o.proposal))) return;
    const u = match(d.nodes[a]),
      v = match(d.nodes[b]);
    if (u == null || v == null || Math.abs(u - v) < 1e-10) return;
    nodes.set(a, u);
    nodes.set(b, v);
    const dir = Number(v < u !== reverse);
    const [, severity, reason] = d.graph.cost(
      i * 2 + dir,
      o.profile,
      o.weather,
    );
    if (severity === 3)
      links.push({
        place: d.key,
        parent: id,
        link: i,
        dir,
        reason,
        xy: [point(d.nodes[a]), point(d.nodes[b])],
      });
  });
  const ends = [...nodes].sort((a, b) => a[1] - b[1]);
  if (reverse) ends.reverse();
  return { links, ends };
}

function cut(e, entry, exit, reverse, nodes) {
  const locateOn = locate(e.xy),
    xy = reverse ? [...e.xy].reverse() : e.xy;
  const f = (p) => (reverse ? 1 - locateOn(p) : locateOn(p));
  const start = f(nodes[entry]),
    end = f(nodes[exit]);
  const startGap = length(xy[0], nodes[entry]) < 0.002 ? 0 : start;
  const endGap = length(xy.at(-1), nodes[exit]) < 0.002 ? 0 : 1 - end;
  return {
    startGap,
    endGap,
    first: xy.filter((p) => f(p) < startGap),
    last: xy.filter((p) => f(p) > 1 - endGap),
  };
}

function make(data) {
  const dir = path.join(data, "regional-access");
  const q = require(path.join(dir, "query.cjs")).make(dir);
  const { regionalEngine, rules } = require(path.join(dir, "model.cjs"));
  const { edges, places } = q.study.network;
  const parents = new Map(edges.map((e, i) => [e.id, { e, i }]));

  // A walk can cross a third settlement. Index source alignments nationwide,
  // then project and price the individual links only for the path under test.
  const windows = new Map();
  for (const key of Object.keys(places).sort()) {
    const d = q.get(key),
      refs = new Set();
    for (const e of d.edges) if (parents.has(e[3])) refs.add(e[3]);
    for (const id of refs) {
      if (!windows.has(id)) windows.set(id, []);
      windows.get(id).push(key);
    }
  }

  // The regional engine uses signed one-based references. Determine the
  // direction travelled from the itinerary, including walks between rides.
  function inspect(trip, o, repl = new Map()) {
    const found = [];
    for (const leg of trip.legs) {
      if (leg.mode !== "walk") continue;
      let pos = 0;
      for (const id of leg.edges) {
        if (repl.has(id)) {
          pos += repl.get(id).xy.length - 1;
          continue;
        }
        if (!parents.has(id)) continue;
        const { e, i } = parents.get(id);
        const reverse = length(leg.xy[pos], e.xy.at(-1)) < 0.002;
        if (!reverse && length(leg.xy[pos], e.xy[0]) >= 0.002)
          throw Error("Cannot establish walking direction on " + id);
        pos += e.xy.length - 1;
        for (const key of windows.get(id) || []) {
          const d = q.get(key);
          const { links, ends } = overlaps(d, e, o, reverse);
          if (links.length)
            found.push({
              d,
              e,
              ref: (i + 1) * (reverse ? -1 : 1),
              links,
              ends,
            });
        }
      }
    }
    return found;
  }

  function compare(input) {
    const original = q.run(input),
      o = original.options,
      site = q.engine.sites.get(o.site);
    if (!site || !o.door)
      throw Error("Select an origin door and a service entrance");
    const out = inspect(original, o);
    const back = original.home ? inspect(original.home, o) : [];
    const conflicts = out.flatMap((h) => h.links),
      homeConflicts = back.flatMap((h) => h.links);
    if (!conflicts.length && !homeConflicts.length)
      return {
        original,
        stop: original,
        best: original,
        conflicts,
        homeConflicts,
        alternatives: [],
      };

    const graphs = new Map(),
      banned = new Set(o.closed);
    const plan = (d, a, b) => {
      if (!graphs.has(d)) {
        const links = d.edges.map((e) =>
          banned.has(e[3]) ? [...e.slice(0, 12), 3] : e,
        );
        graphs.set(d, new d.graph.constructor({ ...d, edges: links }));
      }
      const p = graphs
        .get(d)
        .plan(a, b, o.profile, o.weather, Number(o.proposal));
      if (p.status === 3 || p.time == null) return null;
      assert(p.parts.every((s) => s.status !== 3 && !banned.has(s.edge[3])));
      return {
        xy: [a, ...p.parts.map((s) => s.b)].map((i) => point(d.nodes[i])),
        links: p.parts.map((s) => s.index),
        metres: p.length,
        seconds: p.time,
        tier: p.status,
      };
    };
    const stopId = places[site.place_id],
      startId = places[o.place];
    const entryId = "M2:" + site.door_id;
    const alternatives = [];
    // Keep scheduled services, trip IDs and boarding windows. Substitute
    // directed foot arcs only, then let R1 search and board again.
    const all = [...edges],
      labels = { ...q.table.labels, [entryId]: site.name };
    const engine = regionalEngine(
      { ...q.study, network: { edges: all, places } },
      { ...q.table, labels },
      rules,
    );
    const net = engine.schedule(o);
    const repl = new Map();
    function add(a, b, p, source, direct) {
      const id =
        "M2:" +
        source.d.key +
        ":" +
        source.ref +
        (direct ? ":door" : ":detour");
      const ref = all.push({ id, a, b, m: p.metres, xy: p.xy });
      repl.set(id, all[ref - 1]);
      if (!net.foot.has(a)) net.foot.set(a, []);
      if (!net.physical.has(a)) net.physical.set(a, []);
      net.foot.get(a).push({ b, t: p.seconds, ref });
      net.physical.get(a).push(b);
      alternatives.push({
        id,
        source: source.e.id,
        direct,
        place: source.d.key,
        ...p,
      });
    }
    const patched = new Set(),
      excluded = new Map();
    function replace(h, others) {
      const { d, e, ref, ends } = h;
      if (patched.has(ref)) return;
      patched.add(ref);
      const reverse = ref < 0,
        a = reverse ? e.b : e.a,
        b = reverse ? e.a : e.b;
      const foot = net.foot.get(a),
        old = foot?.find((x) => x.ref === ref);
      if (!old) throw Error("No matching regional walk");
      net.foot.set(
        a,
        foot.filter((x) => x !== old),
      );
      // A replacement local to one window cannot certify an onward segment in
      // another. Keep the physical and bus graphs. Withhold this through walk
      // unless one repair covers all known exclusions in its direction.
      const matches = others.filter((other) => other.ref === ref);
      if (matches.some((other) => other.d.key !== d.key)) {
        const failed = matches.filter(
          (t) => !plan(t.d, t.ends[0][0], t.ends.at(-1)[0]),
        );
        if (failed.length)
          excluded.set(a, failed.map((t) => t.d.name).join(", "));
        return;
      }
      const u = ends[0][0],
        v = ends.at(-1)[0];
      const { first, last, startGap, endGap } = cut(e, u, v, reverse, d.nodes);
      const patch = (from, to, p, l, r, xy1, xy2, door) => {
        if (!p) return;
        add(
          from,
          to,
          {
            ...p,
            metres: p.metres + e.m * (l + r),
            seconds: p.seconds + old.t * (l + r),
            xy: [...xy1, ...p.xy, ...xy2],
            unmeasured: l + r,
          },
          h,
          door,
        );
      };
      patch(a, b, plan(d, u, v), startGap, endGap, first, last, false);
      if (d.key === site.place_id) {
        if (b === stopId)
          patch(
            a,
            entryId,
            plan(d, u, site.node),
            startGap,
            0,
            first,
            [],
            true,
          );
        if (a === stopId)
          patch(entryId, b, plan(d, site.node, v), 0, endGap, [], last, true);
      }
    }
    const initial = [...out, ...back];
    for (const h of initial) replace(h, initial);

    const endpoints = [original.legs[0], original.legs.at(-1)];
    function search(backwards, time, direct) {
      const via = direct ? "approach" : "stop";
      const [first, final] = backwards
        ? [original.home?.legs[0], original.home?.legs.at(-1)]
        : endpoints;
      const before = backwards && direct ? null : first,
        after = !backwards && direct ? null : final;
      if (!first || !final) return null;
      const start = time + (before?.seconds || 0);
      const target = direct ? entryId : stopId;
      let trip;
      for (;;) {
        const foot = new Map(net.foot);
        // The door is a terminal, never a through street.
        if (!backwards || !direct) foot.delete(entryId);
        trip = engine.regional(
          { ...net, foot },
          o,
          backwards ? target : startId,
          backwards ? startId : target,
          start,
        );
        if (trip.arrival == null) {
          const startNode = backwards ? target : startId;
          if (
            excluded.has(startNode) &&
            !net.calls.has(startNode) &&
            !foot.get(startNode)?.length
          )
            return {
              ...trip,
              via,
              visitFits: null,
              status: "blocked",
              reason:
                "The only walk out crosses a blocked section in " +
                excluded.get(startNode) +
                ".",
            };
          return { ...trip, via, visitFits: null };
        }
        const more = inspect(trip, o, repl);
        if (!more.length) break;
        const old = patched.size;
        for (const h of more) replace(h, more);
        if (patched.size === old) throw Error("Conflicting local evidence");
      }
      const arrival = trip.arrival + (after?.seconds || 0);
      if (arrival >= 86400)
        return {
          via,
          seconds: null,
          arrival: null,
          status: "no_service",
          visitFits: null,
          legs: [],
        };
      const legs = [
        before && { ...before, start: time, end: start },
        ...trip.legs,
        after && { ...after, start: trip.arrival, end: arrival },
      ].filter(Boolean);
      const window = backwards
        ? "return"
        : site.category === "shelter"
          ? "activation_unknown"
          : site.special_hours === "early_ferry_days" &&
              arrival < engine.secs(site.opens)
            ? "early_opening_unknown"
            : site.days.includes(String(o.day)) &&
                arrival >= engine.secs(site.opens) &&
                arrival < engine.secs(site.closes)
              ? "in_session"
              : "outside_session";
      const visitFits =
        window === "in_session"
          ? arrival + o.visit * 60 <= engine.secs(site.closes)
          : null;
      return {
        ...trip,
        arrival,
        seconds: arrival - time,
        legs,
        visitFits,
        window,
        via,
      };
    }
    function choose(backwards, time, allow) {
      const stop = search(backwards, time, false);
      if (!allow || !stop) return stop;
      const approach = search(backwards, time, true);
      return approach?.arrival != null &&
        (stop.arrival == null || approach.arrival < stop.arrival)
        ? approach
        : stop;
    }
    function run(allow) {
      const t = choose(false, engine.secs(o.departure), allow);
      t.home =
        t.arrival == null
          ? null
          : choose(true, t.arrival + o.visit * 60, allow);
      return t;
    }
    const stop = run(false),
      best = run(true);
    return { original, stop, best, conflicts, homeConflicts, alternatives };
  }
  return { compare, original: q.run, windows };
}

function replay(data, router) {
  const csv = fs
    .readFileSync(path.join(data, "emergency/access.csv"), "utf8")
    .trim()
    .split(/\r?\n/);
  const fields = csv.shift().split(",");
  return csv.map((line) => {
    const values = line.split(",");
    assert.equal(values.length, fields.length);
    const r = Object.fromEntries(fields.map((f, i) => [f, values[i]]));
    const input = {
      place: r.origin,
      door: r.door,
      site: r.site,
      day: Number(r.day),
      departure: r.departure,
      walkLimit: Number(r.walk_limit_min),
      weather: r.weather,
      mode: r.mode,
      proposal: Boolean(Number(r.proposal)),
      closed: r.closed.split("|").filter(Boolean),
      profile: r.profile,
      visit: Number(r.visit_min),
    };
    const t = router.compare(input);
    assert.equal(t.original.status, r.status);
    assert.equal(t.original.window, r.window);
    assert.equal(t.original.destination_door, r.entrance);
    assert.equal(t.original.home?.status || "", r.return_status);
    for (const [x, y] of [
      [t.original.arrival, r.arrival_s],
      [t.original.seconds, r.seconds],
      [t.original.home?.seconds, r.return_seconds],
      [t.original.home?.arrival, r.return_arrival_s],
    ]) {
      assert(
        y === "" ? x == null : x != null && Math.abs(x - Number(y)) < 1e-6,
      );
    }
    return {
      exercise: r.exercise,
      stage: r.stage,
      variant: r.variant,
      input,
      ...t,
    };
  });
}

function compact(item) {
  function summary(t) {
    return {
      status: t.status,
      reason: t.reason,
      arrival: t.arrival,
      seconds: t.seconds,
      window: t.window,
      visitFits: t.visitFits,
      via: t.via || "published",
      returnArrival: t.home?.arrival ?? null,
      returnStatus: t.home?.status ?? null,
    };
  }
  const { exercise, stage, variant, input, conflicts, homeConflicts } = item;
  const row = {
    exercise,
    stage,
    variant,
    profile: input.profile,
    departure: input.departure,
    conflicts,
    homeConflicts,
    original: summary(item.original),
    stop: summary(item.stop),
    best: summary(item.best),
  };
  if (conflicts.length || homeConflicts.length) {
    const trace = (t) =>
      t.legs.flatMap((l) =>
        l.xy.map((p) => p.map((x) => Math.round(x * 1000) / 1000)),
      );
    row.trace = {
      original: trace(item.original),
      stop: trace(item.stop),
      direct: trace(item.best),
      blocks: conflicts.map((c) => c.xy),
    };
    row.paths = item.alternatives.map(({ xy, ...details }) => details);
  }
  return row;
}

function build(data, out) {
  const router = make(data),
    rows = replay(data, router).map(compact);
  const input = {
    ...require(path.join(data, "emergency/access.json")).cases.cyclone.stages
      .response.query,
    profile: "walk",
    departure: "11:45",
  };
  const example = compact({
    exercise: "cyclone",
    stage: "response",
    variant: "test",
    input,
    ...router.compare(input),
  });
  fs.mkdirSync(out);
  function save(file, content) {
    fs.writeFileSync(path.join(out, file), content + "\n", { flag: "wx" });
  }
  save(
    "alignments.csv",
    [
      "edge_id,place_id",
      ...[...router.windows]
        .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
        .flatMap(([id, places]) => places.map((p) => [id, p].join(","))),
    ].join("\n"),
  );
  save(
    "summary.json",
    JSON.stringify(
      {
        rows: rows.length,
        revisedTimed: rows.filter((r) => r.best.seconds != null).length,
        timed: rows.filter((r) => r.original.seconds != null).length,
        conflicts: rows.filter((r) => r.conflicts.length).length,
        homeConflicts: rows.filter((r) => r.homeConflicts.length).length,
        testDeparture: input.departure,
        site: input.site,
        door: input.door,
        example: {
          original: example.original,
          stop: example.stop,
          best: example.best,
        },
      },
      null,
      2,
    ),
  );
  save("walks.json", JSON.stringify({ rows, example }));
  const header = [
    "exercise",
    "stage",
    "variant",
    "profile",
    "departure",
    "outbound_conflicts",
    "return_conflicts",
    "option",
    "via",
    "status",
    "arrival_s",
    "visit_fits",
    "return_status",
    "home_s",
  ];
  const lines = [header.join(",")];
  for (const r of [...rows, example])
    for (const k of ["original", "stop", "best"]) {
      const t = r[k];
      lines.push(
        [
          r.exercise,
          r.stage,
          r.variant,
          r.profile,
          r.departure,
          r.conflicts.length,
          r.homeConflicts.length,
          k,
          t.via,
          t.status,
          t.arrival,
          t.visitFits,
          t.returnStatus,
          t.returnArrival,
        ].join(","),
      );
    }
  save("journeys.csv", lines.join("\n"));
}
module.exports = { make, locate, replay, compact, build };
if (require.main === module) {
  if (process.argv.length !== 4) throw Error("Expected DATA OUTPUT/routes");
  build(path.resolve(process.argv[2]), path.resolve(process.argv[3]));
}
