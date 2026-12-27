// Embedded inside openExercise so a return from this view keeps the five decisions.
const demo = library[slug].access;
const stages = Object.keys(demo.stages);
let active = "response",
  pair = [];
const clock = (t) =>
  [Math.floor(t / 3600), Math.floor(t / 60) % 60].map((n) => String(n).padStart(2, "0")).join(":");
const duration = (t) => (t < 60 ? "<1 min" : Math.floor(t / 60) + " min");
const statusText = {
  blocked: "Local barrier",
  disconnected: "No connection",
  no_service: "No itinerary",
  accessible: "No help modelled",
  unknown: "Access unverified",
  assistance: "Help needed",
};
const windows = {
  in_session: "Within hours",
  outside_session: "Outside hours",
  activation_unknown: "Hall status unknown",
  early_opening_unknown: "Early hours uncertain",
  no_arrival: "No arrival",
  hours_unknown: "Hours unknown",
};
const timeChoice = $("#timing");
const timeSwitch = Boolean(demo.alt.departure);
$("#timingLabel").textContent = timeSwitch ? " Tuesday departure" : " Regional walking limit";
element("option", timeChoice, timeSwitch ? demo.departure : "8 hours").value = "base";
element("option", timeChoice, timeSwitch ? demo.alt.departure : "10 hours").value = "alt";
$("#accessTitle").textContent = demo.question;
$("#accessIntro").textContent = demo.brief;
$("#accessPath").textContent = demo.origin + " → " + demo.destination;

let moneyMode = false;
function setMode(access, user = true, money = false) {
  moneyMode = money;
  $("#exploreCost").setAttribute("aria-pressed", String(money));
  $("#costPanel").hidden = $("#costControls").hidden = !money;
  $("#tripControls").classList.toggle("money", money);
  $("#accessBody").hidden = money;
  $("#accessTitle").textContent = money ? moneyText.title : demo.question;
  $("#accessIntro").textContent = money ? moneyText.intro : demo.brief;
  $("#accessPath").textContent = demo.origin + " → " + demo.destination;
  $("#accessPanel").hidden = !access;
  $("#exercisePanel").hidden = access;
  $("#resumeStory").setAttribute("aria-pressed", String(!access));
  $("#exploreAccess").setAttribute("aria-pressed", String(access && !money));
  const suffix = money ? "/costs" : access ? "/access" : "";
  [...document.querySelectorAll("#exercises a")].forEach(
    (link, i) => (link.href = "#" + Object.keys(definitions)[i] + suffix),
  );
  if (access) {
    $("#returnStory").textContent =
      code.length === 5 ? "Return to debrief" : code ? "Resume decisions" : "Play the five decisions";
    accessDecisions();
    updateAccess();
  }
  if (user) {
    history.replaceState(null, "", "#" + slug + suffix);
    $(access ? "#accessTitle" : code.length === 5 ? "#debrief" : "#heading").focus({
      preventScroll: true,
    });
    window.scrollTo(0, 0);
  }
}
$("#exploreAccess").onclick = $("#viewAccess").onclick = () => setMode(true);
$("#resumeStory").onclick = $("#returnStory").onclick = () => setMode(false);
$("#reviewPair").onclick = () => {
  if (!code) code = demo.run;
  showRound(false);
  $("#compare").value = pair.find((r) => r.run !== code).run;
  compare();
  setMode(false);
};

function accessDecisions() {
  $("#reviewPair").hidden = code.length > 0 && code.length < 5;
  const i = demo.decision,
    choice = rounds[i];
  const context = code.length === 5 ? code : demo.run;
  const codes = [0, 1].map((bit) => context.slice(0, i) + bit + context.slice(i + 1));
  pair = codes.map(get);
  $("#decisionTitle").textContent = choice.label + " · Compare one decision";
  $("#decisionNote").textContent =
    (code.length === 5 ? "Your run " + code : "Worked example") +
    " · Flip decision " +
    (i + 1) +
    " only. These exercise outcomes are independent of the travel test.";
  const table = $("#accessDecisions");
  table.replaceChildren();
  row(element("thead", table), ["Exercise measure", ...codes], "th");
  const body = element("tbody", table);
  for (const metric of [demo.metric, demo.second]) {
    row(body, [incident.metrics[metric], ...pair.map((r) => num(r.totals[metric]))]);
  }
  $("#accessPrompt").textContent =
    codes.map((run, i) => run + " · " + choice.choices[i][0] + ".").join(" ") + " " + demo.discussion;
}

