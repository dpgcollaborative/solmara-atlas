"use strict";
const $ = (k) => document.getElementById(k);
const map = regionalMap(document.querySelector("canvas"), study),
  engine = regionalEngine(study, timetable, rules);
const places = new Map(study.places.map((p) => [p.key, p]));
const examples = {
  pyr: { place: "ST-0739", door: "D-0739-16145", site: "HF-013" },
  bank: { place: "ST-0739", door: "D-0739-16145", site: "BK-006" },
  nor: { place: "ST-0187", door: "D-0187-06363", site: "MK-001" },
  chair: {
    place: "ST-0187",
    door: "D-0187-06363",
    site: "HF-009",
    profile: "chair",
    crew: "booked",
    departure: "05:00",
  },
  orvan: { place: "ST-0904", door: "D-0904-100702", site: "HF-013" },
  galel: { place: "LC-020207-02", door: places.get("LC-020207-02").example, site: "MK-001" },
  south: { place: "ST-0703", door: places.get("ST-0703").example, site: "HF-006" },
  islands: { place: "ST-0187", to: "ST-0739", departure: "05:00" },
};
const distance = (m) => (m < 1000 ? Math.round(m) + " m" : (m / 1000).toFixed(1) + " km");
const esc = (s) =>
  String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const clock = engine.clock;
function duration(seconds) {
  const n = Math.round(seconds / 60);
  return n < 1 && seconds > 0
    ? "under 1 min"
    : n < 60
      ? n + " min"
      : Math.floor(n / 60) + " h " + String(n % 60).padStart(2, "0");
}
const status = {
  unknown: "Access unverified",
  blocked: "Blocked",
  disconnected: "No link",
  no_service: "No service",
  accessible: "Unassisted",
  assistance: "Needs help",
};
const days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const opts = (k, rows) => $(k).replaceChildren(...rows.map(([v, label]) => new Option(label, v)));
const ordered = [...places.values()]
  .sort((a, b) => a.name.localeCompare(b.name))
  .map((p) => [p.key, p.name + " · " + p.key]);
opts("place", ordered);
for (const [title, rows] of [
  ["Named service doors", [...engine.sites].map(([k, s]) => [k, s.name + " · " + k])],
  ["Settlement stops", ordered],
]) {
  const g = document.createElement("optgroup");
  g.label = title;
  for (const [v, t] of rows) g.append(new Option(t, v));
  $("target").append(g);
}
opts(
  "day",
  days.map((d, i) => [i + 1, d]),
);
opts(
  "profile",
  Object.entries(rules.profiles).map(([id, r]) => [id, r.label]),
);
opts("closed", [
  ["", "None"],
  ...timetable.lines.map((l) => [
    l.id,
    l.id + " · " + timetable.labels[l.nodes[0]] + " to " + timetable.labels[l.nodes.at(-1)],
  ]),
]);
const ranges = {
  visit: [0, 15, 30, 45, 60, 90, 120, 180],
  walkLimit: [0, 10, 20, 30, 60, 90, 120, 240, 360, 480, 720],
  delay: [0, 10, 15, 30, 45, 60, 90, 120],
};
for (const [id, values] of Object.entries(ranges))
  opts(
    id,
    values.map((n) => [n, duration(n * 60)]),
  );
const settings = [
  "place",
  "day",
  "departure",
  "profile",
  "weather",
  "mode",
  "crew",
  "landing",
  ...Object.keys(ranges),
];
const cache = new Map();
globalThis.receive = (text) => {
  const tag = document.currentScript;
  (async () => {
    const stream = new Blob([Uint8Array.from(atob(text), (c) => c.charCodeAt(0))])
      .stream()
      .pipeThrough(new DecompressionStream("gzip"));
    const d = await new Response(stream).json();
    if (d.key !== tag.dataset.key) throw Error("Unexpected settlement");
    d.graph = new Graph(d);
    return d;
  })().then(tag.ok, tag.bad);
};
function load(key) {
  if (!cache.has(key)) {
    const script = document.createElement("script");
    cache.set(
      key,
      new Promise((ok, bad) => {
        script.dataset.key = key;
        script.ok = ok;
        script.bad = bad;
        script.onerror = () => bad(Error("Missing geography " + key));
        script.src = "places/" + key + ".js";
        document.body.append(script);
      })
        .finally(() => script.remove())
        .catch((e) => {
          cache.delete(key);
          throw e;
        }),
    );
    if (cache.size > 3) cache.delete(cache.keys().next().value);
  }
  return cache.get(key);
}
let model,
  origin,
  request,
  back = false,
  serial = 0;
