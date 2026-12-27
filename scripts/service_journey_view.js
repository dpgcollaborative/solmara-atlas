"use strict";
function regional(from, to, mode, weather) {
  const net = study.network,
    wet = +(weather !== "dry"),
    adj = new Map();
  const add = (a, b, e, xy) => {
    if (!adj.has(a)) adj.set(a, []);
    adj.get(a).push({ b, e, xy });
  };
  for (const e of net.edges) {
    if (e[mode][wet] === null || (weather === "storm" && e.ferry)) continue;
    add(e.a, e.b, e, e.xy);
    add(e.b, e.a, e, e.xy.slice().reverse());
  }
  const start = net.places[from],
    end = net.places[to],
    dist = new Map([[start, [0, 0, 0]]]),
    prev = new Map(),
    q = new Set([start]);
  const cmp = ([a, b, c], [x, y, z]) => a - x || b - y || c - z;
  while (q.size) {
    let a;
    for (const k of q) if (!a || cmp(dist.get(k), dist.get(a)) < 0) a = k;
    if (a === end) break;
    q.delete(a);
    const [t, m, w] = dist.get(a);
    for (const v of adj.get(a) || []) {
      const { e, b } = v,
        score = [t + e[mode][wet], m + e.m, w + e.wait[wet]];
      if (dist.has(b) && cmp(score, dist.get(b)) >= 0) continue;
      prev.set(b, { ...v, a });
      dist.set(b, score);
      q.add(b);
    }
  }
  if (!dist.has(end)) return null;
  const legs = [];
  for (let here = end; here !== start; here = prev.get(here).a) legs.push(prev.get(here));
  legs.reverse();
  const [time, length, wait] = dist.get(end);
  return {
    time,
    length,
    wait,
    status: 2,
    coords: legs.flatMap((l) => l.xy),
    ferries: legs.map((l) => l.e.ferry).filter(Boolean),
    parts: legs.map(({ e }) => [
      e.ferry ? "Ferry" : mode === "mixed" && e.vehicle[wet] ? "Drive" : "Walk",
      e.name || e.class,
      e[mode][wet],
      e.id,
    ]),
  };
}
function mins(s) {
  const [h, m] = s.split(":").map(Number);
  return h * 60 + m;
}
function session(site, day, departure, time) {
  if (time === null) return null;
  const arrival = departure + time / 60,
    weekday = ((day - 1 + Math.floor(arrival / 1440)) % 7) + 1,
    at = arrival % 1440;
  return {
    weekday,
    at,
    early: site.special_hours === "early_ferry_days" && at < mins(site.opens),
    available:
      !!site.days &&
      site.days.includes(String(weekday)) &&
      at >= mins(site.opens) &&
      at < mins(site.closes),
    days: Math.floor(arrival / 1440),
  };
}
// Interface
const $ = (id) => document.getElementById(id),
  el = document.querySelector("canvas"),
  map = journeyMap(el);
const places = new Map(study.places.map((p) => [p.key, p])),
  sites = new Map(study.sites.map((s) => [s.site_id, s]));
const name = (k) => places.get(k).name;
const labels = ["Unassisted", "Needs help", "Unknown", "Blocked", "No connection"],
  states = ["accessible", "assistance", "unknown", "blocked", "disconnected"];
const esc = (t) =>
  String(t).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const duration = (t) =>
  t == null
    ? "No time"
    : t >= 3600
      ? Math.floor(t / 3600) + " h " + String(Math.floor(t / 60) % 60).padStart(2, "0") + " m"
      : t < 60
        ? Math.round(t) + " sec"
        : (t / 60).toFixed(1) + " min";
