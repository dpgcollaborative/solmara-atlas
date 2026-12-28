"use strict";
// Minimise the worst barrier first, then total time within that tier.
// If blocked, draw a diagnostic alignment without quoting a travel time.
class Graph {
  constructor(data) {
    this.d = data;
    this.head = new Int32Array(data.nodes.length).fill(-1);
    this.next = new Int32Array(2 * data.edges.length);
    data.edges.forEach(([a, b], i) => {
      this.next[2 * i] = this.head[a];
      this.head[a] = 2 * i;
      this.next[2 * i + 1] = this.head[b];
      this.head[b] = 2 * i + 1;
    });
    this.gates = new Map();
    // Trace only private links. Gate chains point away from the door, except
    // for the raised-entry section which runs uphill from the gate.
    for (const [node, id] of data.doors ?? []) {
      let u = node;
      const raised = "ENTRY:" + id;
      for (let depth = 0; depth <= data.nodes.length; depth++) {
        let next;
        for (let j = this.head[u]; j >= 0; j = this.next[j]) {
          const [a, b, kind, ref] = data.edges[j >> 1];
          if (
            a === u &&
            ref === id &&
            ["gate", "entry", "threshold", "pinch", "stairs"].includes(kind)
          )
            next = b;
          if (b === u && kind === "stairs" && ref === raised) next = a;
        }
        if (next === undefined) {
          if (u !== node) this.gates.set(id, u);
          break;
        }
        if (depth === data.nodes.length) throw Error("Loop on private approach " + id);
        u = next;
      }
    }
  }
  gateRoute(id, node, target, p, w, phase, back) {
    const gate = this.gates.get(id);
    if (gate === undefined || node === target) return null;
    return back ? this.plan(target, gate, p, w, phase) : this.plan(gate, target, p, w, phase);
  }
  cost(j, p, w) {
    const [, , , , length, grade, width, steps, surface, cross, rail, hazard] =
      this.d.edges[j >> 1];
    return travelCost(
      rules,
      p,
      w,
      length,
      grade === null ? NaN : grade * (j & 1 ? -1 : 1),
      width ?? NaN,
      steps,
      surface,
      cross ?? NaN,
      rail,
      hazard,
    );
  }
  plan(a, b, p, w, phase) {
    const d = this.d,
      n = this.head.length,
      dist = new Float64Array(n),
      parent = new Int32Array(n);
    const times = new Float64Array(this.next.length).fill(-1),
      tiers = new Uint8Array(times.length);
    for (let tier = 0; tier <= 3; tier++) {
      dist.fill(Infinity);
      dist[a] = 0;
      const heap = [a],
        value = [0];
      while (heap.length) {
        const u = heap[0],
          t = value[0],
          last = heap.pop(),
          v = value.pop();
        if (heap.length) {
          let i = 0;
          while (2 * i + 1 < heap.length) {
            let h = i * 2 + 1;
            if (h + 1 < heap.length && value[h + 1] < value[h]) h++;
            if (value[h] >= v) break;
            heap[i] = heap[h];
            value[i] = value[h];
            i = h;
          }
          heap[i] = last;
          value[i] = v;
        }
        if (u === b) break;
        if (t > dist[u]) continue;
        for (let j = this.head[u]; j >= 0; j = this.next[j]) {
          const edge = d.edges[j >> 1];
          if (edge[12] && edge[12] !== phase + 1) continue;
          if (times[j] < 0) [times[j], tiers[j]] = this.cost(j, p, w);
          if (tiers[j] > tier) continue;
          const y = edge[1 - (j & 1)],
            newT = t + (tier === 3 ? edge[4] : times[j]);
          if (newT >= dist[y]) continue;
          dist[y] = newT;
          parent[y] = j;
          let m = heap.length;
          while (m > 0) {
            const h = (m - 1) >> 1;
            if (value[h] <= newT) break;
            heap[m] = heap[h];
            value[m] = value[h];
            m = h;
          }
          heap[m] = y;
          value[m] = newT;
        }
      }
      if (!Number.isFinite(dist[b])) continue;
      let parts = [],
        length = 0,
        gain = 0,
        loss = 0,
        steps = 0,
        unchecked = false;
      for (let y = b; y !== a;) {
        const j = parent[y],
          edge = d.edges[j >> 1],
          x = edge[j & 1];
        const [, status, reason] = this.cost(j, p, w),
          dz =
            d.nodes[y][2] == null || d.nodes[x][2] == null ? null : d.nodes[y][2] - d.nodes[x][2];
        parts.push({ a: x, b: y, index: j >> 1, edge, status, reason, dz });
        length += edge[4];
        if (dz == null) gain = loss = null;
        else if (gain != null) {
          gain += Math.max(dz, 0);
          loss += Math.max(-dz, 0);
        }
        steps += Math.max(0, edge[7]);
        unchecked ||= edge[7] < 0;
        y = x;
      }
      return {
        a,
        b,
        time: tier === 3 ? null : dist[b],
        status: tier,
        parts: parts.reverse(),
        length,
        gain,
        loss,
        steps,
        unchecked,
      };
    }
    // Both endpoints exist. A gap in the graph cannot support a trace or metrics.
    return {
      a,
      b,
      status: 3,
      time: null,
      parts: [],
      length: null,
      gain: null,
      loss: null,
      steps: null,
    };
  }
}

const clean = (t) =>
  String(t).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const normal = (s) => String(s).normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();
const compact = (s) => normal(s).replace(/[^\p{L}\p{N}]+/gu, "");
function findPlaces(places, query, filter = "all") {
  const q = compact(query);
  const terms = normal(query).split(/\s+/).map(compact);
  const rank = (p) =>
    compact(p.key) === q || compact(p.name) === q ? 0 : compact(p.name).startsWith(q) ? 1 : 2;
  return places
    .filter((p) => {
      if ((filter === "pilots" && !p.pilot) || (filter === "terraces" && !p.terraces)) return false;
      const fields = [p.name, p.key, p.commune_name, p.district_name, p.province_name].map((s) =>
        compact(s ?? ""),
      );
      return terms.every((t) => fields.some((f) => f.includes(t)));
    })
    .sort(
      (a, b) =>
        rank(a) - rank(b) || a.name.localeCompare(b.name, "en") || a.key.localeCompare(b.key),
    );
}