function bookmark(o) {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(o)) if (!Array.isArray(v) || v.length) q.set(k, String(v));
  return q.toString();
}
function parse() {
  const q = new URLSearchParams(location.hash.slice(1)),
    o = Object.fromEntries(q);
  for (const k of ["day", ...Object.keys(ranges)]) if (q.has(k)) o[k] = Number(o[k]);
  for (const k of ["closed", "full"]) if (q.has(k)) o[k] = o[k].split(",");
  if (q.has("proposal")) {
    if (!["true", "false"].includes(o.proposal)) throw Error("Invalid layout");
    o.proposal = o.proposal === "true";
  }
  return o;
}
function error(e) {
  $("busy").hidden = true;
  $("error").hidden = false;
  $("error").textContent = e.message + ". Choose a journey above to start again.";
  document.querySelector(".layout").hidden = true;
  document.body.dataset.ready = "";
}
async function update(input, keep = false) {
  const token = ++serial;
  document.body.dataset.ready = "";
  $("busy").hidden = false;
  $("error").hidden = true;
  document.querySelector(".layout").hidden = false;
  document.querySelector(".layout").inert = true;
  try {
    const o = engine.clean(input);
    if (o.closed.length > 1 || o.closed.some((k) => !timetable.lines.some((l) => l.id === k)))
      throw Error("Use the simulator for edge closures");
    const dest = o.to || engine.sites.get(o.site).place_id;
    const [d, last] = await Promise.all([load(o.place), o.site ? load(dest) : null]);
    if (token !== serial) return;
    const data = { [o.place]: d };
    if (last) data[dest] = last;
    model = engine.trip(o, data);
    origin = d;
    request = o;
    for (const k of settings) {
      if (ranges[k] && ![...$(k).options].some((v) => +v.value === o[k]))
        $(k).add(new Option(duration(o[k] * 60), o[k]));
      $(k).value = o[k];
    }
    $("closed").value = o.closed[0] || "";
    $("proposal").checked = o.proposal;
    $("restore").hidden = !o.full.length;
    $("target").value = o.site || o.to;
    const row = d.doors.find((r) => r[1] === o.door);
    $("search").value = row ? row[2] : "";
    $("origin").textContent = row ? o.door : "Settlement stop";
    $("reset").hidden = !row;
    $("results").hidden = true;
    $("route").textContent =
      d.name + (dest === d.key ? " · Local" : " to " + places.get(dest).name);
    $("title").textContent = o.site
      ? engine.sites.get(o.site).name
      : places.get(dest).name + " stop";
    back = keep && back && !!model.home;
    history.replaceState(null, "", "#" + bookmark(o));
    render();
    document.body.dataset.ready = o.site || o.to;
  } catch (e) {
    if (token === serial) error(e);
  } finally {
    if (token === serial) {
      $("busy").hidden = true;
      document.querySelector(".layout").inert = false;
    }
  }
}
function toggle(node, trip, label) {
  node.disabled = !trip;
  node.setAttribute("aria-pressed", String((node.id === "back") === back));
  node.innerHTML =
    label +
    "<strong>" +
    (!trip
      ? "Unavailable"
      : trip.seconds === null
        ? status[trip.status]
        : clock(trip.arrival) + " · " + duration(trip.seconds)) +
    "</strong>";
}
function render() {
  toggle($("out"), model, "Arrive at destination");
  toggle($("back"), model.home, "Back at origin");
  const trip = back ? model.home : model;
  const { seconds, legs } = trip;
  $("which").textContent = back ? "Return journey" : "Outward journey";
  const service = engine.sites.get(request.site);
  const note = {
    in_session: "Within assumed hours",
    outside_session: "Outside assumed hours",
    early_opening_unknown: "Early opening unconfirmed",
    activation_unknown: "Shelter activation unknown",
    stop: "Settlement stop only",
    return: "Back at the origin",
  };
  const hours = service?.days && !back ? " · " + service.opens + " to " + service.closes : "";
  const summary = $("summary");
  summary.className =
    seconds === null || (!back && (model.home?.seconds === null || trip.window !== "in_session"))
      ? "warn"
      : "";
  summary.innerHTML =
    seconds === null
      ? "<b>" + status[trip.status] + "</b>" + esc(trip.reason)
      : "<b>" +
        note[trip.window] +
        hours +
        "</b>" +
        (back
          ? "Left at " + clock(model.arrival + request.visit * 60) + " after the assumed visit."
          : model.home.seconds === null
            ? "No trip home today after a " + request.visit + " min visit."
            : "Return tested after " + request.visit + " min, regardless of opening.");
  if (!back && model.visitFits === false) summary.append(" The visit would run past closing.");
  if (model.home?.status === "no_service")
    for (const gate of model.home.lastFerries) {
      if (gate.cutoff == null)
        summary.append(" All return sailings from " + gate.from + " are full.");
      else if (gate.cutoff < model.arrival + request.visit * 60)
        summary.append(" Last check-in at " + gate.from + " is " + clock(gate.cutoff) + ".");
    }
  const steps = $("steps");
  steps.replaceChildren();
  if (seconds === null) {
    const p = document.createElement("p");
    p.textContent =
      "Try changing departure, weather, walking time or boarding conditions. The search ends at midnight.";
    steps.append(p);
  }
  legs.forEach((l, i) => {
    const item = document.createElement("button");
    item.dataset.mode = l.mode;
    item.innerHTML =
      "<time>" +
      clock(l.depart ?? l.start) +
      "</time><b>" +
      (l.mode === "walk" ? "Walk" : l.mode === "ferry" ? "Ferry " + l.line : "Bus " + l.line) +
      "</b><small>To " +
      esc(l.to) +
      "</small><small>" +
      distance(l.metres) +
      " · " +
      duration(l.ride ?? l.seconds) +
      (l.wait ? " · " + duration(l.wait) + " before departure" : "") +
      "</small>";
    item.onclick = () => focusLeg(i);
    steps.append(item);
  });
  focusLeg(-1);
}
function focusLeg(i) {
  const trip = back ? model.home : model,
    { legs } = trip;
  const l = legs[i],
    o = request;
  for (const [k, b] of [...$("steps").querySelectorAll("button")].entries())
    b.setAttribute("aria-pressed", k === i);
  if (legs.length) map.show(legs, i);
  else {
    const a = places.get(o.place),
      b = places.get(o.to || engine.sites.get(o.site).place_id);
    const points = [
      [a.x, a.y],
      [b.x, b.y],
    ];
    map.show(
      [
        {
          mode: "gap",
          from: back ? b.name : a.name,
          to: back ? a.name : b.name,
          xy: back ? points.reverse() : points,
        },
      ],
      -1,
    );
  }
  const detail = $("detail");
  if (!l) {
    const rides = legs.filter((x) => x.line),
      sum = (k) => legs.reduce((s, l) => s + (l[k] || 0), 0);
    const foot = legs.filter((x) => !x.line).reduce((s, x) => s + x.seconds, 0);
    detail.innerHTML =
      "<h2>" +
      days[o.day - 1] +
      " · " +
      status[trip.status] +
      "</h2><p><strong>" +
      (trip.seconds === null
        ? esc(trip.reason)
        : distance(sum("metres")) +
          " · " +
          duration(foot) +
          " on foot · " +
          duration(sum("wait")) +
          " waiting and boarding") +
      "</strong></p><p>" +
      (rides.length
        ? rides.map((l) => l.line).join(" → ") +
          " · Choose a leg for check-in, equipment and transfers."
        : esc(trip.seconds === null ? "No complete route is drawn." : trip.reason)) +
      "</p>";
    if (model.canceled.length && o.mode !== "walk")
      detail.append("Suspended in this exercise · " + model.canceled.join(", "));
    if (o.full.length) detail.append(" Full · " + o.full.join(", "));
    return;
  }
  const heading = "<h2>" + esc(l.from) + " → " + esc(l.to) + "</h2>";
  if (!l.line) {
    detail.innerHTML =
      heading +
      "<p><strong>" +
      clock(l.start) +
      " to " +
      clock(l.end) +
      " · " +
      distance(l.metres) +
      "</strong></p><p>" +
      (l.door
        ? "M2 · " +
          l.door +
          " · " +
          status[l.status] +
          " · " +
          (l.unchecked ? "at least " : "") +
          l.steps +
          " steps"
        : "G2 approach · Width, steps and surface remain unverified.") +
      "</p>";
    return;
  }
  detail.innerHTML =
    heading +
    "<p><strong>Ready by " +
    clock(l.cutoff) +
    " · Departs " +
    clock(l.depart) +
    " · Free to transfer " +
    clock(l.end) +
    "</strong></p><p>" +
    l.equipment +
    " · " +
    duration(l.margin) +
    " spare before the cutoff, " +
    duration(l.buffer) +
    " for check-in and boarding. Allow " +
    duration(l.release) +
    " to get off.</p><p>" +
    l.boarding +
    " → " +
    l.alighting +
    " · Help " +
    l.crew +
    ".</p>";
  if (l.missed.length || l.skipped.length)
    detail.append(
      "Missed or skipped · " +
        [...l.missed, ...l.skipped.map((s) => s.trip + " " + s.reason)].join(", ") +
        " ",
    );
  const btn = document.createElement("button");
  btn.id = "sold";
  btn.textContent = "Mark this departure full";
  btn.onclick = () => update({ ...o, full: [...o.full, l.trip] }, true);
  detail.append(btn);
}
$("example").onchange = (e) => {
  const o = examples[e.target.value];
  if (o) {
    e.target.value = "";
    update(o);
  }
};
$("edit").onclick = () => {
  const open = document.querySelector("aside").classList.toggle("open");
  $("edit").textContent = open ? "Show itinerary" : "Change journey";
  $("edit").setAttribute("aria-expanded", open);
};
$("options").onsubmit = (e) => e.preventDefault();
$("options").onchange = (e) => {
  if (e.target.id === "search") return;
  const o = { ...request };
  for (const k of settings)
    o[k] = ["day", ...Object.keys(ranges)].includes(k) ? Number($(k).value) : $(k).value;
  if (!o.departure) {
    $("departure").value = request.departure;
    return;
  }
  if (o.place !== request.place) delete o.door;
  o.proposal = $("proposal").checked;
  o.closed = $("closed").value ? [$("closed").value] : [];
  const target = $("target").value;
  delete o.to;
  delete o.site;
  o[places.has(target) ? "to" : "site"] = target;
  update(o);
};
$("restore").onclick = () => update({ ...request, full: [] });
$("reset").onclick = () => {
  const o = { ...request };
  delete o.door;
  update(o);
};
$("search").oninput = () => {
  const q = $("search").value.toLowerCase().trim(),
    box = $("results");
  box.hidden = false;
  box.replaceChildren();
  for (const row of origin.doors) {
    if (!q || row.slice(1, 3).join(" ").toLowerCase().includes(q)) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = row[2] + " · " + row[1];
      btn.onclick = () => update({ ...request, door: row[1] });
      box.append(btn);
      if (box.childElementCount >= 12) break;
    }
  }
  if (!box.childElementCount) box.textContent = "No match. The previous origin is still selected.";
};
$("search").onkeydown = (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    $("results").firstElementChild?.click();
  }
  if (e.key === "Escape") update(request);
};
$("back").onclick = () => {
  back = true;
  render();
};
$("out").onclick = () => {
  back = false;
  render();
};
$("plus").onclick = () => map.zoom(1.5);
$("minus").onclick = () => map.zoom(1 / 1.5);
$("fit").onclick = () => map.fit();
$("all").onclick = () => focusLeg(-1);
$("save").onclick = () => {
  const a = document.createElement("a");
  const blob = URL.createObjectURL(
    new Blob([JSON.stringify(model, null, 2)], { type: "application/json" }),
  );
  a.href = blob;
  a.download = "R1-" + request.place + "-" + (request.site || request.to) + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(blob), 1500);
};
function report(html) {
  $("report").innerHTML = html;
  document.querySelector("dialog").showModal();
}
$("guide").onclick = () =>
  report(
    "<h1>How to read a journey</h1><p>All routes use G2. Local paths to registered doors use M2. Public services, transfer minutes and equipment are simulated. A stop is a possible pickup point. No route here certifies access or recommends travel.</p><h2>Check the connection</h2><p>Each bus needs four minutes before departure and two after. A ferry needs 30 minutes before and eight after. Wheelchair and stretcher exercises require a boarding team, longer transfers and low-entry buses. Unknown assistance stays uncertain. The landing setting applies at both crossings.</p><p>Rain suspends the seasonal bus. Storm also stops both ferries. A delay adds crossing time. The return starts after the chosen visit, even if the service is closed. Travel ends at midnight. All times are local, shown to the minute.</p><p>Use a leg to mark one departure full. That run becomes unavailable at every stop in the chosen direction. Use the options to restore it.</p><p><a href='REGIONAL-ACCESS.md'>Study guide</a> · <a href='REGIONAL-ACCESS-SOURCES.md'>Country evidence</a> · <a href='calls.csv'>Timetables</a></p>",
  );