const distance = (m) => (m >= 1000 ? (m / 1000).toFixed(2) + " km" : Math.round(m) + " m");
const count = (n) => Number(n).toLocaleString("en-US");
const days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const options = (id, rows) => $(id).replaceChildren(...rows.map(([k, l]) => new Option(l, k)));
options(
  "place",
  study.places
    .slice()
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((p) => [p.key, p.name + " · " + p.key]),
);
options(
  "profile",
  Object.entries(rules.profiles).map(([k, r]) => [k, r.label]),
);
options(
  "day",
  days.map((d, i) => [i + 1, d]),
);
const examples = {
  market: ["ST-0516", "D-0516-10584", "MK-001", "chair"],
  payment: ["ST-0516", "D-0516-10584", "AT-002", "chair"],
  island: ["ST-0739", "D-0739-16145", "HC-001", "walk"],
  hall: ["ST-0271", "", "SC-006", "walk", "rain"],
  camp: ["ST-0904", "D-0904-100702", "SITE-ST-0904", "walk", "rain"],
};
let d,
  door,
  site,
  back = false,
  phase = 1,
  plans,
  selected = 0,
  serial = 0;
const cache = new Map();
globalThis.receive = async (text) => {
  const script = document.currentScript;
  try {
    const stream = new Blob([Uint8Array.from(atob(text), (x) => x.charCodeAt(0))])
      .stream()
      .pipeThrough(new DecompressionStream("gzip"));
    const data = await new Response(stream).json();
    if (data.key !== script.dataset.key) throw Error("Settlement mismatch");
    data.graph = new Graph(data);
    await Promise.all(
      [
        ["tile", "relief"],
        ["contextTile", "context"],
      ].map(async ([k, f]) => {
        const im = new Image();
        im.src = "data:image/png;base64," + data[f][4];
        await im.decode();
        data[k] = im;
      }),
    );
    script.ok(data);
  } catch (e) {
    script.bad(e);
  }
};
function read(k) {
  if (!cache.has(k)) {
    const script = document.createElement("script");
    const pending = new Promise((ok, bad) => {
      script.ok = ok;
      script.bad = bad;
      script.dataset.key = k;
      script.onerror = () => bad(Error("Missing place file " + k));
      script.src = "places/" + k + ".js";
      document.body.append(script);
    });
    cache.set(
      k,
      pending
        .finally(() => script.remove())
        .catch((e) => {
          cache.delete(k);
          throw e;
        }),
    );
  }
  const value = cache.get(k);
  cache.delete(k);
  cache.set(k, value);
  while (cache.size > 3) cache.delete(cache.keys().next().value);
  return value;
}
function list(want, keepHost = false) {
  const cat = $("category").value,
    extra = $("source").value === "extra",
    key = $("place").value;
  const rows = study.sites
    .filter((s) => s.category === cat && (s.source !== "authored") === extra)
    .sort(
      (a, b) =>
        (b.place_id === key) - (a.place_id === key) ||
        name(a.place_id).localeCompare(name(b.place_id)) ||
        a.name.localeCompare(b.name),
    );
  const filter = extra && cat === "payment";
  $("hostField").hidden = !filter;
  if (filter && !keepHost) {
    const hosts = [...new Set(rows.map((r) => r.place_id))];
    options(
      "host",
      hosts.map((k) => [k, name(k) + " · " + k]),
    );
    if (want && hosts.includes(sites.get(want)?.place_id))
      $("host").value = sites.get(want).place_id;
  }
  options(
    "site",
    rows
      .filter((s) => !filter || s.place_id === $("host").value)
      .map((s) => [s.site_id, name(s.place_id) + " · " + s.name + " · " + s.site_id]),
  );
  if (rows.some((s) => s.site_id === want)) $("site").value = want;
}
function invalid() {
  document.querySelector("main aside").inert = true;
  document.querySelector("footer").inert = true;
  $("intro").inert = true;
  $("busy").hidden = false;
  $("busy").textContent =
    "This saved journey is unavailable. Check the door, service and travel settings.";
  const btn = document.createElement("button");
  btn.id = "reset";
  btn.textContent = "Open the market example";
  btn.onclick = () => example(examples.market);
  $("busy").append(btn);
}
function example([
  k,
  id,
  service,
  p = "walk",
  w = "dry",
  mode = "mixed",
  layout = "1",
  reverse = "0",
  day = "2",
  clock = "09:00",
]) {
  const s = sites.get(service);
  $("place").value = k;
  $("category").value = s.category;
  $("source").value = s.source === "authored" ? "authored" : "extra";
  list(service);
  for (const [key, value] of Object.entries({ profile: p, weather: w, mode, day, clock }))
    $(key).value = value;
  phase = +layout;
  back = reverse === "1";
  selected = -1;
  update(id);
}
function compute(last, layout) {
  const p = $("profile").value,
    w = $("weather").value,
    mode = $("mode").value,
    legs = [];
  function local(data, a, b, start, end, title) {
    if (back) {
      [a, b] = [b, a];
      [start, end] = [end, start];
    }
    const path = data.graph.plan(a, b, p, w, layout);
    const coords = path.parts.length
      ? [data.nodes[a], ...path.parts.map((e) => data.nodes[e.b])].map((x) => x.slice(0, 2))
      : [];
    legs.push({
      ...path,
      title,
      local: data,
      coords,
      start: { xy: data.nodes[a], label: start },
      end: { xy: data.nodes[b], label: end },
    });
  }
  const dest = site.approach ? "Site path" : site.door_id ? "Entrance" : "Stop only";
  if (d === last) local(d, door[0], site.node, "Origin", dest, "Direct walk");
  else {
    local(d, door[0], d.stop, "Origin", "Stop", d.name);
    const [a, b] = back ? [last, d] : [d, last],
      r = regional(a.key, b.key, mode, w);
    legs.push({
      ...(r || { status: 4, time: null, coords: [] }),
      title: "Between stops",
      start: { xy: a.nodes[a.stop], label: a.name },
      end: { xy: b.nodes[b.stop], label: b.name },
    });
    if (site.door_id || site.approach) local(last, last.stop, site.node, "Stop", dest, last.name);
  }
  if (site.approach) {
    const coords = back ? site.approach.slice().reverse() : site.approach;
    legs.push({
      local: last,
      title: "Site path",
      coords,
      length: site.approach_m,
      status: 2,
      time: null,
      start: { xy: coords[0], label: back ? "Shelter" : "Junction" },
      end: { xy: coords.at(-1), label: back ? "Junction" : "Shelter" },
    });
  }
  if (back) legs.reverse();
  const status = Math.max(site.door_id ? 0 : 2, ...legs.map((r) => r.status));
  const time = status >= 3 || !site.door_id ? null : legs.reduce((t, l) => t + l.time, 0);
  return { status, time, legs };
}
async function update(id) {
  const n = ++serial;
  document.body.dataset.ready = "";
  $("busy").hidden = false;
  document.querySelector("main aside").inert = true;
  document.querySelector("footer").inert = true;
  $("intro").inert = true;
  $("busy").textContent = "Tracing the journey…";
  try {
    const target = sites.get($("site").value),
      k = $("place").value;
    const [first, last] = await Promise.all([read(k), read(target.place_id)]);
    if (n !== serial) return;
    if (id && !first.doors.some((x) => x[1] === id)) return invalid();
    d = first;
    site = target;
    door =
      d.doors.find((x) => x[1] === (id || door?.[1])) || d.doors.find((x) => x[1] === d.example);
    $("door").value = door[2];
    $("home").textContent =
      door[1] + " · " + count(door[3]) + (door[3] === 1 ? " resident" : " residents");
    $("info").textContent =
      site.site_id +
      " · " +
      (site.door_id || (site.approach ? "Temporary site" : "Stop only")) +
      " · " +
      site.note;
    $("modeField").hidden = d === last;
    $("kicker").textContent =
      back && d === last
        ? d.name + " · Return"
        : back
          ? last.name + " to " + d.name
          : d.name + (d === last ? " · Direct" : " to " + last.name);
    $("title").textContent = site.name;
    $("reverse").setAttribute("aria-pressed", back);
    plans = [compute(last, 0), compute(last, 1)];
    if (selected < 0 || selected >= plans[phase].legs.length)
      selected = plans[phase].legs.findIndex((l) => !l.local);
    if (selected < 0) selected = 0;
    render();
    document.querySelector("main aside").inert = false;
    document.querySelector("footer").inert = false;
    $("intro").inert = false;
    $("busy").hidden = true;
    document.body.dataset.ready = site.site_id;
  } catch (e) {
    if (n !== serial) return;
    invalid();
    $("busy").firstChild.textContent = "Could not load this journey. " + e.message;
    console.error(e);
  }
}
function render() {
  plans.forEach(({ status, time }, i) => {
    const b = $(i ? "proposal" : "baseline");
    b.dataset.status = states[status];
    b.setAttribute("aria-pressed", phase === i);
    b.innerHTML =
      (i ? "Proposal" : "Today") + "<strong>" + duration(time) + "</strong>" + labels[status];
  });
  const { legs, status, time } = plans[phase];
  $("legs").replaceChildren(
    ...legs.map((leg, i) => {
      const b = document.createElement("button");
      b.innerHTML =
        "<b>" +
        (i + 1) +
        " · " +
        esc(leg.title) +
        "</b>" +
        (leg.length != null ? distance(leg.length) + " · " : "") +
        (leg.status >= 3 ? labels[leg.status] : duration(leg.time) + " · " + labels[leg.status]);
      b.setAttribute("aria-pressed", i === selected);
      b.onclick = () => {
        selected = i;
        render();
      };
      return b;
    }),
  );
  const leg = legs[selected];
  map.show({
    ...leg,
    local: leg.local || null,
    network: study.network,
    land: study.land,
    phase,
    unknown: leg.status === 2,
    blocked: leg.status >= 3,
  });
  const issue = leg.local && leg.parts?.find((p) => p.status === leg.status && p.status);
  $("condition").textContent =
    labels[leg.status] +
    (leg.ferries?.length ? " · " + leg.ferries.join(", ") + " ferry" : "") +
    (issue ? " · " + rules.reasons[issue.reason] : "") +
    (leg.parts && leg.local ? " · " + (leg.unchecked ? "≥ " : "") + leg.steps + " steps" : "");
  const timeOfDay = $("clock").value;
  const when = timeOfDay && session(site, +$("day").value, mins(timeOfDay), time);
  const eta = when
    ? days[when.weekday - 1] +
      " " +
      String(Math.floor(when.at / 60)).padStart(2, "0") +
      ":" +
      String(Math.floor(when.at % 60)).padStart(2, "0")
    : "";
  $("arrival").textContent =
    status === 4
      ? "No regional link under these conditions. Check ferry availability."
      : status === 3
        ? "No end-to-end trip. A blocked trace only illustrates the barrier."
        : !site.door_id
          ? site.approach
            ? "The site path has no verified access or travel time."
            : "Last mile missing. The map ends at a settlement stop."
          : (status === 2 ? "Indicative only. " : "") +
            (when
              ? (back ? "Return " : "Arrival ") +
                eta +
                (back
                  ? ""
                  : site.category === "shelter"
                    ? " · Activation unknown"
                    : when.early
                      ? " · Early ferry opening unconfirmed"
                      : when.available
                        ? " · Within assumed hours"
                        : " · Outside assumed hours")
              : "Enter a departure time.") +
            (legs.length > 1 ? " · Regional access unverified." : "");
  if (time >= 8 * 3600) $("arrival").textContent += " · Continuous travel, no overnight rest.";
  if (timeOfDay)
    history.replaceState(
      null,
      "",
      "#" +
        [
          d.key,
          door[1],
          site.site_id,
          $("profile").value,
          $("weather").value,
          $("mode").value,
          phase,
          +back,
          $("day").value,
          timeOfDay,
        ].join("/"),
    );
}
const dialog = document.querySelector("dialog");
function report(title, body) {
  $("report").innerHTML = "<h3>" + esc(title) + "</h3>" + body;
  dialog.showModal();
  dialog.scrollTop = 0;
}
$("details").onclick = () => {
  const rows = plans[phase].legs
    .map((leg) => {
      let text = "<h2>" + esc(leg.title) + " · " + labels[leg.status] + "</h2>";
      if (!leg.local) {
        if (!leg.parts) return text + "<p>No link for this mode and weather.</p>";
        return (
          text +
          "<p>Regional times use G2 assumptions. " +
          duration(leg.wait) +
          " of waiting included. Boarding, assistance and transfers require checking.</p><table>" +
          leg.parts
            .map(
              ([mode, n, t, id]) =>
                "<tr><td>" +
                esc(mode + " · " + n) +
                "</td><td>" +
                esc(id) +
                "</td><td>" +
                duration(t) +
                "</td></tr>",
            )
            .join("") +
          "</table><br>"
        );
      }
      if (!leg.parts)
        return (
          text +
          "<p>Temporary path · " +
          distance(leg.length) +
          ". H3 exercise with " +
          site.initial +
          " initial pads and " +
          site.recovery +
          " recovery pads. Dates and facilities differ. No households assigned.</p>"
        );
      const issues = new Map();
      for (const p of leg.parts) if (p.status && !issues.has(p.reason)) issues.set(p.reason, p);
      return (
        text +
        "<p>" +
        leg.parts.length +
        " links · " +
        (leg.unchecked ? "at least " : "") +
        leg.steps +
        " known steps · " +
        (leg.gain == null
          ? "height data incomplete"
          : "up " + leg.gain.toFixed(1) + " m, down " + leg.loss.toFixed(1) + " m") +
        "</p>" +
        (issues.size
          ? "<table><tr><th>First occurrence</th><th>Effect</th><th>M2 link</th></tr>" +
            Array.from(issues.values())
              .map(
                (p) =>
                  "<tr><td>" +
                  esc(rules.reasons[p.reason]) +
                  "</td><td>" +
                  labels[p.status] +
                  "</td><td>" +
                  esc(leg.local.key + "/E" + p.index) +
                  "</td></tr>",
              )
              .join("") +
            "</table><br>"
          : "")
      );
    })
    .join("");
  report(
    site.name,
    "<p>" +
      esc(site.site_id + " · " + site.note) +
      "</p><p>" +
      esc(
        site.category === "shelter"
          ? "An exercise only. No operational safety or availability assessment."
          : (site.services || "") +
              " " +
              (site.days
                ? "Illustrative hours " +
                  [...site.days].map((n) => days[n - 1].slice(0, 3)).join(", ") +
                  " · " +
                  site.opens +
                  " to " +
                  site.closes +
                  ". " +
                  (site.access || "")
                : ""),
      ) +
      "</p>" +
      rows +
      "<p>Times exclude queues and arranging help. The regional leg uses settlement stops and may retrace part of a local walk. Route availability does not establish service availability.</p>",
  );
};
$("coverage").onclick = () => {
  const chosen = reach.filter(
    (r) =>
      r.profile === $("profile").value &&
      r.weather === $("weather").value &&
      r.mode === $("mode").value &&
      +r.proposal === phase,
  );
  report(
    "Who can reach the entrance?",
    "<p>" +
      esc(
        [
          rules.profiles[$("profile").value].label,
          $("weather").value,
          $("mode").value,
          phase ? "Proposal" : "Today",
        ].join(" · "),
      ) +
      ". Outbound journeys to each G2 destination, irrespective of hours.</p><table><tr><th>Destination</th><th>Local ≤30 min</th><th>Local ≤60 min</th><th>Blocked</th><th>Unknown</th><th>No link</th></tr>" +
      chosen
        .map(
          (r) =>
            "<tr><td>" +
            esc(sites.get(r.site_id).name) +
            "</td>" +
            ["local_resolved_30min", "local_resolved_60min", "blocked", "unknown", "disconnected"]
              .map((k) => "<td>" + count(r[k]) + "</td>")
              .join("") +
            "</tr>",
        )
        .join("") +
      "</table><p>Each row tests all 1,318,200 residents against one entrance. Local time columns include assisted trips and overlap. The final three columns cover the whole country. A regional transfer always leaves access unverified. Results exclude temporary and proposed sites. Do not add rows.</p>",
  );
};
$("guide").onclick = () =>
  report(
    "Service journeys · J1",
    "<p>Choose a door and a service. Select a leg under the map to see its route. Green means a resolved route, including journeys needing help. Purple indicates uncertainty. A red dashed line is a diagnostic trace. Separate pins mean no connection.</p><p>Today and Proposal use M2 layouts. When crossing settlements, each end uses M2 and the connection uses the G2 travel times and assumed waits. Storm applies rainy land costs and cancels both ferries. The travel profile applies only to the local legs.</p><p>G2 named services have registered entrances. Scenarios add possible I1 hosts, settlement proxies and temporary H3 shelters. A session is an illustrative opening window at arrival. No service, boarding, payment, bed or safe passage is assured.</p><p>See <a href='SERVICE-JOURNEYS.md'>the guide</a> or download <a href='national.csv'>national comparisons</a>.</p>",
  );