const doorRef = (ref) => String(ref).replace(/^ENTRY:/, "");
function flightFor(data, route, id) {
  const selected = data.flights.findIndex((f) => doorRef(f[2]) === id);
  if (selected >= 0) return selected;
  const along = data.flights.findIndex(([a, b]) =>
    route.parts.some((p) => (p.a === a && p.b === b) || (p.a === b && p.b === a)),
  );
  if (along >= 0) return along;
  return Math.max(
    0,
    data.flights.findIndex((f) => String(f[2]).startsWith("D-")),
  );
}

// S1 splits longer stairs after floor(n/2) risers. Runs begin at the door,
// which may be higher than the gate. Use the same offset for plan and section.
function stepAt(j, n, tread, level, middle) {
  return level + j * tread + (j >= Math.floor(n / 2) ? middle : 0);
}
function flightSection(data, index, phase) {
  const [a, b, ref, n, width, rise, tread, level, middle = 0] = data.flights[index];
  const edge = data.edges.find(
    (e) =>
      (!e[12] || e[12] === phase + 1) &&
      e[7] === n &&
      ((e[0] === a && e[1] === b) || (e[0] === b && e[1] === a)),
  );
  const rail = edge?.[10],
    clear = edge ? edge[6] : width;
  const za = data.nodes[a][2],
    zb = data.nodes[b][2],
    known = za != null && zb != null;
  const run = 2 * level + n * tread + middle;
  const delta = Math.abs(rise),
    down = known && za > zb;
  const scale = Math.min(442 / run, 150 / delta);
  const left = (530 - run * scale) / 2,
    base = 185;
  const y0 = base - (down ? delta : 0) * scale,
    y1 = base - (down ? 0 : delta) * scale;
  let path = "M" + left + " " + y0;
  for (let j = 0; j < n; j++)
    path +=
      "H" +
      (left + scale * stepAt(j, n, tread, level, middle)) +
      "V" +
      (y0 + ((y1 - y0) * (j + 1)) / n);
  path += "H" + (530 - left);
  const heights = known
    ? '<g fill="#164f49" font-size="15"><text x="12" y="' +
      (y0 - 12) +
      '">' +
      za.toFixed(2) +
      ' m</text><text x="518" text-anchor="end" y="' +
      (y1 - 12) +
      '">' +
      zb.toFixed(2) +
      " m</text></g>"
    : "";
  const direction = known
    ? down
      ? "descends"
      : "climbs"
    : "has an unknown direction and is shown rising";
  return (
    "<p><b>" +
    clean(doorRef(ref)) +
    "</b> · This section " +
    direction +
    ". Horizontal and vertical scales match.</p>" +
    '<svg viewBox="0 0 530 203" role="img" aria-label="' +
    n +
    " risers over " +
    run.toFixed(2) +
    ' metres of horizontal run"><path d="' +
    path +
    "V199H" +
    left +
    'Z" fill="#eedbbb"/><path d="' +
    path +
    '" stroke="#164f49" stroke-width="3" fill="none"/>' +
    heights +
    "</svg><p><b>" +
    n +
    " risers of " +
    Math.round((delta * 1000) / n) +
    " mm</b> · " +
    Math.round(tread * 1000) +
    " mm tread · " +
    (clear == null ? "width unknown" : clear + " m clear width") +
    " · " +
    (rail === 1 ? "rail present" : rail === 0 ? "no rail modelled" : "rail unknown") +
    ".</p><p>" +
    (level > 0 ? level.toFixed(2) + " m level at each end. " : "No end landing modelled. ") +
    (middle
      ? "Intermediate landing of " +
        middle.toFixed(2) +
        " m after " +
        Math.floor(n / 2) +
        " risers. "
      : "") +
    (String(ref).startsWith("ENTRY:")
      ? "Hypothetical raised entry from gate to door. The housing base and modelled terrain inform the rise. The actual stair layout and ground level are uncertain. "
      : String(ref).startsWith("D-")
        ? "S1 exterior approach from door to gate. Indoor steps are excluded. "
        : "") +
    (data.key === "ST-0904" && !String(ref).startsWith("ENTRY:")
      ? "The side route keeps the stairs and adds two 8.3 m runs with rails and a level return. "
      : "") +
    "These dimensions are fictional design inputs.</p>"
  );
}

// Browser controls
const $ = (id) => document.getElementById(id);
const buttons = Array.from(document.querySelectorAll("[data-weather]"));
const states = ["Unassisted", "Needs help", "Unknown", "Blocked"],
  colors = ["#167669", "#995516", "#705689", "#ac3432"];
const number = (x) => x.toLocaleString("en-US");
const metres = (x) => (x >= 1000 ? (x / 1000).toFixed(2) + " km" : Math.round(x) + " m");
const duration = (t) =>
  t == null
    ? "Blocked"
    : t < 60
      ? Math.round(t) + " sec"
      : t >= 3600
        ? Math.floor(Math.round(t / 60) / 60) + " h " + (Math.round(t / 60) % 60) + " m"
        : (t / 60).toFixed(1) + " min";
const pressed = (button, value) => button.setAttribute("aria-pressed", String(value));
const write = (id, value) => ($(id).textContent = value);
const state = { profile: "chair", weather: "dry", phase: 1, back: false, target: 0 };
let d,
  graph,
  door,
  routes,
  relief,
  contextTile,
  roofs,
  request = 0,
  pending = null;
const view = { x: 0, y: 0, s: 1 };
const map = $("scene");
const defaultKey = "ST-0904";
const settlements = new Map(catalogue.map((p) => [p.key, p]));
for (const p of findPlaces(catalogue, ""))
  $("place").add(new Option(p.name + " · " + p.key, p.key));
$("place").value = defaultKey;
$("browse").textContent = "Search " + number(catalogue.length) + " places";

