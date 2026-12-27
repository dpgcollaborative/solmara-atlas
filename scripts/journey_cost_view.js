"use strict";
const $ = (k) => document.getElementById(k),
  opts = (k, pairs) => $(k).replaceChildren(...pairs.map(([id, label]) => new Option(label, id)));
const engine = regionalEngine(study, timetable, rules),
  map = regionalMap(document.querySelector("canvas"), study),
  places = new Map(study.places.map((p) => [p.key, p]));
const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const money = (v) => (v == null ? "Unknown" : v.toLocaleString("en-US"));
const esc = (v) =>
  String(v).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const row = (k, v, cls = "") =>
  '<div class="row ' + cls + '"><span>' + k + "</span><b>" + money(v) + "</b></div>";
const prettyTime = (s) =>
  Math.floor(Math.round(s / 60) / 60) + " h " + (Math.round(s / 60) % 60) + " min";
const clock = engine.clock,
  short = (o, offset) => days[(o.day - 1 + offset) % 7];
const family = () => economy.homes.find((h) => h.id === $("family").value);
const groups = {
  budget: { opening: "Opening funds", income: "Income", spending: "Expenses" },
  initial: { cash: "Cash available", wage: "Lost per shift" },
  extras: {
    helperWage: "Helper’s shift",
    care: "Care per day",
    room: "Room per night",
    meal: "Meal per person",
    fee: "Fee per visit",
  },
  rates: {
    bus: "First bus stage",
    stage: "Extra stage",
    pyr: "Pyr ferry",
    shortFerry: "Nor ferry",
  },
};
for (const [k, fields] of Object.entries(groups))
  for (const [id, label] of Object.entries(fields)) {
    const l = document.createElement("label");
    l.innerHTML = label + '<input id="' + id + '" type="number" min="0" max="10000000" required>';
    $(k).append(l);
  }
const amounts = Object.keys({ ...groups.initial, ...groups.extras, ...groups.rates });
opts("family", [
  ["example", "Comparison budget"],
  ...economy.homes.map((h) => [h.id, h.name + " · " + places.get(h.place).name]),
]);
opts(
  "place",
  [...places.values()]
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((p) => [p.key, p.name + " · " + p.key]),
);
opts(
  "site",
  [...engine.sites].map(([id, s]) => [id, s.name + " · " + id]),
);
opts(
  "profile",
  Object.entries(rules.profiles).map(([id, p]) => [id, p.label]),
);
opts(
  "day",
  days.map((d, i) => [i + 1, d]),
);
opts("closed", [["", "None"], ...timetable.lines.map((l) => [l.id, l.id])]);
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
        script.src = "r1/places/" + key + ".js";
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

let current,
  serial = 0;