function regionalMap(record) {
  const canvas = $("#routeMap"),
    data = demo.map;
  canvas.replaceChildren();
  const pts = Object.values(data.edges).flat().concat([data.from, data.to]);
  const extent = (i) => [Math.min(...pts.map((p) => p[i])), Math.max(...pts.map((p) => p[i]))];
  const [x0, x1] = extent(0),
    [y0, y1] = extent(1);
  const scale = Math.min(414 / (x1 - x0 || 1), 164 / (y1 - y0 || 1));
  const xy = ([x, y]) => [260 + (x - (x0 + x1) / 2) * scale, 118 - (y - (y0 + y1) / 2) * scale];
  const shape = (points) =>
    "M" +
    points
      .map((p) =>
        xy(p)
          .map((n) => n.toFixed(1))
          .join(","),
      )
      .join("L");
  const add = (tag, attrs, text = "") => svg(tag, attrs, text, canvas);
  if (data.land) {
    data.land.forEach((points) =>
      add("path", { d: shape(points) + "Z", fill: "#f3efe0", stroke: "#93ac9d" }),
    );
  } else {
    add("rect", { width: 520, height: 236, fill: "#edf0e9" });
  }
  const selected = new Set(record.regional.edges),
    closed = new Set(record.query.closed);
  const markers = [];
  for (const [id, line] of Object.entries(data.edges)) {
    const cut = closed.has(id) || (id === incident.ferry?.edge && closed.has(incident.ferry.id));
    const route = add("path", {
      d: shape(line),
      class: "route",
      stroke: cut ? "#ac411c" : selected.has(id) ? "#096258" : "#9aa7a0",
      "stroke-width": cut ? 5 : selected.has(id) ? 4 : 2.5,
      fill: "none",
      "stroke-dasharray": selected.has(id) ? "none" : "6 4",
      "stroke-linecap": "round",
    });
    if (cut) {
      const { x, y } = route.getPointAtLength(route.getTotalLength() / 2);
      markers.push([x, y]);
    }
  }
  for (const [x, y] of markers) {
    add("circle", { cx: x, cy: y, r: 9, fill: "#a23f20", stroke: "white" });
    add("path", {
      d: "M" + (x - 4) + " " + (y - 4) + "l8 8m0 -8l-8 8",
      stroke: "white",
      "stroke-width": 2,
    });
  }
  for (const [p, name] of [
    [data.from, demo.origin],
    [data.to, demo.end_name],
  ]) {
    const [x, y] = xy(p);
    add("circle", { cx: x, cy: y, r: 6, fill: "#142f37", stroke: "white", "stroke-width": 2 });
    add(
      "text",
      { x: Math.min(425, Math.max(95, x)), y: y + (y < 118 ? -13 : 23), "text-anchor": "middle" },
      name,
    );
  }
  const time = record.regional.seconds;
  $("#mapMeasure").textContent = time === null ? "No stop connection" : "Stops only · J1";
  const note =
    "Separate stop comparison · " +
    (record.regional.mode === "walk" ? "Walking" : "Mixed transport") +
    ". " +
    (time === null
      ? "Dashed route unavailable. "
      : "Solid route takes " + duration(time) + " at fixed costs. ") +
    (markers.length ? "× marks closed links. " : "") +
    "Excludes door legs and the R1 timetable.";
  $("#routeNote").textContent = note;
  canvas.setAttribute("aria-label", demo.origin + " to " + demo.end_name + ". " + note);
}