function openFinder() {
  const search = $("find"),
    list = $("matches"),
    finder = $("finder");
  let filter = "all";
  const xs = catalogue.map((p) => p.x),
    ys = catalogue.map((p) => p.y);
  const west = Math.min(...xs),
    north = Math.max(...ys);
  const dx = Math.max(...xs) - west,
    dy = north - Math.min(...ys);
  const s = Math.min(284 / dx, 274 / dy);
  const dot = (p, r) =>
    '<circle cx="' +
    (155 + (p.x - west - dx / 2) * s) +
    '" cy="' +
    (150 + (north - p.y - dy / 2) * s) +
    '" r="' +
    r +
    '"/>';
  function preview(p) {
    $("highlight").innerHTML = p ? dot(p, 6) : "";
    write("place-name", p?.name || "");
    write(
      "place-summary",
      p
        ? [
            p.commune_name + " commune",
            p.district_name + " district",
            p.province_name,
            number(p.residents) + " residents",
            number(p.households) + " households",
            p.terraces ? p.terraces + " S1 sites" : p.pilot ? "Original pilot" : "",
          ]
            .filter(Boolean)
            .join(" · ")
        : "",
    );
  }
  function update() {
    const matches = findPlaces(catalogue, search.value, filter);
    finder
      .querySelectorAll("[data-filter]")
      .forEach((b) => pressed(b, b.dataset.filter === filter));
    write(
      "found",
      matches.length
        ? number(matches.length) +
            (matches.length === 1 ? " place" : " places") +
            " · " +
            number(matches.reduce((n, p) => n + p.residents, 0)) +
            " residents"
        : "No matches. Try a shorter name or another filter.",
    );
    $("dots").innerHTML =
      '<g fill="#c6d6c9">' +
      catalogue.map((p) => dot(p, 2.1)).join("") +
      '</g><g fill="#20685f">' +
      matches.map((p) => dot(p, 2.1)).join("") +
      '</g><g id="highlight" fill="#ffcd60" stroke="#62431a" stroke-width="2"></g>';
    preview(matches[0]);
    list.replaceChildren(
      ...matches.map((p) => {
        const b = document.createElement("button");
        b.dataset.place = p.key;
        if (p.key === d?.key) b.setAttribute("aria-current", "true");
        b.innerHTML =
          "<b>" +
          clean(p.name) +
          "</b><span>" +
          clean(p.key) +
          "</span><small>" +
          clean([p.commune_name, p.district_name, number(p.residents) + " residents"].join(" · ")) +
          "</small>";
        b.onfocus = b.onmouseenter = () => preview(p);
        b.onclick = () => {
          finder.close();
          if (p.key !== document.body.dataset.ready) choose(p.key);
        };
        return b;
      }),
    );
    list.scrollTop = 0;
  }
  search.value = "";
  search.oninput = update;
  search.onkeydown = (e) => {
    if (e.key === "Enter") {
      // Closing restores focus to the opener. Consume Enter before that button reopens it.
      e.preventDefault();
      list.firstElementChild?.click();
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      list.firstElementChild?.focus();
    }
  };
  list.onkeydown = (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const next =
        e.key === "ArrowDown"
          ? e.target.nextElementSibling
          : e.target.previousElementSibling || search;
      next?.focus();
    }
  };
  finder.querySelectorAll("[data-filter]").forEach(
    (b) =>
      (b.onclick = () => {
        filter = b.dataset.filter;
        update();
        search.focus();
      }),
  );
  update();
  finder.showModal();
  search.focus();
}
$("browse").onclick = openFinder;
function fail(error) {
  $("loading").hidden = false;
  write("loading", "Could not open this map. " + error.message);
  const retry = document.createElement("button");
  retry.textContent = "Choose another place";
  retry.onclick = openFinder;
  $("loading").append(retry);
}
function pick(row) {
  door = row;
  $("search").value = row[2];
  $("results").hidden = true;
  write(
    "doorid",
    row[1] +
      " · " +
      number(row[3]) +
      " " +
      (row[3] === 1 ? "resident" : "residents") +
      " · " +
      metres(d.contact[row[1]]) +
      " to G2 network" +
      (d.bridge_checks?.includes(row[1]) ? " · Bridge approach width unverified" : "") +
      (d.entry_unknown?.includes(row[1]) ? " · Raised entry steps unknown" : ""),
  );
  recompute();
}
function choose(key, params = []) {
  const n = ++request;
  document.body.dataset.ready = "";
  $("loading").hidden = false;
  write("loading", "Opening " + settlements.get(key).name + "…");
  $("place").value = key;
  pending = { n, params, key };
  const source = document.createElement("script");
  source.src = "places/" + key + ".js";
  source.onerror = () => {
    source.remove();
    if (n === request) fail(Error("Missing local file for " + key));
  };
  source.dataset.request = n;
  document.body.append(source);
}
globalThis.receive = async function (payload) {
  const source = document.currentScript;
  const { n, params, key } = pending;
  source.remove();
  if (+source.dataset.request !== n) return;
  try {
    const raw = Uint8Array.from(atob(payload), (c) => c.charCodeAt(0));
    const stream = new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip"));
    const data = await new Response(stream).json();
    if (data.key !== key) throw Error("Settlement mismatch");
    const tile = new Image(),
      context = new Image();
    tile.src = "data:image/png;base64," + data.relief[4];
    context.src = "data:image/png;base64," + data.context[4];
    await Promise.all([tile.decode(), context.decode()]);
    if (n !== request) return;
    d = data;
    view.work = null;
    relief = tile;
    contextTile = context;
    graph = new Graph(d);
    roofs = new Map(d.doors.map((r) => [r[5], r]));
    const [id, t, p, w, m, r] = params;
    state.profile = Object.hasOwn(rules.profiles, p) ? p : d.default[0];
    state.weather = Object.hasOwn(rules.weather, w) ? w : d.default[1];
    state.phase = m === "0" ? 0 : 1;
    state.target = t === "1" ? 1 : 0;
    state.back = r === "1";
    $("profile").value = state.profile;
    $("target").replaceChildren(...d.targets.map((a, i) => new Option(a[1], i)));
    $("target").value = state.target;
    const place = settlements.get(key);
    write("locality", place.commune_name + " commune · " + place.district_name + " district");
    write("case", d.name + "  /  " + d.title);
    write("work", d.work);
    write("description", d.description);
    $("stairs").hidden = !d.flights.length;
    $("loading").hidden = true;
    pick(d.doors.find((x) => x[1] === id) || d.doors.find((x) => x[1] === d.example));
    document.body.dataset.ready = key;
  } catch (error) {
    if (n === request) fail(error);
  }
};
function recompute() {
  const { profile, weather, target, back } = state;
  const ends = [door[0], d.targets[target][0]];
  $("gate").hidden = ends[0] === ends[1] || !graph.gates.has(door[1]);
  write("gate", back ? "To gate" : "From gate");
  if (back) ends.reverse();
  routes = [0, 1].map((m) => graph.plan(...ends, profile, weather, m));
  buttons.forEach((b) => pressed(b, b.dataset.weather === weather));
  pressed($("reverse"), back);
  write("to", back ? "Start" : "Destination");
  write("reverse", back ? "⇅ To door" : "⇅ Reverse trip");
  for (let m = 0; m < 2; m++) {
    const route = routes[m],
      btn = $("option" + m);
    btn.dataset.status = route.status;
    btn.querySelector("b").textContent = duration(route.time);
    btn.querySelector("small").textContent =
      route.length == null
        ? "No connection"
        : route.status === 3
          ? "No passage"
          : route.status === 2
            ? "Optimistic only"
            : states[route.status];
  }
  const scores = [0, 1].map((m) => d.counts[[target, profile, weather, m].join("/")]);
  const [opened, solo, faster, slower, lost, assisted] =
    d.paired[[target, profile, weather].join("/")];
  const changes = [
    opened && number(opened) + " move from blocked or unknown to a modelled trip.",
    solo && number(solo) + " move from assisted to unassisted.",
    lost && number(lost) + " move to blocked or unknown.",
    assisted && number(assisted) + " now need help.",
    faster && number(faster) + " have faster trips in the same resolved category.",
    slower && number(slower) + " have slower trips in the same resolved category.",
  ].filter(Boolean);
  write(
    "benefit",
    back
      ? "The table gives the same access categories in either direction. Reverse travel times can differ."
      : changes.join(" ") || "No change in resolved access or time for these residents.",
  );
  write("total", number(scores[0].reduce((a, b) => a + b)) + " people");
  $("counts").innerHTML = states
    .map(
      (s, i) =>
        '<tr><td><i style="background:' +
        colors[i] +
        '"></i>' +
        s +
        "</td><td>" +
        number(scores[0][i]) +
        "</td><td>" +
        number(scores[1][i]) +
        "</td></tr>",
    )
    .join("");
  show(state.phase);
  fit();
}
function issue(route) {
  return route.parts.find((x) => x.status === route.status && x.status);
}
function show(m) {
  state.phase = m;
  const route = routes[m],
    bad = issue(route),
    gap = route.length == null;
  for (let j = 0; j < 2; j++) pressed($("option" + j), j === m);
  const msg = ["No modelled barrier", "Help assumed", "Unresolved", "No passage"][route.status];
  write(
    "issue",
    gap ? "No mapped connection" : msg + (bad ? " · " + rules.reasons[bad.reason] : ""),
  );
  $("issue").style.color = colors[route.status];
  write(
    "metrics",
    gap
      ? ""
      : metres(route.length) +
          (route.gain == null
            ? "  ·  Heights incomplete"
            : "  ·  ↑ " + route.gain.toFixed(1) + " m  ·  ↓ " + route.loss.toFixed(1) + " m") +
          "  ·  " +
          (route.unchecked ? "≥ " : "") +
          route.steps +
          " steps",
  );
  write(
    "note",
    gap
      ? "The network has a gap. Only the endpoints are shown. No journey time can be estimated."
      : [
          "Modelled movement time. Pauses depend on the profile.",
          "Time assumes assistance is available. Waiting time is excluded.",
          "Optimistic time only. At least one condition is unknown.",
          "Illustrative alignment only. Distance and climb describe the trace.",
        ][route.status],
  );
  $("focus").hidden = !bad;
  $("links").hidden = !route.parts.length;
  $("elevation").hidden = gap || route.gain == null || d.nodes[route.a][2] == null;
  const hash = [d.key, door[1], state.target, state.profile, state.weather, m, +state.back].join(
    "/",
  );
  history.replaceState(null, "", "#" + hash);
  draw();
}
function fit() {
  view.work = null;
  const pts = routes.flatMap((r) => [r.a, ...r.parts.map((x) => x.b), r.b]).map((i) => d.nodes[i]);
  let l = Infinity,
    r = -Infinity,
    b = Infinity,
    t = -Infinity;
  for (const [x, y] of pts) {
    l = Math.min(l, x);
    r = Math.max(r, x);
    b = Math.min(y, b);
    t = Math.max(t, y);
  }
  const w = map.clientWidth,
    h = map.clientHeight;
  view.x = (l + r) / 2;
  view.y = (b + t) / 2;
  view.s = Math.min(
    16,
    Math.max(w * 0.6, w - 225) / Math.max(1, r - l),
    Math.max(h * 0.4, h - 206) / Math.max(1, t - b),
  );
  draw();
}
function centre(xy, scale) {
  [view.x, view.y] = xy;
  view.s = scale;
  draw();
}
function zoom(f, x = map.clientWidth / 2, y = map.clientHeight / 2) {
  const s = Math.max(0.018, Math.min(70, view.s * f)),
    k = 1 / view.s - 1 / s;
  view.x += (x - map.clientWidth / 2) * k;
  view.y -= (y - map.clientHeight / 2) * k;
  view.s = s;
  draw();
}
function canvas(c) {
  const w = c.clientWidth,
    h = c.clientHeight,
    ratio = Math.min(2, devicePixelRatio);
  if (!w || !h) return null;
  c.width = w * ratio;
  c.height = h * ratio;
  const g = c.getContext("2d");
  g.scale(ratio, ratio);
  g.lineJoin = g.lineCap = "round";
  return { w, h, g };
}
function draw() {
  if (!d || !routes) return;
  const frame = canvas(map);
  if (!frame) return;
  const { w, h, g } = frame,
    { s } = view,
    route = routes[state.phase];
  const X = (x) => w / 2 + (x - view.x) * s,
    Y = (y) => h / 2 - (y - view.y) * s;
  const pt = (i) => [X(d.nodes[i][0]), Y(d.nodes[i][1])];
  const line = (list) => {
    g.moveTo(X(list[0]), Y(list[1]));
    for (let i = 2; i < list.length; i += 2) g.lineTo(X(list[i]), Y(list[i + 1]));
  };
  const stroke = (color, width, dash = []) => {
    g.strokeStyle = color;
    g.lineWidth = width;
    g.setLineDash(dash);
    g.stroke();
    g.setLineDash([]);
  };
  const fill = (color) => {
    g.fillStyle = color;
    g.fill();
  };
  const path = (a, b) => {
    g.moveTo(...pt(a));
    g.lineTo(...pt(b));
  };
  const visible = (x, y, n = 70) =>
    Math.abs(x - view.x) * s < w / 2 + n && Math.abs(y - view.y) * s < h / 2 + n;
  g.fillStyle = "#e1e4dc";
  g.fillRect(0, 0, w, h);
  const [west, south, east, north] = d.region;
  g.fillStyle = "#b6d6d3";
  g.fillRect(X(west), Y(north), (east - west) * s, (north - south) * s);
  g.beginPath();
  d.land.forEach(line);
  fill("#e8e7d5");
  const [cx, cy, cw, ch] = d.context;
  g.drawImage(contextTile, X(cx), Y(cy), cw * s, ch * s);
  const [x, y, dx, dy] = d.relief;
  g.drawImage(relief, X(x), Y(y), s * dx, s * dy);
  g.beginPath();
  d.water.forEach(line);
  stroke("#9fcacb", Math.max(3, 5 * s));
  const links = [[], [], [], [], [], []];
  for (const edge of d.edges) {
    const [a, b, k] = edge;
    if (edge[12] && edge[12] !== state.phase + 1) continue;
    const [u, v] = d.nodes[a];
    if (!visible(u, v, 30 * s + 8)) continue;
    const group =
      k === "main road" || k === "local road" || k === "lane"
        ? 0
        : k === "bridge" || k === "jetty"
          ? 1
          : k === "ramp" || k === "landing"
            ? 4
            : k === "stairs"
              ? 5
              : k === "gate" || k === "entry" || k === "threshold" || k === "pinch"
                ? 3
                : 2;
    links[group].push(edge);
  }
  for (const i of [0, 2, 3, 1, 4, 5]) {
    if (i === 3 && s < 0.65) continue;
    const width = Math.max(i === 3 ? 0.85 : 1.75, [4, 2.1, 1.3, 0.8, 1.35, 1.14][i] * s);
    g.beginPath();
    for (const [a, b] of links[i]) path(a, b);
    stroke(["#b3a68a", "#85664c", "#baa47e", "#c1b893", "#297161", "#8a6040"][i], width + 1.4);
    stroke(["#fff7dd", "#edd3a9", "#fbf1d5", "#fff8e6", "#bde2ce", "#e6bd84"][i], width);
    if (i === 2 && s > 2) stroke("#ae936b", Math.max(0.7, s * 0.055), [2 * s, 1.2 * s]);
  }
  if (s > 0.115)
    for (const [, material, ring, form, finish] of d.roofs) {
      if (!visible(ring[0], ring[1], 60 * s)) continue;
      g.beginPath();
      line(ring);
      g.save();
      g.translate(s * 0.78, s * 1.12);
      fill("#43483838");
      g.restore();
      g.beginPath();
      line(ring);
      fill(finish);
      if (s > 0.4) stroke("#655e50", 0.85);
      if (s > 1.3 && material !== "concrete") {
        g.save();
        g.clip();
        const angle = Math.atan2(Y(ring[3]) - Y(ring[1]), X(ring[2]) - X(ring[0]));
        g.translate(X(ring[0]), Y(ring[1]));
        g.rotate(angle);
        if (s > 3) {
          g.beginPath();
          for (let i = -40; i < 40; i += 0.45) {
            g.moveTo(i * s, -40 * s);
            g.lineTo(i * s, 40 * s);
          }
          stroke("#473c2c32", 0.65);
        }
        g.restore();
        if (ring.length !== 10) continue;
        const p = [0, 2, 4, 6].map((i) => [X(ring[i]), Y(ring[i + 1])]);
        const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
        if (
          Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]) >
          Math.hypot(p[1][0] - p[2][0], p[1][1] - p[2][1])
        )
          p.push(p.shift());
        const first = mid(p[0], p[1]),
          last = mid(p[2], p[3]);
        const a = form === "hip" ? mid(first, mid(first, last)) : first;
        const b = form === "hip" ? mid(last, mid(first, last)) : last;
        g.beginPath();
        g.moveTo(...a);
        g.lineTo(...b);
        g.lineTo(...p[3]);
        g.lineTo(...p[0]);
        fill("#fffbe539");
        g.beginPath();
        g.moveTo(...a);
        g.lineTo(...b);
        g.lineTo(...p[2]);
        g.lineTo(...p[1]);
        fill("#1e272820");
        g.beginPath();
        g.moveTo(...a);
        g.lineTo(...b);
        if (form === "hip")
          for (const [i, t] of [a, a, b, b].entries()) {
            g.moveTo(...t);
            g.lineTo(...p[i]);
          }
        stroke("#fff5dbba", 1.3);
      }
    }
  for (const [a, b, , n, width, , tread, landing, middle = 0] of d.flights) {
    if (width == null) continue;
    const [x, y] = pt(a),
      [u, v] = pt(b);
    g.save();
    g.translate(x, y);
    g.rotate(Math.atan2(v - y, u - x));
    g.beginPath();
    for (let j = 0; j < n; j++) {
      const t = stepAt(j, n, tread, landing, middle) * s;
      g.moveTo(t, (-width * s) / 2);
      g.lineTo(t, (width * s) / 2);
    }
    stroke("#684126", 1.3);
    g.restore();
  }
  if (view.work) {
    g.beginPath();
    for (const [a, b] of view.work) path(a, b);
    stroke("#954b13", 19);
    stroke("#ffcb68", 16);
  }
  const trace = (r) => {
    g.beginPath();
    g.moveTo(...pt(r.a));
    for (const p of r.parts) g.lineTo(...pt(p.b));
  };
  trace(routes[1 - state.phase]);
  stroke("#fffdf3", 6);
  stroke("#814c8c", 3.3, [5, 6]);
  const blocked = route.status === 3,
    color = blocked ? "#9f3c30" : "#174ca0";
  $("legend").innerHTML =
    (route.length == null
      ? "Endpoints only"
      : "<i style='border-color:" + color + "'></i>" + (blocked ? "Blocked trace" : "Route")) +
    (routes[1 - state.phase].length == null ? "" : "<i></i>Other layout") +
    (view.work ? '<span class="work-key">Work site</span>' : "");
  trace(route);
  stroke("#fffef6", 7);
  stroke(color, 4, blocked ? [7, 6] : []);
  let total = 0;
  for (const p of route.parts) {
    total += p.edge[4] * s;
    if (total < 88) continue;
    total = 0;
    const [x, y] = pt(p.a),
      [u, v] = pt(p.b);
    g.save();
    g.translate((x + u) / 2, (y + v) / 2);
    g.rotate(Math.atan2(v - y, u - x));
    g.beginPath();
    g.moveTo(-4, -4);
    g.lineTo(1, 0);
    g.lineTo(-4, 4);
    stroke(color, 5);
    stroke("#fff", 1.7);
    g.restore();
  }
  const occupied = (window.endpointLabels = []);
  const rect = map.getBoundingClientRect();
  const avoid = [
    ...document.querySelectorAll(".mapactions button:not([hidden]),.tools,#legend,#scale"),
  ].map((el) => {
    const b = el.getBoundingClientRect();
    return { l: b.left - rect.left, t: b.top - rect.top, width: b.width, height: b.height };
  });
  const marker = (node, text, ink, above) => {
    const [x, y] = pt(node);
    if (x < 0 || x > w || y < 0 || y > h) return;
    g.font = "600 13px sans-serif";
    const tw = Math.min(g.measureText(text).width + 18, w * 0.69);
    g.beginPath();
    g.arc(x, y, 7, 0, Math.PI * 2);
    fill(ink);
    stroke("#fff", 2.5);
    const l = Math.max(5, Math.min(x - tw / 2, w - tw - 5));
    const t = [above ? -47 : 17, above ? 17 : -47, -79, 49, -111, 81]
      .map((offset) => y + offset)
      .find(
        (t) =>
          t > 2 &&
          t < h - 29 &&
          [...avoid, ...occupied].every(
            (o) =>
              o.l + o.width + 3 < l || o.l > l + tw + 3 || o.t + o.height + 3 < t || o.t > t + 30,
          ),
      );
    if (t === undefined) return;
    occupied.push({ l, t, width: tw, height: 27 });
    g.beginPath();
    g.roundRect(l, t, tw, 27, 5);
    fill(ink);
    g.fillStyle = "white";
    g.fillText(text, l + 9, t + 18, tw - 18);
  };
  const bad = issue(route);
  if (bad) {
    let [x, y] = pt(bad.a);
    const [u, v] = pt(bad.b);
    x = (x + u) / 2;
    y = (y + v) / 2;
    if (
      Math.hypot(x - pt(route.a)[0], y - pt(route.a)[1]) < 17 ||
      Math.hypot(x - pt(route.b)[0], y - pt(route.b)[1]) < 17
    )
      x += 19;
    g.beginPath();
    g.arc(x, y, 9, 0, Math.PI * 2);
    fill(colors[route.status]);
    stroke("#fff", 2);
    g.fillStyle = "#fff";
    g.font = "bold 14px sans-serif";
    g.fillText("!", x - 2.4, y + 5);
  }
  const upper = pt(route.a)[1] < pt(route.b)[1];
  marker(route.a, state.back ? d.targets[state.target][1] : "Start · " + door[2], "#133d3c", upper);
  marker(route.b, state.back ? door[2] : d.targets[state.target][1], color, !upper);
  if (door[0] === route.a || door[0] === route.b) {
    const gate = graph.gates.get(door[1]);
    if (gate != null && s > 4) {
      const [gx, gy] = pt(gate);
      if (Math.hypot(gx - pt(door[0])[0], gy - pt(door[0])[1]) > 19) {
        g.save();
        g.translate(gx, gy);
        g.rotate(Math.PI / 4);
        g.fillStyle = "#113b3a";
        g.fillRect(-4, -4, 8, 8);
        g.strokeStyle = "white";
        g.lineWidth = 1.5;
        g.strokeRect(-4, -4, 8, 8);
        g.restore();
      }
    }
  }
  const unit =
    [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000]
      .filter((x) => x * s <= Math.min(107, w * 0.26))
      .pop() || 1;
  $("scale").style.width = unit * s + "px";
  write("scale", metres(unit));
  elevation(route);
}
function elevation(route) {
  const frame = canvas($("elevation"));
  if (!frame) return;
  const { w, h, g } = frame,
    base = h - 19;
  const z = [route.a, ...route.parts.map((p) => p.b)].map((i) => d.nodes[i][2]);
  const low = Math.min(...z),
    high = Math.max(...z),
    range = Math.max(0.2, high - low);
  const x = (m) => 49 + ((w - 64) * m) / (route.length || 1),
    y = (t) => base - 3 - ((base - 16) * (t - low)) / range;
  g.font = "11px sans-serif";
  g.fillStyle = "#3b5751";
  g.strokeStyle = "#c7d4ca";
  for (const [text, yy] of [
    [low, base - 3],
    [high, 13],
  ]) {
    g.fillText(text.toFixed(1), 0, yy + 3);
    g.beginPath();
    g.moveTo(49, yy);
    g.lineTo(w - 15, yy);
    g.stroke();
  }
  g.fillText("m", 0, h - 2);
  g.fillText("0", 49, h - 2);
  g.textAlign = "right";
  g.fillText(metres(route.length), w - 14, h - 2);
  let length = 0;
  g.beginPath();
  g.moveTo(x(0), base);
  g.lineTo(x(0), y(z[0]));
  const pieces = route.parts.map((p, i) => {
    const l = length;
    length += p.edge[4];
    g.lineTo(x(length), y(z[i + 1]));
    return [p, l, length, y(z[i]), y(z[i + 1])];
  });
  g.lineTo(x(length), base);
  g.closePath();
  g.fillStyle = "#dbe7dc";
  g.fill();
  for (const [p, l, r, a, b] of pieces) {
    g.beginPath();
    g.moveTo(x(l), a);
    g.lineTo(x(r), b);
    g.strokeStyle = colors[p.status];
    g.lineWidth = p.status ? 3.2 : 2;
    g.stroke();
  }
  $("elevation").onclick = (event) => {
    const f = pieces.find((p) => x(p[2]) >= event.offsetX);
    if (f) centre(d.nodes[f[0].a], Math.max(view.s, 5));
  };
}
function dialog(title, html) {
  $("copy").innerHTML = '<h2 id="detail-title">' + clean(title) + "</h2>" + html;
  $("detail").showModal();
  $("detail").scrollTop = 0;
}
function stairDetail() {
  const route = routes[state.phase];
  const initial = flightFor(d, route, door[1]);
  dialog(
    d.name + " · Exterior steps",
    '<label for="flight">Step section</label><select id="flight"></select><div id="section"></div>' +
      '<button id="locate">Locate on map</button> <button id="try-door">Try this door</button>',
  );
  const picker = $("flight");
  const byID = new Map(d.doors.map((r) => [r[1], r]));
  d.flights.forEach(([a, b, ref, n], i) => {
    const onRoute = route.parts.some((p) => (p.a === a && p.b === b) || (p.a === b && p.b === a));
    const label = d.names?.[ref] || byID.get(doorRef(ref))?.[2] || doorRef(ref);
    picker.add(
      new Option(i + 1 + ". " + label + " · " + n + " steps" + (onRoute ? " · on trace" : ""), i),
    );
  });
  const select = () => {
    $("section").innerHTML = flightSection(d, +picker.value, state.phase);
    const row = byID.get(doorRef(d.flights[+picker.value][2]));
    const button = $("try-door");
    button.hidden = !row;
    button.dataset.door = row?.[1] || "";
    button.onclick = () => {
      $("detail").close();
      pick(row);
    };
  };
  picker.value = initial;
  picker.onchange = select;
  select();
  $("locate").onclick = () => {
    const [a, b] = d.flights[+picker.value],
      u = d.nodes[a],
      v = d.nodes[b];
    $("detail").close();
    view.work = null;
    centre(
      [(u[0] + v[0]) / 2, (u[1] + v[1]) / 2],
      Math.min(
        28,
        map.clientWidth / (Math.abs(u[0] - v[0]) + 10),
        map.clientHeight / (Math.abs(u[1] - v[1]) + 10),
      ),
    );
  };
}
function gateComparison() {
  const { profile, weather, target, back } = state;
  const [node, id, address] = door;
  const [stop, name] = d.targets[target];
  const gate = graph.gates.get(id);
  if (gate === undefined || node === stop) return;
  const alternate = [0, 1].map((m) => graph.gateRoute(id, node, stop, profile, weather, m, back));
  const cell = (r) => {
    const bad = issue(r);
    const time = r.time == null ? "" : duration(r.time) + (r.status === 2 ? " · optimistic" : "");
    const finding = r.length == null ? "No connection" : bad ? rules.reasons[bad.reason] : "";
    return (
      '<td><b style="color:' +
      colors[r.status] +
      '">' +
      states[r.status] +
      "</b>" +
      "<span>" +
      clean(time) +
      "</span><small>" +
      clean(finding) +
      "</small></td>"
    );
  };
  const row = (label, pair) =>
    '<tr><th scope="row">' +
    (back ? "To " : "From ") +
    label +
    "</th>" +
    pair.map(cell).join("") +
    "</tr>";
  const flight = d.flights.find((f) => doorRef(f[2]) === id);
  const entry = d.entry_unknown?.includes(id)
    ? "A raised entry is possible here. The number of steps is unknown."
    : flight
      ? (flight[2].startsWith("ENTRY:") ? "The hypothetical raised entry" : "The S1 approach") +
        " has " +
        flight[3] +
        " exterior steps."
      : "The model omits the private approach in the gate comparison.";
  dialog(
    "Door or gate?",
    '<p class="gate-context">' +
      clean(d.name + " · " + rules.profiles[profile].label + " · " + weather) +
      "</p>" +
      "<p><b>" +
      clean(address) +
      "</b><br>" +
      clean((back ? "Returning from " : "Going to ") + name) +
      "</p>" +
      '<table id="gate-comparison"><thead><tr><th>Trip</th><th>Today</th><th>Proposal</th></tr></thead><tbody>' +
      row("door", routes) +
      row("gate", alternate) +
      "</tbody></table>" +
      '<p class="gate-detail">' +
      entry +
      " " +
      (back
        ? "Stopping at the gate leaves the final stretch to the door unresolved."
        : "Starting at the gate assumes the traveller has already reached it.") +
      "</p>" +
      '<p class="muted">Each trip is calculated independently. Times marked optimistic depend on uncertain conditions. Resident counts still use the door.</p>' +
      '<button id="locate-gate">Show gate on map</button>',
  );
  $("locate-gate").onclick = () => {
    $("detail").close();
    view.work = null;
    centre(d.nodes[gate], 32);
  };
}
function notes() {
  dialog(
    "Reading the national study",
    "<p>Search by settlement, commune, district or ID. The six pilots explore named projects. Other places open at a trip to the settlement stop. Try the second destination as a comparison. Choose a door by address, ID or roof. Reverse the trip to test the climb home.</p>" +
      "<p><b>Reading the map</b> Purple shows the other layout where it diverges. A broken red trace illustrates a blockage. With no mapped connection the map shows endpoints only. A diamond marks the gate at close zoom. Select a point on the elevation chart to locate it.</p>" +
      "<p><b>Resident comparison</b> Each column applies one profile to the same fictional residents, each counted once at home. Trips favour the least restrictive path, then the fastest in that group. Access rules apply both ways. Time comparisons run from door to destination. Actual use of mobility aids is unknown.</p>" +
      "<p><b>Unassisted</b> means no extra help for the chosen profile. <b>Needs help</b> assumes assistance is immediately available. <b>Unknown</b> leaves a condition unresolved and gives an optimistic time. <b>Blocked</b> includes failed alternatives and gaps in the mapped network.</p>" +
      "<p><b>Sources and limits</b> G2 supplies the doors, paths, buildings and regional network. Contact distance follows the registered walk to that network, independently of the selected route. S1 provides terrace approaches. M2 models terrain, widths, weather, surfaces, steps and proposals. Uncertainty on shared bridge approaches can affect several journeys.</p>" +
      "<p><b>Raised entries</b> Across all settlements, including the pilots, the H3 housing study adds 0.75 m for piers or 0.35 m for stone bases at residential and mixed-use properties. S1 approaches and explicit entrance projects take precedence. Where a straight flight cannot be modelled, steps remain unknown.</p>" +
      "<p><b>From gate</b> compares the selected journey with a fresh calculation that omits the private approach. Reverse the trip to compare arrival at the gate and arrival at the door. These comparisons leave the resident totals unchanged.</p>" +
      "<p>Use this fictional exercise for comparison only. Times exclude queues, assistance delays, boarding and indoor travel. Open MOBILITY-NATIONAL.md and MOBILITY-SOURCES.md in this folder for assumptions and country studies.</p>",
  );
}
function inspect() {
  const r = routes[state.phase];
  const rows = r.parts.map((p) => {
    const [, , kind, ref, len, grade, width, steps, surface, cross, rail, hazard] = p.edge;
    const rise = grade == null ? "?" : ((p.a === p.edge[0] ? 1 : -1) * grade).toFixed(1) + "%";
    return (
      "<tr><td>" +
      clean(d.names?.[ref] || kind) +
      "<br><small>E" +
      p.index +
      " · " +
      clean(rules.surfaces[surface]) +
      (hazard < 0 ? " · hazard unknown" : hazard ? " · " + rules.barriers[hazard] : "") +
      (rail === 1 ? " · rail" : rail < 0 ? " · rail unknown" : "") +
      "</small></td><td>" +
      len.toFixed(1) +
      "</td><td>" +
      rise +
      "</td><td>" +
      (width ?? "?") +
      "</td><td>" +
      (steps < 0 ? "?" : steps) +
      '</td><td style="color:' +
      colors[p.status] +
      '">' +
      clean(rules.reasons[p.reason]) +
      "</td></tr>"
    );
  });
  dialog(
    r.status === 3 ? "Blocked trace" : "Journey links",
    "<p>Link numbers match " +
      d.key +
      ' in the GeoPackage. Distances and clear widths are in metres. Positive grade climbs in the selected direction.</p><div style="overflow:auto"><table style="min-width:510px"><thead><tr><th>Way</th><th>Length</th><th>Grade</th><th>Width</th><th>Steps</th><th>Finding</th></tr></thead><tbody>' +
      rows.join("") +
      "</tbody></table></div>",
  );
}
let drag = null;
map.onpointerdown = (e) => {
  map.setPointerCapture(e.pointerId);
  drag = [e.offsetX, e.offsetY, view.x, view.y];
};
map.onpointermove = (e) => {
  if (!drag) return;
  view.x = drag[2] - (e.offsetX - drag[0]) / view.s;
  view.y = drag[3] + (e.offsetY - drag[1]) / view.s;
  draw();
};
map.onpointercancel = () => {
  drag = null;
};
map.onpointerup = (e) => {
  if (!drag) return;
  const tap = Math.hypot(e.offsetX - drag[0], e.offsetY - drag[1]) < 5;
  drag = null;
  if (!tap) return;
  const x = view.x + (e.offsetX - map.clientWidth / 2) / view.s,
    y = view.y - (e.offsetY - map.clientHeight / 2) / view.s;
  for (const [id, , p] of d.roofs) {
    if (!roofs.has(id)) continue;
    let inside = false;
    for (let i = 2; i < p.length; i += 2) {
      const ax = p[i - 2],
        ay = p[i - 1],
        bx = p[i],
        by = p[i + 1];
      if (ay > y !== by > y && x < ax + ((bx - ax) * (y - ay)) / (by - ay)) inside = !inside;
    }
    if (inside) {
      pick(roofs.get(id));
      break;
    }
  }
};
map.addEventListener(
  "wheel",
  (e) => {
    e.preventDefault();
    zoom(Math.exp(-Math.max(-1, Math.min(1, e.deltaY / 360))), e.offsetX, e.offsetY);
  },
  { passive: false },
);
map.onkeydown = (e) => {
  if ("+=-".includes(e.key)) zoom(e.key === "-" ? 0.7 : 1.4);
  else if (e.key.startsWith("Arrow")) {
    view.x += (((e.key === "ArrowRight") - (e.key === "ArrowLeft")) * 50) / view.s;
    view.y += (((e.key === "ArrowUp") - (e.key === "ArrowDown")) * 50) / view.s;
    draw();
  } else return;
  e.preventDefault();
};
for (const [id, p] of Object.entries(rules.profiles)) $("profile").add(new Option(p.label, id));
$("place").onchange = (e) => choose(e.target.value);
$("profile").onchange = (e) => {
  state.profile = e.target.value;
  recompute();
};
$("target").onchange = (e) => {
  state.target = +e.target.value;
  recompute();
};
$("reverse").onclick = () => {
  state.back = !state.back;
  recompute();
};
buttons.forEach(
  (b) =>
    (b.onclick = () => {
      state.weather = b.dataset.weather;
      recompute();
    }),
);
$("fit").onclick = fit;
$("plus").onclick = () => zoom(1.7);
$("minus").onclick = () => zoom(1 / 1.7);
$("option0").onclick = () => show(0);
$("option1").onclick = () => show(1);
$("focus").onclick = () => {
  view.work = null;
  centre(d.nodes[issue(routes[state.phase]).a], 12);
};
$("works").onclick = () => {
  const links = d.edges.filter((e) => e[12] === 2);
  view.work = links;
  const coords = links.flatMap((e) => [d.nodes[e[0]], d.nodes[e[1]]]);
  const x = coords.map((p) => p[0]),
    y = coords.map((p) => p[1]);
  const dx = Math.max(...x) - Math.min(...x),
    dy = Math.max(...y) - Math.min(...y);
  centre(
    [Math.min(...x) + dx / 2, Math.min(...y) + dy / 2],
    Math.min(24, map.clientWidth / (dx + 12), map.clientHeight / (dy + 12)),
  );
};
$("sample").onclick = () => choose(d.key);
$("stairs").onclick = stairDetail;
$("gate").onclick = gateComparison;
$("guide").onclick = $("about").onclick = notes;
$("links").onclick = inspect;
$("search").onfocus = (e) => e.target.select();
$("search").oninput = (e) => {
  const q = e.target.value.trim().toLowerCase(),
    out = $("results");
  out.replaceChildren();
  out.hidden = !q;
  if (!q) return;
  for (const row of d.doors) {
    if (!row[1].toLowerCase().includes(q) && !row[2].toLowerCase().includes(q)) continue;
    const button = document.createElement("button");
    button.innerHTML = clean(row[2]) + "<small>" + clean(row[1]) + "</small>";
    button.onclick = () => pick(row);
    out.append(button);
    if (out.childElementCount === 20) break;
  }
  if (!out.childElementCount) out.textContent = "No matching door";
};
$("search").onkeydown = (e) => {
  if (e.key === "Enter" && !$("results").hidden) $("results").firstElementChild?.click();
  if (e.key === "ArrowDown") $("results").firstElementChild?.focus();
  if (e.key === "Escape") {
    $("results").hidden = true;
    $("search").value = door[2];
  }
};
document.addEventListener("click", (e) => {
  if (door && !e.target.closest(".lookup")) {
    $("results").hidden = true;
    $("search").value = door[2];
  }
});
new ResizeObserver(() => {
  if (routes) fit();
}).observe(map);
function restore() {
  const [key, ...params] = location.hash.slice(1).split("/");
  if (settlements.has(key)) choose(key, params);
  else choose(defaultKey);
}
window.onhashchange = restore;
restore();