function setup(input, key) {
  const { route: r, prices: p } = input;
  $("family").value = input.household || "example";
  const b = family() || economy.budget;
  for (const id of Object.keys(groups.budget)) $(id).value = b[id];
  for (const [k, v] of Object.entries({ ...journeyPrices(b.cash), ...p })) {
    if (k === "companion") $(k).checked = v;
    else $(k).value = v;
  }
  for (const [k, v] of Object.entries({
    place: r.place,
    site: r.site,
    departure: "05:30",
    day: 2,
    profile: "walk",
    weather: "dry",
    visit: 30,
    door: "",
    minNights: 0,
    mode: "public",
    ...r,
  }))
    $(k).value = v;
  $("closed").value = r.closed?.[0] || "";
  update(key);
}
function read() {
  const b = family(),
    bank = b?.id === "HH-0000003" && $("site").value === "BK-006";
  $("budget").hidden = !!b;
  $("door").disabled = $("place").disabled = !!b;
  $("paylabel").hidden = !bank;
  if (!bank) $("collection").value = "none";
  $("helperWage").parentElement.hidden = !$("companion").checked;
  $("closed").disabled = $("collection").value === "canceled";
  if ($("closed").disabled) $("closed").value = "FR-02";
  for (const e of document.querySelectorAll("aside input"))
    if (!e.closest("[hidden]") && !e.checkValidity())
      throw Error(
        "Enter whole, non-negative amounts, a departure time and a visit of 1 to 1,440 minutes",
      );
  const route = { closed: $("closed").value ? [$("closed").value] : [] };
  for (const k of ["place", "site", "departure", "mode", "profile", "weather"])
    route[k] = $(k).value;
  if ($("door").value.trim()) route.door = $("door").value.trim();
  for (const k of ["day", "visit", "minNights"]) route[k] = +$(k).value;
  const prices = { companion: $("companion").checked };
  for (const k of amounts) prices[k] = +$(k).value;
  for (const k of ["work", "support", "collection"]) prices[k] = $(k).value;
  if (b) return { household: b.id, route, prices };
  const budget = { cash: prices.cash };
  for (const k of Object.keys(groups.budget)) budget[k] = +$(k).value;
  return { route, prices, budget };
}
async function update(key = "custom") {
  const token = ++serial;
  document.body.dataset.ready = "";
  $("example").value = key;
  $("busy").hidden = false;
  $("error").hidden = true;
  current = null;
  try {
    const input = read(),
      r = input.route,
      dest = engine.sites.get(r.site).place_id;
    const data = {};
    await Promise.all(
      [...new Set([dest, ...(r.door ? [r.place] : [])])].map(async (k) => {
        data[k] = await load(k);
      }),
    );
    if (token !== serial) return;
    const t = journeyCostTime(engine, study, data, r),
      b = family() || { ...economy.budget, ...input.budget },
      c = costJourney(t, b, input.prices);
    current = { input, t, b, c };
    $("kicker").textContent =
      places.get(r.place).name + " to " + places.get(dest).name + " · " + r.weather;
    $("title").textContent = engine.sites.get(r.site).name;
    $("out").innerHTML =
      short(r, 0) +
      " · Leave " +
      r.departure +
      "<strong>" +
      (t.out.arrival === null ? "No journey" : "Arrive " + clock(t.out.arrival)) +
      "</strong>";
    $("home").disabled = !t.home;
    $("home").innerHTML = t.home
      ? short(r, t.nights) +
        " · Leave " +
        clock(t.home.start) +
        "<strong>Home " +
        clock(t.home.arrival) +
        "</strong>"
      : "Return<strong>Unconfirmed</strong>";
    const { minNights, ...original } = r;
    if (!original.closed.length) delete original.closed;
    $("original").href = "r1/index.html#" + new URLSearchParams(original);
    $("account").innerHTML = account(t, b, c);
    if ($("options")) $("options").onclick = compareSupport;
    direction(false);
    for (const id of ["account", "save", "story", "legs", "out", "home"]) $(id).hidden = false;
    document.querySelector("main").style.visibility = "visible";
    history.replaceState(null, "", "#" + (Object.hasOwn(economy.examples, key) ? key : "edited"));
    document.body.dataset.ready = key;
  } catch (e) {
    if (token !== serial) return;
    $("error").textContent = e.message + ". Change the input or choose an example.";
    $("error").hidden = false;
    for (const id of ["account", "save"]) $(id).hidden = true;
    document.querySelector("main").style.visibility = "hidden";
    document.body.dataset.ready = "error";
  } finally {
    if (token === serial) $("busy").hidden = true;
  }
}
document.querySelector("aside").onchange = (e) => {
  const k = e.target.id;
  if (k === "family") {
    const b = family() || economy.budget;
    $("cash").value = b.cash;
    if (b.place) $("place").value = b.place;
    $("door").value = b.door || "";
    $("collection").value = b.id === "HH-0000003" && $("site").value === "BK-006" ? "both" : "none";
  }
  if (k === "place") $("door").value = "";
  if ((k === "collection" || k === "family" || k === "site") && $("closed").disabled)
    $("closed").value = "";
  update();
};
$("example").onchange = () => setup(economy.examples[$("example").value], $("example").value);
$("edit").onclick = () =>
  $("edit").setAttribute("aria-expanded", document.querySelector("aside").classList.toggle("open"));