function showWeights(profile) {
  const table = $("#weights");
  const weights = demo.weights[profile];
  table.replaceChildren();
  $("#weightTitle").textContent = "Who faces a local barrier?";
  $("#weightNote").textContent =
    demo.weight_name +
    " · " +
    num(demo.residents) +
    " residents, each tested with the same profile. J1 mixed transport in " +
    demo.weight_weather +
    " conditions, without the extra incident closures. Counts describe possible routes, not people served.";
  const body = element("tbody", table);
  row(element("thead", table), ["Route status", "Today", "Local works"], "th");
  for (const key of ["accessible", "assistance", "unknown", "blocked", "disconnected"]) {
    const line = row(body, [statusText[key], num(weights.today[key]), num(weights.proposal[key])]);
    if (key === "blocked") line.className = "key";
  }
  const host = demo.host?.[profile];
  $("#hostTrip").textContent = host
    ? "Separate harbour example · " +
      demo.host_query.door +
      " to the hall in a storm. Draining the approach changes a blocked trip to " +
      duration(host.proposal.seconds) +
      "."
    : "Regional transfers remain unverified even where local barriers disappear.";
}

function showTrip(trip, record) {
  const box = $("#trip");
  box.replaceChildren();
  element(
    "h3",
    box,
    trip.seconds === null
      ? statusText[trip.status]
      : "Arrival " + clock(trip.arrival) + " · " + windows[trip.window],
  );
  if (trip.seconds === null) {
    element("p", box, trip.reason);
    if (trip.status === "blocked")
      element("p", box, "Check both doors · " + demo.door + " → " + demo.entrance);
    if (slug === "slope" && trip.status === "no_service")
      element(
        "p",
        box,
        "Try the 10-hour limit with the walking profile. This tests how the search limit affects the result. It is not a suggested walk.",
      );
  } else {
    if (trip.stop_window === "short")
      element(
        "p",
        box,
        "This leaves less than 30 min before closing. A full stop would run over.",
      ).className = "stamp";
    const legs = element("ol", box);
    for (const l of trip.legs) {
      const type = l.line
        ? l.line + " at " + clock(l.depart) + " · " + duration(l.wait) + " wait included"
        : l.door
          ? "Local path"
          : "Regional path";
      const item = element("li", legs);
      element("b", item, l.from + " → " + l.to);
      element(
        "div",
        item,
        type + " · " + duration(l.seconds) + (l.status ? " · " + statusText[l.status] : ""),
      );
    }
    const home = trip.home;
    const gate = home.lastFerries.find((g) => g.cutoff !== null && g.cutoff < trip.arrival);
    if (gate && home.status === "no_service") {
      element(
        "p",
        box,
        "Last return check-in at " +
          gate.from +
          " was " +
          clock(gate.cutoff) +
          ", before arrival at the service.",
      ).className = "key";
    }
    element(
      "p",
      box,
      "Test the return 30 min later · " +
        (home.arrival == null
          ? "No return itinerary. " + home.reason
          : "Home at " + clock(home.arrival) + ". " + statusText[home.status] + "."),
    );
  }
  element("p", box, demo.limit).className = "details";
  const info = $("#routeDetails div");
  info.replaceChildren();
  for (const text of [
    "M2 door " +
      demo.door +
      " → " +
      demo.place +
      " → " +
      demo.end +
      " → " +
      demo.site +
      " entrance " +
      demo.entrance +
      ". The door illustrates a trip and has no assignment to a case.",
    "R1 uses a synthetic Tuesday. Regional paths, boarding and transfers are unverified. Return tests allow 30 minutes even when the service is closed. Route times display whole minutes rounded down.",
    "J1 uses its own fixed costs. The stop map, in projected metres, covers the compared paths only. Never add its minutes to R1. The resident table counts everyone under one hypothetical profile, not the number of wheelchair users.",
    "Local works at both ends · " +
      demo.works.join(" / ") +
      ". These are independent planning assumptions.",
    "Paused links · " + (record.query.closed.join(", ") || "None"),
    "J1 path · " + (record.regional.edges.join(", ") || "No path"),
    "Fictional planning exercise. No certification of safety, eligibility, service availability or individual travel.",
  ])
    element("p", info, text);
}
function walkReview() {
  const panel = $("#walkEvidence");
  return {
    edition: "2026.8-Q1",
    conflict: !panel.hidden,
    note: panel.hidden ? null : $("#walkReason").textContent,
    comparison: panel.hidden ? null : $("#walkReview").getAttribute("href"),
  };
}
function updateAccess() {
  const profile = $("#traveller").value,
    alt = timeChoice.value === "alt";
  const key = profile + (alt ? "_alt" : "");
  const record = demo.stages[active];
  const options = { ...record.query, ...(alt ? demo.alt : {}) };
  $("#conditions").textContent =
    "R1 · Tue " +
    options.departure +
    " · " +
    options.weather +
    " · " +
    (demo.hours[0] ? "Service hours " + demo.hours.join("–") : "Activation required");
  // Keep the priced and unpriced comparison paired with their R1 inputs.
  // Show the separate directed check wherever the local evidence rules out a walk.
  const trail = slug === "cyclone" && profile === "chair";
  const barrier = name => slug === "cyclone" && (name === "response" || (name === "before" && trail));
  $("#walkEvidence").hidden = !barrier(active);
  if (barrier(active)) {
    const issues = [];
    if (trail) issues.push("The Fioreta trail is too narrow and the onward grade at Merel prevents a through wheelchair journey. Treat these R1 times and costs as unavailable for this profile.");
    if (active === "response") issues.push("The storm blocks part of Island Road in Eastmere.");
    $("#walkReason").textContent = issues.join(" ") +
      (moneyMode ? " Costs use the original R1 journey. The revised approach has no price." :
       " Times below the controls are the original R1 comparison. This walk needs a detour.");
    $("#walkReview").href = "../data/baseline-options/index.html#walk/" + active + "/" + profile +
      "/" + (alt ? "alt" : "base");
  }
  stages.forEach((name, i) => {
    const result = demo.stages[name].trips[key];
    let btn = $("#stage-" + name);
    if (!btn) {
      btn = element("button", $("#journeys"));
      btn.id = "stage-" + name;
      btn.onclick = () => {
        active = name;
        updateAccess();
      };
    }
    btn.replaceChildren();
    btn.setAttribute("aria-pressed", String(name === active));
    btn.classList.toggle("fail", result.seconds === null);
    element("b", btn, demo.changes[i]);
    if (barrier(name)) element("small", btn, "R1 · blocked walk");
    if (moneyMode) {
      priceCard(btn, name);
      return;
    }
    element(
      "strong",
      btn,
      result.seconds === null ? statusText[result.status] : duration(result.seconds),
    );
    element(
      "small",
      btn,
      result.arrival === null
        ? "No arrival"
        : clock(result.arrival) +
            " · " +
            (result.stop_window === "short" ? "Under 30 min left" : windows[result.window]),
    );
    if (result.seconds !== null) element("small", btn, statusText[result.status]);
  });
  if (moneyMode) {
    showCost();
    return;
  }
  regionalMap(record);
  showTrip(record.trips[key], record);
  showWeights(profile);
}
$("#traveller").onchange = timeChoice.onchange = updateAccess;
$("#saveAccess").onclick = () => {
  const selected = { stage: active, profile: $("#traveller").value, variant: timeChoice.value };
  const json = {
    exercise: slug,
    parents: library[slug].parents,
    selected,
    walk_review: walkReview(),
    access: demo,
    runs: pair,
    decision: rounds[demo.decision],
    metrics: incident.metrics,
  };
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(json, null, 2)], { type: "application/json" }),
  );
  link.download = slug + "-access.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
};