$("network").onclick = () => {
  const wx = ["dry", "rain", "storm"];
  const row = (name, a) =>
    "<tr><td>" + esc(name) + "</td>" + a.map((k) => "<td>" + esc(k) + "</td>").join("") + "</tr>";
  report(
    "<h1>Reaching the first ride</h1><p>Depart each settlement stop on Tuesday at 05:30. Find the shortest walk in time to a bus or ferry with a departure still available today. Allow up to eight hours on foot. These are settlement counts, independent of the selected trip.</p><table><thead><tr><th>Walk time</th><th>Dry</th><th>Rain</th><th>Storm</th></tr></thead><tbody>" +
      [
        ["Up to 30 min", (v) => v && v.walk <= 1800],
        ["Over 30 min", (v) => v && v.walk > 1800],
        ["No boarding", (v) => !v],
      ]
        .map(([name, ok]) =>
          row(
            name,
            wx.map((w) => access.filter((p) => ok(p[w])).length),
          ),
        )
        .join("") +
      "</tbody></table><p><a href='access.csv'>All 415 places</a> · <a href='calls.csv'>Departure and arrival times</a> · <a href='stops.csv'>Stop coordinates</a></p><h2>Minutes on foot before the first ride</h2><table><tr><th>Settlement</th><th>Dry</th><th>Rain</th><th>Storm</th></tr>" +
      access
        .slice()
        .sort((a, b) => a.name.localeCompare(b.name))
        .map((p) =>
          row(
            p.name + " · " + p.key,
            wx.map((w) => (p[w] ? Math.round(p[w].walk / 60) : "None")),
          ),
        )
        .join("") +
      "</table>",
  );
};
try {
  update(location.hash ? parse() : examples.pyr);
} catch (e) {
  error(e);
}
