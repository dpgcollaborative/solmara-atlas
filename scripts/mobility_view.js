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
  }
  cost(j, p, w) {
    const [, , , , length, grade, width, steps, surface, cross, rail, hazard] = this.d.edges[j >> 1];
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
          dz = d.nodes[y][2] - d.nodes[x][2];
        parts.push({ a: x, b: y, index: j >> 1, edge, status, reason, dz });
        length += edge[4];
        gain += Math.max(dz, 0);
        loss += Math.max(-dz, 0);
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
    throw Error("No mapped connection");
  }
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
const clean = (t) => String(t).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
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
const defaultKey = $("place").value;
function fail(error) {
  $("loading").hidden = false;
  write("loading", "Could not read the pilot. " + error.message);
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
      " to G2 network",
  );
  recompute();
}
function choose(key, params = []) {
  const n = ++request;
  document.body.dataset.ready = "";
  $("loading").hidden = false;
  $("place").value = key;
  pending = { n, params, key };
  const source = document.createElement("script");
  source.src = "places/" + key + ".js";
  source.onerror = () => fail(Error("Missing local file for " + key));
  source.dataset.request = n;
  document.body.append(source);
}
globalThis.receive = async function (payload) {
  const source = document.currentScript;
  const { n, params, key } = pending;
  if (+source.dataset.request !== n) return;
  source.remove();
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
    write("case", d.name + "  /  " + d.title);
    write("work", d.work);
    write("description", d.description);
    $("stairs").hidden = !d.flights.length;
    $("loading").hidden = true;
    pick(d.doors.find((x) => x[1] === id) || d.doors.find((x) => x[1] === d.example));
    document.body.dataset.ready = key;
  } catch (error) {
    fail(error);
  }
};
function recompute() {
  const { profile, weather, target, back } = state;
  const ends = [door[0], d.targets[target][0]];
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
      route.status === 3 ? "No passage" : route.status === 2 ? "Optimistic only" : states[route.status];
  }
  const scores = [0, 1].map((m) => d.counts[[target, profile, weather, m].join("/")]);
  const [opened, solo, faster] = d.paired[[target, profile, weather].join("/")];
  write(
    "benefit",
    back
      ? "The table gives the same access categories in either direction. Reverse travel times can differ."
      : opened
        ? number(opened) + " move from blocked or unknown to a modelled trip, with or without help."
        : solo
          ? number(solo) + " move from assisted to unassisted."
          : faster
            ? number(faster) +
              " have faster trips in the same access category, excluding unresolved trips."
            : "No gain in modelled access or time for resolved trips.",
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
    bad = issue(route);
  for (let j = 0; j < 2; j++) pressed($("option" + j), j === m);
  const msg = ["No modelled barrier", "Help assumed", "Unresolved", "No passage"][route.status];
  write("issue", msg + (bad ? " · " + rules.reasons[bad.reason] : ""));
  $("issue").style.color = colors[route.status];
  write(
    "metrics",
    metres(route.length) +
      "  ·  ↑ " +
      route.gain.toFixed(1) +
      " m  ·  ↓ " +
      route.loss.toFixed(1) +
      " m  ·  " +
      (route.unchecked ? "≥ " : "") +
      route.steps +
      " steps",
  );
  write(
    "note",
    [
      "Modelled movement time. Pauses depend on the profile.",
      "Time assumes assistance is available. Waiting time is excluded.",
      "Optimistic time only. At least one condition is unknown.",
      "Illustrative alignment only. Distance and climb describe the trace.",
    ][route.status],
  );
  $("focus").hidden = !bad;
  const hash = [d.key, door[1], state.target, state.profile, state.weather, m, +state.back].join("/");
  history.replaceState(null, "", "#" + hash);
  draw();
}
function fit() {
  const pts = routes.flatMap((r) => [r.a, ...r.parts.map((x) => x.b)]).map((i) => d.nodes[i]);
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
  for (const [a, b, , n, width, , tread, landing] of d.flights) {
    const [x, y] = pt(a),
      [u, v] = pt(b);
    g.save();
    g.translate(x, y);
    g.rotate(Math.atan2(v - y, u - x));
    g.beginPath();
    for (let j = 0; j < n; j++) {
      const t = (landing + tread * j) * s;
      g.moveTo(t, (-width * s) / 2);
      g.lineTo(t, (width * s) / 2);
    }
    stroke("#684126", 1.3);
    g.restore();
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
            (o) => o.l + o.width + 3 < l || o.l > l + tw + 3 || o.t + o.height + 3 < t || o.t > t + 30,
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
    const gatePart = state.back
      ? route.parts.findLast((p) => p.edge[3] === door[1])
      : route.parts.find((p) => p.edge[3] === door[1]);
    if (gatePart && s > 4) {
      const gate = state.back
        ? route.parts.find((p) => p.edge[3] === door[1]).a
        : route.parts.findLast((p) => p.edge[3] === door[1]).b;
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
  $("legend").innerHTML =
    "<i style='border-color:" +
    color +
    "'></i>" +
    (blocked ? "Blocked trace" : "Route") +
    "<i></i>Other layout";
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
  $("copy").innerHTML = "<h2>" + clean(title) + "</h2>" + html;
  $("detail").showModal();
  $("detail").scrollTop = 0;
}
function stairDetail() {
  const [a, b, lane, n, width, rise, tread, level] = d.flights[0];
  const base = 180,
    s = 112,
    start = 37;
  let path = "M" + start + " " + base + "h" + level * s;
  for (let i = 0; i < n; i++) path += "v-" + (rise / n) * s + "h" + tread * s;
  path += "h" + level * s;
  const alt = d.key === "ST-0904";
  dialog(
    d.name + " · garden steps",
    "<p>Modelled section along " +
      clean(lane) +
      ". Horizontal and vertical scales match.</p>" +
      '<svg viewBox="0 0 530 219" role="img" aria-label="' +
      n +
      ' risers and two level landings"><path d="' +
      path +
      'V199H37Z" fill="#eedbbb"/><path d="' +
      path +
      '" stroke="#164f49" stroke-width="4" fill="none"/>' +
      '<g fill="#164f49" font-size="14"><text x="37" y="160">' +
      d.nodes[a][2].toFixed(2) +
      ' m</text><text x="486" text-anchor="end" y="' +
      (base - s * rise - 18) +
      '">' +
      d.nodes[b][2].toFixed(2) +
      " m</text></g></svg>" +
      "<p><b>" +
      n +
      " risers of " +
      Math.round((rise * 1000) / n) +
      " mm</b> · " +
      Math.round(tread * 1000) +
      " mm tread · " +
      width +
      " m clear width · " +
      level.toFixed(2) +
      " m landing at each end. No rail assumed.</p>" +
      "<p>" +
      (alt
        ? "The proposal keeps the flight. Two 8.3 m runs climb at about 4.8% with rails and a level return between them."
        : "The proposal elsewhere in this settlement leaves the steps in place.") +
      ' These dimensions are fictional design inputs.</p><button id="locate">Locate on map</button>',
  );
  $("locate").onclick = () => {
    $("detail").close();
    centre(d.nodes[a], Math.min(22, map.clientWidth / 22));
  };
}
function notes() {
  dialog(
    "Reading the pilot",
    "<p>Choose an address, destination and travel profile. Compare today’s assumed conditions with the proposed work. Reverse the trip to test the climb home. Select a roof to try another door. Select a point on the elevation chart to locate it.</p>" +
      "<p><b>What changes?</b> The alternative layout is drawn in purple wherever it diverges. A red broken line shows one short alignment through barriers when the network has no feasible path. It is not a travel instruction. At close zoom a diamond marks the gate. The G2 contact distance follows the registered walk to the regional network, independently of your selected route.</p>" +
      "<p><b>Resident comparison</b> Each column counts the same residents, once at each occupied door, under a single hypothetical profile. Outcomes use the least restrictive path available, then the fastest in that group. The access thresholds are symmetric. Uphill and downhill times differ.</p>" +
      "<p><b>Unassisted</b> means the model found no additional barrier for this profile. <b>Needs help</b> assumes assistance is available. <b>Unknown</b> means a missing value or weather condition prevents a conclusion. <b>Blocked</b> means all mapped alternatives fail a scenario rule.</p>" +
      "<p>G2 supplies the doors, paths, buildings and regional network. M1 adds simulated terrain, widths, weather events, surfaces and stairs. Shared paths are assumed continuous except at explicit steps. An unrecorded stair could change the result. Unchecked gates have unknown width and stair status.</p>" +
      "<p>No certification or safety assessment. Journey times exclude queues, assistance delays, boarding and indoor travel. Open the local MOBILITY.md and MOBILITY-SOURCES.md for the assumptions and country studies.</p>",
  );
}
function inspect() {
  const r = routes[state.phase];
  const rows = r.parts.map((p) => {
    const [, , kind, ref, len, grade, width, steps, surface, cross, rail, hazard] = p.edge;
    const rise = grade == null ? "?" : ((p.a === p.edge[0] ? 1 : -1) * grade).toFixed(1) + "%";
    return (
      "<tr><td>" +
      clean(d.names[ref] || kind) +
      "<br><small>E" +
      p.index +
      " · " +
      clean(rules.surfaces[surface]) +
      (hazard ? " · " + rules.barriers[hazard] : "") +
      (rail === 1 ? " · rail" : "") +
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
$("focus").onclick = () => centre(d.nodes[issue(routes[state.phase]).a], 12);
$("works").onclick = () => {
  const links = d.edges.filter((e) => e[12] === 2);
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
  if ([...$("place").options].some((o) => o.value === key)) choose(key, params);
  else choose(defaultKey);
}
window.onhashchange = restore;
restore();