$("door").oninput = () => {
  const q = $("door").value.trim().toLowerCase();
  const found = d.doors.filter((r) => (r[1] + " " + r[2]).toLowerCase().includes(q)).slice(0, 32);
  $("matches").replaceChildren(
    ...found.map((r) => {
      const b = document.createElement("button");
      b.textContent = r[2] + " · " + r[1];
      b.onclick = () => {
        $("matches").hidden = true;
        selected = 0;
        update(r[1]);
      };
      return b;
    }),
  );
  if (!found.length) $("matches").textContent = "No matching door";
  $("matches").hidden = false;
};
$("door").onkeydown = (e) => {
  if (e.key === "Enter" && !$("matches").hidden) {
    e.preventDefault();
    $("matches").firstElementChild?.click();
  }
  if (e.key === "Escape") {
    $("matches").hidden = true;
    $("door").value = door[2];
  }
};
document.addEventListener("click", (e) => {
  if (e.target !== $("door") && !$("matches").contains(e.target)) {
    $("matches").hidden = true;
    if (door) $("door").value = door[2];
  }
});
for (const key of [
  "place",
  "host",
  "category",
  "source",
  "site",
  "profile",
  "weather",
  "mode",
  "day",
  "clock",
]) {
  $(key).onchange = () => {
    if (key === "host") list(null, true);
    if (key === "place") list($("site").value);
    if (key === "category" || key === "source") list();
    if (["place", "host", "category", "source", "site"].includes(key)) selected = -1;
    update();
  };
}
$("example").onchange = () => {
  const s = examples[$("example").value];
  if (s) {
    example(s);
    $("example").value = "";
  }
};
$("reverse").onclick = () => {
  back = !back;
  selected = plans[phase].legs.length - 1 - selected;
  update();
};
$("baseline").onclick = () => {
  phase = 0;
  render();
};
$("proposal").onclick = () => {
  phase = 1;
  render();
};
$("plus").onclick = () => map.zoom(1.45);
$("minus").onclick = () => map.zoom(1 / 1.45);
$("fit").onclick = () => map.fit();
const saved = location.hash.slice(1).split("/");
if (!location.hash) example(examples.market);
else if (
  saved.length === 10 &&
  saved[1] &&
  places.has(saved[0]) &&
  sites.has(saved[2]) &&
  Object.hasOwn(rules.profiles, saved[3]) &&
  ["dry", "rain", "storm"].includes(saved[4]) &&
  ["mixed", "walk"].includes(saved[5]) &&
  /^[01]$/.test(saved[6]) &&
  /^[01]$/.test(saved[7]) &&
  /^[1-7]$/.test(saved[8]) &&
  /^([01][0-9]|2[0-3]):[0-5][0-9]$/.test(saved[9])
)
  example(saved);
else invalid();