$("plus").onclick = () => map.zoom(1.6);
$("minus").onclick = () => map.zoom(1 / 1.6);
$("fit").onclick = () => map.show(current?.shown || []);
$("out").onclick = () => direction(false);
$("home").onclick = () => direction(true);
$("save").onclick = () => {
  const { input, t, b, c } = current;
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(
      [
        JSON.stringify(
          {
            edition: economy.edition,
            parents: economy.parents,
            input,
            timing: t,
            budget: b,
            cost: c,
          },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    ),
  );
  a.download = "K1-" + t.options.place + "-" + t.options.site + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};

function account(t, b, c) {
  const p = c.prices,
    complete = c.total !== null,
    group = b.name || "Comparison household";
  const negative = c.balance < 0 ? " negative" : "";
  const result =
    "<h2>January · " +
    group +
    '</h2><div class="big' +
    negative +
    '">' +
    money(c.balance) +
    " <span>XSL</span></div><small>" +
    (c.balance == null
      ? "No complete estimate"
      : c.balance < 0
        ? "Projected shortfall"
        : "Projected closing funds") +
    "</small>";
  if (!complete)
    return (
      result +
      '<div id="summary" class="warn">' +
      (p.collection === "canceled"
        ? "No bank trip this month. The family saves 360 in fares and misses 3,400 in payments. Other expenses still total 2,860."
        : esc(t.reason)) +
      "</div>" +
      row("Outward fare before support", c.outward) +
      row("Complete trip cost", null) +
      '<p class="fine">A missing return or closed service has no complete price. Check the weather, service window and last departure.</p>'
    );
  const cash =
    '<div class="cash ' +
    (c.gap ? "risk" : "") +
    '"><h2>Cash needed to start</h2><div class="big">' +
    money(c.need) +
    " <span>XSL</span></div><small>" +
    (c.gap
      ? money(c.gap) + " more needed to cover the trip."
      : "Within the " + money(p.cash) + " available for travel.") +
    "</small>" +
    row("Reserve if payments are late", c.reserve) +
    "</div>";
  const parts = [
    ["Tickets after support", c.fares - c.relief, "#175f94"],
    ["Extra meals", c.food, "#d78e23"],
    ["Shared lodging", c.lodging, "#237b6e"],
    ["Replacement care", c.care, "#854274"],
    ["Visit fees", c.fees, "#717149"],
    ["Lost earnings", c.lost, "#b24a2d"],
  ];
  let breakdown =
    "<h2>" +
    (c.repeats === 2 ? "Two return trips" : "Return trip") +
    " · XSL</h2><div class='bar'>" +
    parts
      .map(([, v, color]) => '<div style="flex:' + v + ";background:" + color + '"></div>')
      .join("") +
    "</div>";
  for (const [k, v, color] of parts)
    if (v || k !== "Replacement care")
      breakdown += row('<i class="swatch" style="background:' + color + '"></i>' + k, v);
  breakdown +=
    row("Total cost", c.total, "rule") +
    "<small>" +
    money(c.net) +
    " in net expenses" +
    (c.share === null
      ? ""
      : ". Total cost equals " + (100 * c.share).toFixed(1) + "% of planned monthly income") +
    ".</small>";
  if (c.relief)
    breakdown += row(p.support === "voucher" ? "Fare waived" : "Refund after return", c.relief);
  const budget =
    row("Opening funds", b.opening) +
    row("Planned income", b.income) +
    row("Planned spending", b.spending) +
    row("Original balance", c.base, "rule") +
    (p.collection !== "none"
      ? row("Restore budgeted fare", b.transport) + row("Missing payments", c.received - b.income)
      : "") +
    row("Less journey cost", -c.total) +
    row("Closing funds", c.balance, "rule");
  const report = "<details><summary>How January balances</summary>" + budget + "</details>";
  const ledger = c.events
    .map(
      (e) =>
        "<tr><td>" +
        (e.at >= 604800 ? "Week 2 · " : "") +
        short(t.options, Math.floor(e.at / 86400)) +
        " " +
        clock(e.at % 86400) +
        "<small>" +
        esc(e.label) +
        "</small></td><td>" +
        money(-e.amount) +
        "</td><td>" +
        money(e.remaining) +
        "</td></tr>",
    )
    .join("");
  return (
    cash +
    breakdown +
    '<button id="options">Compare ways to help</button>' +
    '<div class="fine">' +
    result +
    "</div>" +
    report +
    "<details open><summary>Travel cash by time</summary><table><thead><tr><th>Event</th><th>Change</th><th>Left</th></tr></thead><tbody>" +
    ledger +
    '</tbody></table><small>Assumes no other spending between events. Earnings affect January separately.</small></details><p class="fine">' +
    (p.collection === "none"
      ? "Additional cost against the selected budget."
      : "This plan replaces the 360 already budgeted. A collection is a scenario assumption.") +
    " " +
    (c.shifts
      ? c.shifts +
        (c.shifts === 1 ? " weekday shift" : " weekday shifts") +
        " per traveller, " +
        prettyTime(c.workSeconds) +
        " during working hours."
      : "No weekday shift overlap.") +
    " No eligibility or affordability threshold applies.</p>"
  );
}
function compareSupport() {
  const { t, b, c } = current;
  const cases = [
    ["As selected", {}],
    ["Full fare", { support: "none" }],
    ["Refund at home", { support: "refund" }],
    ["Fare waiver", { support: "voucher" }],
    ["Hosted stay", { room: 0 }],
    ["Paid leave", { wage: 0, helperWage: 0 }],
    ["All three", { support: "voucher", room: 0, wage: 0, helperWage: 0 }],
  ];
  const rows = cases
    .map(([name, changes]) => {
      const v = costJourney(t, b, { ...c.prices, ...changes });
      return (
        "<tr><td>" +
        name +
        "</td><td>" +
        money(v.need) +
        "</td><td>" +
        money(v.gap) +
        "</td><td>" +
        money(v.total) +
        "</td><td>" +
        money(v.balance) +
        "</td></tr>"
      );
    })
    .join("");
  dialog(
    "<h1>Which costs can wait?</h1><p>Same journey, with " +
      money(c.prices.cash) +
      " stelo available before departure. The gap is the extra cash needed along the way. Total includes lost earnings.</p><table><tr><th>Scenario</th><th>Start</th><th>Gap</th><th>Total</th><th>January end</th></tr>" +
      rows +
      "</table><p>Each row changes only the named assumption. A refund comes after returning home. Fare support covers one traveller. Paid leave protects both travellers’ earnings. The last row combines a waiver, hosted stay and paid leave.</p><small>Illustrative choices. Availability and eligibility are unknown.</small>",
  );
}
function direction(back) {
  const { t, c } = current,
    o = t.options,
    l = back ? t.home : t.out;
  $("out").setAttribute("aria-pressed", !back);
  $("home").setAttribute("aria-pressed", back);
  const a = places.get(o.place),
    b = places.get(engine.sites.get(o.site).place_id);
  const legs = l.legs.length
    ? l.legs
    : [
        {
          mode: "gap",
          from: a.name,
          to: b.name,
          xy: [
            [a.x, a.y],
            [b.x, b.y],
          ],
        },
      ];
  current.shown = legs;
  map.show(legs);
  const visit = t.visit;
  const reason =
    t.status === "complete"
      ? (t.nights
          ? t.nights +
            " night" +
            (t.nights === 1 ? "" : "s") +
            " away · " +
            t.requiredNights +
            " required"
          : "Same-day return") +
        " · " +
        prettyTime(t.seconds) +
        (c.repeats === 2 ? " each week" : "")
      : esc(t.reason);
  let note = visit
    ? "Visit " +
      short(o, visit.offset) +
      " " +
      clock(visit.start) +
      " to " +
      clock(visit.end) +
      ". "
    : "";
  if (t.nights) note += c.prices.room ? "Room at destination. " : "Hosted stay assumed. ";
  if (c.repeats === 2) note += "The first visit fails. Repeat seven days later. ";
  if (t.out.arrival === null) note = "Endpoints only. " + esc(t.out.reason);
  $("story").innerHTML =
    "<strong>" +
    reason +
    "</strong><p>" +
    note +
    '<span class="badge">' +
    (l.status === "accessible"
      ? "Modelled unassisted"
      : l.status === "assistance"
        ? "Assistance needed"
        : l.arrival === null
          ? "Unavailable"
          : "Access unverified") +
    "</span></p>";
  $("legs").replaceChildren(
    ...l.legs.map((x, i) => {
      const button = document.createElement("button");
      button.textContent = x.line
        ? x.line + " · " + clock(x.depart)
        : "Walk " + (x.metres / 1000).toFixed(2) + " km";
      button.dataset.mode = x.mode;
      button.title = x.from + " to " + x.to;
      button.onclick = () => map.show(legs, i);
      return button;
    }),
  );
}
function dialog(html) {
  $("report").innerHTML = html;
  document.querySelector("dialog").showModal();
  document.querySelector("dialog").scrollTop = 0;
}
$("itinerary").onclick = () => {
  const { t } = current;
  let html = "<h1>Travel and waits</h1>";
  for (const [name, d] of [
    ["Outward", t.out],
    ["Home", t.home],
  ]) {
    if (!d) continue;
    html += "<h2>" + name + " · " + short(t.options, d.offset || 0) + "</h2>";
    for (const l of d.legs)
      html +=
        "<p><b>" +
        clock(l.start) +
        " to " +
        clock(l.end) +
        " · " +
        (l.line || "Walk") +
        "</b><br>" +
        esc(l.from) +
        " to " +
        esc(l.to) +
        (l.line
          ? "<br>Departs " + clock(l.depart) + " after " + prettyTime(l.wait) + " waiting."
          : "") +
        "</p>";
  }
  for (const a of t.attempts)
    html += "<p>" + short(t.options, a.offset) + " · " + esc(a.reason) + "</p>";
  dialog(html + "<small>The timetable cannot confirm assistance, boarding or a room.</small>");
};

$("compare").onclick = () => {
  dialog(
    '<h1>What does a clinic visit cost?</h1><p>One G2 stop per settlement. Same clinic in both seasons. Tuesday at 05:30, walking and public transport, 30 minutes at the clinic. Each row is one scenario, with no household assigned.</p><div class="filters"><label>Setting<select id="zone"></select></label><label>Season<select id="season"><option value="dry">Dry</option><option value="rain">Rain</option></select></label><label>Find a place<input id="find" type="search"></label></div><div id="numbers"></div><div id="list"></div><p><a href="survey.csv" download>Download all 830 results</a> · Choose a place to load its comparison.</p><small>600 stelo on hand. 300 per missed shift, 50 for registration, 40 per meal and 250 per night. The setting follows the Atlas zone. A missing return has no total and never counts as a saving.</small>',
  );
  opts("zone", [
    ["", "All settings"],
    ...[...new Set(survey.map((r) => r.zone))].sort().map((z) => [z, z.replaceAll("-", " ")]),
  ]);
  function filter() {
    const rows = survey
      .filter(
        (r) =>
          r.weather === $("season").value &&
          (!$("zone").value || r.zone === $("zone").value) &&
          (r.name + " " + r.place).toLowerCase().includes($("find").value.trim().toLowerCase()),
      )
      .sort((a, b) => (b.total ?? -1) - (a.total ?? -1) || a.name.localeCompare(b.name));
    const done = rows.filter((r) => r.total !== null);
    $("numbers").innerHTML =
      "<p><b>" +
      done.length +
      " of " +
      rows.length +
      " returns priced</b> · " +
      (rows.length - done.length) +
      " unavailable · " +
      done.filter((r) => r.nights).length +
      " overnight · " +
      done.filter((r) => r.gap > 0).length +
      " above available cash</p>";
    $("list").innerHTML =
      "<table><thead><tr><th>Place</th><th>Nights</th><th>Cash</th><th>Lost pay</th><th>Total</th></tr></thead><tbody>" +
      rows
        .map(
          (r, i) =>
            '<tr><td><button data-row="' +
            i +
            '">' +
            esc(r.name) +
            "</button></td>" +
            (r.total === null
              ? '<td colspan="4">No outward trip</td>'
              : "<td>" +
                r.nights +
                "</td><td>" +
                money(r.need) +
                "</td><td>" +
                money(r.lost) +
                "</td><td><b>" +
                money(r.total) +
                "</b></td>") +
            "</tr>",
        )
        .join("") +
      "</tbody></table>";
    $("list").scrollTop = 0;
    $("list").onclick = (e) => {
      if (!e.target.matches("button")) return;
      const { place, site, weather } = rows[e.target.dataset.row];
      document.querySelector("dialog").close();
      setup({ route: { place, site, weather }, prices: economy.surveyPrices }, "survey");
    };
  }
  $("zone").onchange = $("season").onchange = $("find").oninput = filter;
  filter();
};
const preset = location.hash.slice(1);
const start = Object.hasOwn(economy.examples, preset) ? preset : "halvi";
setup(economy.examples[start], start);
