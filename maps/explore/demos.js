// Presentation-only panels and links. The public website omits this file.

const clockDiff = (end, start) => {
  const mins = (t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));
  const n = mins(end) - mins(start);
  return n >= 60 ? Math.floor(n / 60) + " h " + (n % 60) + " min" : n + " min";
};

// Small original editorial illustrations distinguish stories even when projecting
// on a low-contrast screen. The geometry on the map always comes from the atlas.
function scene(kind) {
  const wet = kind === "boat" && state.weather === "rain",
    boat = kind === "boat";
  const cottage = (x, y, s, color) =>
    '<g transform="translate(' +
    x +
    " " +
    y +
    ") scale(" +
    s +
    ')"><path fill="#f3e5b9" d="M0 0v-13l9-7 8 7V0Z"/><path fill="#d5aa74" d="M17 0v-13h16V0Z"/><path fill="' +
    color +
    '" d="M-2-12 9-22h17l10 10H16l-7-7-8 7Z"/><path fill="#174a52" d="M6 0v-8h5v8m10-9h3v5h-3m5-5h3v5h-3"/></g>';
  return `<svg class="scene" viewBox="0 0 364 106" preserveAspectRatio="none" aria-hidden="true">
  <defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#fffffc"/><stop offset="1" stop-color="${wet ? "#9ebbc9" : "#fae3b8"}"/></linearGradient></defs>
  <rect width="364" height="106" fill="url(#sky)"/>
  <circle cx="264" cy="39" r="26" fill="${wet ? "#e1e4d7" : "#ffc45c"}"/>
  <path fill="${wet ? "#bfced1" : "#fffef7"}" d="M33 33h92q-7-7-20-5-12-16-29-2-17-1-20 5ZM206 21h80q-10-5-18-4-6-10-18-4-10-1-16 5Z"/>
  <path fill="#b2cabc" d="m0 39 22 3 39 21 54-22 21 3 24 14 57-16 13 4 24-1 31 16 79-28v73H0"/>
  <path fill="#74a79a" d="m0 24 30 9 54 28 39-2 39 11 66-15 24 7 35-8 29-19 48-5v76H0"/>
  <path fill="#3c8176" d="m0 33 32 14 36 16 110 16 97-13 53-19 36-4v60H0"/>
  <path d="M0 61q45-1 94 13l124 3 146-13v42H0" fill="#6eaebe"/>
  <path fill="#287569" d="M0 45q46 7 99 30H0m364-30-76 25 76 2"/>
  ${cottage(22, 67, 0.77, "#c15b38") + cottage(49, 70, 0.55, "#ac6549") + cottage(310, 63, 0.74, "#c35f3f")}
  <path d="M3 78h57m32 3h98m50-3h90M19 97h70m15 4h76m47-10h75m-29 9h52M0 88h50m15-3h31" fill="none" stroke="#d0ebe1" stroke-width="1.7"/>
  ${
    boat
      ? `<g transform="translate(121 8)">
    <path d="M18 61V45h26V33h42l10 10h18v20" fill="#fffdf3"/>
    <path d="M37 33h52v4H37m23-4V17h2v16m11 1V21h2v13" fill="#194052"/>
    <path d="M61 17h15l-5 4 5 3H61" fill="#cf6339"/>
    <path d="M15 44h101v4H15M9 58h119l-15 20H19L0 61Z" fill="#183f51"/>
    <path d="M10 69h110l-6 9H18Z" fill="#de7542"/>
    <path d="M50 40h35M24 53h81" stroke-width="5" stroke-dasharray="6 3" stroke="#296875"/>
    <path d="M15 62h87" stroke="#ffdfa1" stroke-width="2"/>
    <circle cx="100" cy="63" r="4" fill="none" stroke="#fff4dd" stroke-width="1.7"/>
    <path d="M-25 79q31-5 56 1t55-1 66 2" stroke="#fff9dc" stroke-width="2" fill="none"/>
    <path fill="#387a88" d="M8 85h119l-16 5H30z"/></g>`
      : `
    <path fill="#6a976c" d="M0 70q70-5 136-9t228 11v35H0Z"/>
    ${cottage(81, 81, 1.58, "#b85c40") + cottage(228, 87, 1.95, "#a24e3a")}
    <path fill="#fbf1d6" d="M141 83V37h86v46Z"/><path fill="#b85b41" d="m135 38 18-12h63l16 12z"/>
    <path fill="#1c5964" d="M175 83V60h16v23M151 53h11v14h-11m50-14h11v14h-11"/>
    <path stroke="#b6553c" stroke-width="4" d="M183 41v14m-7-7h14"/>
    <path fill="#edd49f" d="M171 83h23l42 23H112Z"/>`
  }
  <path fill="#154e4e" d="M0 66q10-6 18 2 6-6 10 4l-3 4q25 0 31 12 19 1 33 18H0m364-38q-22 5-21 17-17-6-22 5-28 1-40 16h83Z"/>
  <path d="M15 75q-5-29 2-41m0 1q-12-2-16 3 4-8 16-5Q9 23 3 24q10-4 16 8 2-11 13-12l-12 12q14-5 22 4-9-4-22-1 11 3 12 13-5-9-15-13" fill="#154e4e" stroke="#154e4e" stroke-width="1.6"/>
  <path d="M127 20q4-1 7 3 2-5 7-5m-37 11q4-1 6 2 3-4 6-4m175 8q5-1 7 3 1-5 7-5" fill="none" stroke="#254b50" stroke-width="1.4"/>
  ${wet ? Array.from({ length: 35 }, (_, i) => '<path d="M' + ((i * 47) % 360) + " " + (((i * 23) % 84) + 12) + 'l-4 9" stroke="#fff" opacity=".77"/>').join("") : ""}</svg>`;
}
function halviPanel() {
  const t = H[state.weather],
    [first, walk, boat, , last] = t.out,
    cash = H.cash[state.retry ? "retry" : "both"];
  const back = (t.nights ? "Wed " : "Tue ") + t.returnAt;
  const notice = t.missed
    ? note(
        "An overnight stay",
        "Her visit ends at " + t.visitEnd + ", one minute after check-in closes. She gets home on Wednesday.",
        true
      )
    : note(
        "Home the same day",
        "Halvi is back at the pier at " +
          t.home[2].start +
          ", " +
          clockDiff(t.cutoff, t.home[2].start) +
          " before check-in closes."
      );
  const stop = (i, key, time, title, extra) =>
    '<button class="line" data-step="' +
    i +
    '"><time>' +
    time +
    "</time>" +
    bubble(key) +
    "<span>" +
    title +
    "<small>" +
    extra +
    "</small></span>" +
    icon("chevron", "chev") +
    "</button>";
  const kicker = topLine("Halvi · Pension collection");
  if (!state.step)
    return (
      kicker +
      "<h1>The last ferry home</h1><p>Halvi crosses from Pyr to collect her pension. Can she get back before nightfall?</p>" +
      scene("boat") +
      weatherSwitch() +
      '<div class="track">' +
      stop(
        1,
        "home",
        first.start,
        "Leave Pyr Village",
        "Tuesday · " + km(first.metres + walk.metres) + " on foot"
      ) +
      stop(
        2,
        "ferry",
        boat.depart,
        "Ferry to Carrowen",
        km(boat.metres) + " · " + clockDiff(boat.land, boat.depart) + " at sea"
      ) +
      stop(3, "bank", t.arrival, "Reach the bank", t.visitMinutes + " min at the counter") +
      stop(
        4,
        "clock",
        t.returnAt,
        "Home on " + (t.nights ? "Wednesday" : "Tuesday"),
        t.nights ? "One night away" : "Same-day return"
      ) +
      "</div>" +
      notice
    );
  if (state.step === 1)
    return (
      kicker +
      "<h1>Before sunrise</h1><p>At " +
      first.start +
      " on Tuesday, Halvi leaves her front door. She needs a ticket before she can collect anything.</p>" +
      weatherSwitch() +
      '<div class="big">' +
      km(first.metres + walk.metres) +
      '</div><span class="muted">From home to the jetty · ' +
      clockDiff(walk.end, first.start) +
      " on foot</span>" +
      '<div class="block">' +
      fact("Reach Pyr Village", first.end) +
      fact("Arrive at the jetty", walk.end) +
      fact("Check-in closes", boat.cutoff) +
      fact("Cash at the start of January", count(H.cash.opening) + " XSL") +
      "</div>" +
      note(
        "Cash before collection",
        "One crossing costs " + H.cash.both.need + " stelo (XSL). The bank is on the other side."
      ) +
      row("ferry", "Show the walk", "Home to Pyr jetty", 'data-step="2"')
    );
  if (state.step === 2)
    return (
      kicker +
      "<h1>The island crossing</h1><p>There is only one passenger route from Pyr to Carrowen. After the walk, she still has a long wait.</p>" +
      weatherSwitch() +
      '<div class="big">' +
      clockDiff(boat.depart, walk.end) +
      '</div><span class="muted">Waiting at Pyr jetty before the sailing</span>' +
      '<div class="block">' +
      fact("Reach the jetty", walk.end) +
      fact(boat.line + " leaves Pyr", boat.depart) +
      fact("Land at Carrowen", boat.land) +
      fact("Finish disembarking", boat.end) +
      fact("Walk to the bank", km(t.out[3].metres + last.metres)) +
      "</div>" +
      note(
        "A " + km(boat.metres) + " crossing",
        "The assumed sailing takes " +
          clockDiff(boat.land, boat.depart) +
          ". The timetable is part of the exercise."
      ) +
      row("globe", "See the full route", "Pyr to the mainland", 'id="crossing"')
    );
  if (state.step === 3)
    return (
      kicker +
      "<h1>Can she catch it?</h1><p>The bank visit takes " +
      t.visitMinutes +
      " minutes. The ferry leaves at " +
      t.lastFerry +
      ", but its gate closes half an hour earlier.</p>" +
      weatherSwitch() +
      '<div class="block">' +
      fact("Arrive at the bank", t.arrival) +
      fact("Finish at the counter", t.visitEnd) +
      fact("Last check-in", t.cutoff) +
      fact(t.nights ? "Next sailing · Wednesday" : "Return sailing · Tuesday", t.home[2].depart) +
      fact("Back home", back) +
      "</div>" +
      notice +
      '<p class="detail">' +
      (t.nights
        ? "Halvi stays with the Rasks. The next morning’s modelled walk starts at the bank."
        : "The walk back to the pier is included.") +
      "</p>"
    );
  return (
    kicker +
    "<h1>Can she afford to try again?</h1><p>Halvi expects 1,600 XSL in pension payments and 1,800 from family. What if the first collection fails?</p>" +
    tabs("retry", [
      ["0", "Collect both"],
      ["1", "Try again"],
    ]) +
    '<div class="big">' +
    count(cash.need) +
    ' XSL</div><span class="muted">Cash needed before the money arrives</span>' +
    '<div class="block">' +
    fact("Opening cash", H.cash.opening + " XSL") +
    fact("Ferry tickets", cash.fares + " XSL") +
    fact("January closing funds", cash.balance + " XSL") +
    "</div>" +
    note(
      state.retry ? "A second trip a week later" : "One trip to collect both",
      state.retry
        ? "She must cover a failed round trip and the next outbound ticket before getting paid."
        : "With both amounts available, she only needs to advance the outward fare.",
      state.retry
    ) +
    '<p class="detail">January spending already includes 360 XSL in tickets. These are cash flow scenarios, with no confirmed disbursement.</p>'
  );
}
function nelaPanel() {
  const d = N.days[state.step],
    site = N.sites[d.site];
  const [heading, body] = [
    [
      "One birth, three services",
      "Elvessa Corgan lives at 4 Orchard Lane in Marindi. Follow her family from the January register to Nela’s first weeks.",
    ],
    [
      "The first visit",
      "Elvessa visits the community health centre for antenatal care. The household register still lists four people.",
    ],
    [
      "Nela is born",
      "Marindi District Hospital records the delivery and sends a birth notification. Two entries describe this single birth.",
    ],
    [
      "Did it arrive?",
      "Four days have passed since the hospital sent the notification. There is still no evidence of receipt. This pause adds no new visit.",
    ],
    [
      "A registered birth",
      "The civil office records Nela’s birth. The social register still lists four members. What needs to happen next?",
    ],
    [
      "A fifth member",
      "The welfare office adds Nela and opens a draft Child Support Grant application. Try an authorised civil check.",
    ],
    [
      "Six weeks later",
      "Nela visits the health centre for vaccination. This entry is for the child. The welfare application remains a draft.",
    ],
  ][state.step];
  const dates = N.days
    .map(({ date }, i) => {
      const [day, month] = dayLabel(date).split(" ");
      return (
        '<button data-step="' +
        i +
        '" aria-pressed="' +
        (state.step === i) +
        '" aria-label="' +
        esc(dayLabel(date)) +
        '">' +
        day +
        "<small>" +
        month +
        "</small></button>"
      );
    })
    .join("");
  const record =
    state.step === 5
      ? '<label class="muted" for="check">Civil response on 24 March</label><select id="check">' +
        Object.keys(N.checks)
          .map(
            (k) =>
              '<option value="' +
              k +
              '" ' +
              (state.check === k ? "selected" : "") +
              ">" +
              k[0].toUpperCase() +
              k.slice(1) +
              "</option>"
          )
          .join("") +
        "</select>" +
        (N.checks[state.check].registered && N.checks[state.check].under_five
          ? note("Registered and under five", "The check confirms both facts. The application stays a draft.")
          : note(
              "Neither fact is available",
              "This response cannot confirm either fact. Keep the application in draft and check separately.",
              true
            ))
      : state.step === 2
        ? note(
            "One birth, two entries",
            "The delivery record and notification share one occurrence. Count Nela once."
          )
        : state.step === 3
          ? note(
              "Sent on 12 March",
              "The registrar has no recorded receipt or registration at this checkpoint.",
              true
            )
          : state.step === 4
            ? note(
                "17 March · Civil registration",
                "Registration is recorded. No certificate number is supplied."
              )
            : state.step === 6
              ? note("What changed?", "Health recorded a visit. Welfare has made no award or payment.")
              : "";
  return (
    topLine("Nela · " + dayLabel(d.date) + " 2026") +
    "<h1>" +
    heading +
    "</h1><p>" +
    body +
    "</p>" +
    (state.step === 0 ? scene("town") : "") +
    '<div class="dates">' +
    dates +
    "</div>" +
    row(
      state.step === 0 ? "home" : "pin",
      esc(site.name),
      state.step === 3 ? "Record under review" : "See the entrance",
      'id="siteFocus"'
    ) +
    record +
    '<div class="block">' +
    fact("Health · Births", d.births) +
    fact("Civil · Registration", d.registered ? dayLabel(d.registered) : "No record yet") +
    fact("Welfare · Household", d.members + " people") +
    (d.drafts
      ? fact("Child support", d.drafts + " draft · " + d.awards + " awards") + fact("Payments", d.payments)
      : "") +
    "</div>" +
    "<details><summary>What the records show</summary><p>DHIS2 · " +
    (d.events.map((e) => esc(e.action) + " (" + e.sources.join(", ") + ")").join(". ") ||
      "No care event yet.") +
    "</p><p>OpenCRVS · " +
    (d.notification ? "Notification sent. No recorded receipt." : "No notification yet.") +
    "</p><p>OpenSPP · " +
    d.members +
    " household members. " +
    (d.drafts ? "One draft, no award." : "No application.") +
    "</p></details>"
  );
}

function journey() {
  const a = H.anchors,
    t = H[state.weather],
    returning = state.step === 4;
  const legs = returning ? t.home : t.out;
  ctx.save();
  ctx.setTransform(scale * ratio, 0, 0, scale * ratio, offsetX * ratio, offsetY * ratio);
  for (const outer of [true, false])
    for (const leg of legs) {
      const boat = leg.kind === "ferry";
      ink(
        leg.route,
        outer ? "#ffffffed" : boat ? "#146bb4" : "#c87423",
        outer ? 8 : 4.9,
        boat && !outer ? [10, 8] : []
      );
    }
  ctx.restore();
  const big = scale > 0.06,
    street = scale > 0.4;
  const day = returning && t.nights ? "Wed " : "Tue ";
  if (big || state.step === 2) {
    for (const leg of legs.slice(1)) circle(...pixel(leg.xy[0]), 4, "#fff", "#bb6a22", 2);
    pin(
      a.jetty,
      "Pyr jetty",
      day + (returning ? legs[2].land + " arrival" : legs[2].depart + " · FR-02"),
      "ferry",
      "#116da9",
      "step",
      2,
      1
    );
  }
  if (street || state.step === 3)
    pin(
      a.port,
      "Carrowen pier",
      returning ? day + legs[2].cutoff + " check-in" : t.cutoff + " check-in",
      "ferry",
      "#116da9",
      "step",
      3,
      1
    );
  pin(
    a.home,
    big ? "Halvi’s home" : "Pyr Village",
    returning ? (t.nights ? "Wed " : "Tue ") + t.returnAt : "Home · " + t.out[0].start,
    "home",
    "#087162",
    "step",
    1,
    -1
  );
  pin(
    a.bank,
    big ? "National Bank" : "Carrowen Harbour",
    returning ? day + legs[0].start + " return" : big ? t.arrival + " arrival" : "Bank · " + t.arrival,
    "bank",
    "#12445d",
    "step",
    3,
    -1
  );
  const route = legs[2];
  let total = 0;
  for (let i = 1; i < route.xy.length; i++) {
    const [x, y] = route.xy[i - 1],
      [u, v] = route.xy[i],
      length = Math.hypot(x - u, y - v);
    if (total + length >= route.metres / 2) {
      const f = (route.metres / 2 - total) / length;
      pin(
        [x + f * (u - x), y + f * (v - y)],
        small ? "FR-02" : "Ferry FR-02",
        (route.metres / 1000).toFixed(1) + " km",
        "ferry",
        "#176caf",
        "step",
        2,
        1
      );
      break;
    }
    total += length;
  }
}

function prepareDemos() {
  const sections = new Map();
  for (const item of demoLinks(scope)) {
    if (!sections.has(item.group)) sections.set(item.group, []);
    sections.get(item.group).push(item);
  }
  const [stories, ...groups] = [...sections];
  const features = stories[1]
    .map(({ href, title, description }, i) => {
      const art = scene(i ? "town" : "boat")
        .replaceAll("sky", "card-sky-" + i)
        .replace('preserveAspectRatio="none"', 'preserveAspectRatio="xMidYMid slice"');
      return (
        '<a href="' +
        esc(href) +
        '">' +
        art +
        "<span><b>" +
        esc(title) +
        "</b><small>" +
        esc(description) +
        "</small></span>" +
        icon("next") +
        "</a>"
      );
    })
    .join("");
  const labels = ["Map views", "Workshops", "Studies", "Archive"];
  if (scope === "site") labels.splice(2, 1);
  const selected = scope === "portable" ? 0 : 1;
  $("#featured").innerHTML = features;
  const filters = $("#filters");
  filters.hidden = groups.length === 1;
  filters.innerHTML = groups
    .map(
      (_, i) =>
        '<button data-section="' +
        i +
        '" aria-pressed="' +
        (i === selected) +
        '" aria-controls="group-' +
        i +
        '">' +
        labels[i] +
        "</button>"
    )
    .join("");
  $("#listings").innerHTML = groups
    .map(([group, items], i) => {
      const rows = items
        .map(
          ({ href, title, description, symbol }) =>
            '<a href="' +
            esc(href) +
            '"><i>' +
            icon(symbol) +
            "</i><span><b>" +
            esc(title) +
            "</b><small>" +
            esc(description) +
            "</small></span>" +
            icon("chevron") +
            "</a>"
        )
        .join("");
      return (
        '<section id="group-' +
        i +
        '" aria-label="' +
        esc(group) +
        '" ' +
        (i === selected ? "" : "hidden") +
        ">" +
        (group.includes("2026.") ? '<div class="archive-note">' + esc(group) + "</div>" : "") +
        rows +
        "</section>"
      );
    })
    .join("");
  filters.onclick = (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    for (const item of filters.children) item.setAttribute("aria-pressed", item === button);
    for (const tab of $("#listings").children) tab.hidden = tab.id !== button.getAttribute("aria-controls");
  };
}
function showDemos() {
  hideResults();
  if (!directory.open) directory.showModal();
  directory.scrollTop = 0;
}
// The native close event is queued. A new #demos link can arrive before it
// fires, so finish explicit dismissals with the Escape or Submit action.
function dismissDirectory() {
  if (location.hash === "#demos") history.replaceState(null, "", linkFor(state));
}
function installDemos() {
  prepareDemos();
  directory.addEventListener("cancel", dismissDirectory);
  directory.addEventListener("submit", dismissDirectory);
  directory.addEventListener("click", (event) => {
    const anchor = event.target.closest('a[href^="#"]');
    if (!anchor || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    directory.close();
    collapsed = false;
    if (location.hash === anchor.hash) restore();
  });
}

function followUp() {
  const url = workshopLink(scope, state.mode);
  const last = state.mode === "halvi" ? 4 : 6;
  if (!url || state.step !== last) return "";
  const who = state.mode === "halvi" ? "Halvi" : "Nela";
  return (
    '<a class="workshop" href="' +
    url +
    '">' +
    icon("people") +
    "<span>Continue to " +
    who +
    "’s workshop<small>Try a new decision in a separate exercise.</small></span>" +
    icon("next") +
    "</a>"
  );
}

function personalStories() {
  return (
    row("ferry", "Who needs a ferry to get paid?", "Follow Halvi from Pyr Village", 'data-mode="halvi"') +
    row("heart", "What happens after a birth?", "Follow Nela across three services", 'data-mode="nela"')
  );
}

function storyTitle() {
  return state.mode === "halvi" ? "Halvi’s journey" : "Nela’s registration";
}

const storySearch = [
  ["mode", "halvi", "ferry", "Halvi’s pension journey", "Pyr Village · ferry · banking · rain"],
  ["mode", "nela", "heart", "Nela’s registration", "Marindi · birth · Elvessa · welfare"],
];

const walkSearch = ["city", 3, "walk", "Delmira’s walk to work", "Navaro · Bank · 2 Market footway"];

function marketLink() {
  return (
    '<a class="workshop" href="world/index.html">' +
    icon("walk") +
    "<span>Walk through Marindi<small>Open the 3D market district</small></span>" +
    icon("next") +
    "</a>"
  );
}

function sailingTimes(sailing) {
  return (
    weatherSwitch() +
    "<h3>Halvi’s outbound sailing</h3>" +
    fact("Check-in closes", esc(sailing.cutoff)) +
    fact("Departure from Pyr", esc(sailing.depart)) +
    fact("Arrival at Carrowen", esc(sailing.land)) +
    '<p class="cityFine">The timetable is an assumption in Halvi’s journey. The jetty follows the chart. The boat and dock details are illustrative.</p>'
  );
}

function islandJourney() {
  return (
    note(
      "A different trip for cash",
      "Halvi needs the bank in Carrowen Harbour. The walk to the jetty is only the first part of the trip."
    ) + row("ferry", "Travel with Halvi", "Follow the ferry to the bank and back", 'data-mode="halvi"')
  );
}

cityChapter[2].next = "Walk to work";
cityChapter[3] = { title: "Delmira’s walk", stops: ["home", "bank"], next: "Hospital" };

function walkLink() {
  return row("walk", "Delmira’s walk to work", "Follow a route from home to the bank", 'data-city="3"');
}

function cityWalkPanel() {
  const t = capital.walk,
    secs = Math.round(t.seconds);
  return (
    "<h1>Delmira’s walk</h1><p>Delmira Tellen lives in North west and works at the bank in Port centre. Follow one possible walk between her two doors.</p>" +
    cityFacts([
      [(t.metres / 1000).toFixed(2) + " km", "on foot"],
      [Math.floor(secs / 60) + " min " + (secs % 60) + " s", "dry weather"],
    ]) +
    '<div class="walkControl"><button id="walkPlay" aria-label="Play route">' +
    icon("play") +
    '<span>Play</span></button><input id="walkScrub" type="range" min="0" max="100" step="1" value="' +
    Math.round(100 * walkProgress) +
    '" aria-label="Distance along the walk"><output id="walkDistance" for="walkScrub">' +
    km(walkProgress * t.metres) +
    "</output></div>" +
    cityLink("home", "Start in North west") +
    cityLink("bank", "Finish in Port centre") +
    '<p class="cityFine">M2 models this walk along paths, streets and a bridge. The time is an estimate, and playback follows distance. We have no record of her actual trip.</p>'
  );
}

function shelterPanel(ne) {
  const f = shelterPhase(capital.shelter, state.phase);
  return (
    "<h1>Old Falcon Avenue</h1><p>North east is home to " +
    count(ne.people) +
    " people. In this housing exercise, a temporary site opens beside the permanent homes.</p>" +
    '<div class="cityPhases">' +
    tabs("phase", [
      ["baseline", "Jan"],
      ["initial", "Feb"],
      ["recovery", "Apr"],
      ["closed", "Oct"],
    ]) +
    "</div>" +
    '<div class="shelterKey"><b>' +
    f.date +
    "</b><strong>" +
    f.shelters +
    " shelters</strong></div>" +
    (f.shelters
      ? '<div class="cityLegend"><span><i></i>' +
        (state.phase === "initial" ? "Tent or tarp" : "Transitional shelter") +
        "</span><span><i></i>Water</span><span><i></i>Wash</span></div>" +
        (state.phase === "recovery"
          ? '<p class="cityFine">Timber frames with sheet-metal roofs replace six emergency shelters. The other pads have been cleared.</p>'
          : "")
      : '<p class="cityFine">' +
        (state.phase === "baseline"
          ? "The site is open ground before the storm."
          : "The site has closed. The dashed line marks its former extent.") +
        "</p>") +
    cityLink("falcon", "Permanent entrance beside the site") +
    '<p class="cityFine">Changing the date affects the training site only. Temporary units have no permanent addresses or assigned residents.</p>'
  );
}

function cityRoute() {
  const walk = capital.walk;
  const route = path(walk.xy);
  ctx.save();
  ctx.setTransform(scale * ratio, 0, 0, scale * ratio, offsetX * ratio, offsetY * ratio);
  ink(route, "#13423970", 10);
  ink(route, "#fffdf5", 8);
  ink(route, "#056e69", 5);
  ctx.restore();
  // Arrows on the route show the direction even before starting playback.
  const length = walk.metres * scale;
  const spacing = Math.max(0.028, 79 / length);
  for (let f = spacing; f < 0.995; f += spacing) {
    const [x, y] = pixel(routePoint(walk.xy, f));
    if (!onScreen([x, y])) continue;
    const [u, v] = pixel(routePoint(walk.xy, Math.min(f + 6 / length, 1)));
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(Math.atan2(v - y, u - x));
    ctx.beginPath();
    ctx.moveTo(-2, -3);
    ctx.lineTo(1, 0);
    ctx.lineTo(-2, 3);
    ctx.strokeStyle = "#fffbe4";
    ctx.lineWidth = 1.6;
    ctx.stroke();
    ctx.restore();
  }
  if (walkProgress > 0 && walkProgress < 1) {
    const [x, y] = pixel(routePoint(walk.xy, walkProgress));
    circle(x, y, 14, "#d2672344");
    circle(x, y, 8, "#cb541a", "#fffefa", 3);
  }
}

function cityShelter() {
  const s = capital.shelter;
  ctx.save();
  ctx.setTransform(scale * ratio, 0, 0, scale * ratio, offsetX * ratio, offsetY * ratio);
  const edge = path(cityPairs(s.outline));
  edge.closePath();
  paint(edge, "#fff8dd8a");
  ink(edge, "#8a6537", 1.6, [5, 3]);
  const { items } = shelterPhase(s, state.phase);
  if (items.length) ink(path(cityPairs(s.path)), "#f7f2de", Math.max(1.3, 1.1 * scale));
  for (const [kind, flat] of items) {
    const points = cityPairs(flat);
    const pad = path(points);
    pad.closePath();
    const tone = kind === "water" ? "#1674a9" : kind === "wash" ? "#5963a3" : "#c7662f";
    paint(pad, kind === "core" ? "#738b8e" : tone);
    ink(pad, kind === "core" ? tone : "#fffdf4", kind === "core" ? 2.4 : 1.5);
    ctx.beginPath();
    if (kind === "core" || kind === "tent" || kind === "tarp") {
      const mid = (a, b) => a.map((v, i) => (v + b[i]) / 2);
      const m = mid(points[0], points[1]),
        n = mid(points[2], points[3]);
      paint(
        path([m, points[1], points[2], n]),
        kind === "core" ? "#adbebc" : kind === "tent" ? "#f4bd6f" : "#ec8e49"
      );
      ink(path([m, n]), "#fce7bf", 1.15);
    }
  }
  ctx.restore();
}

function scenarioCaption() {
  if (small)
    return (state.step === 3 ? "M2 walk" : state.step === 5 ? "H3 exercise" : "Navaro · G2") + " · Fictional";
  return (
    (night ? "Illustrated aerial" : state.base === "terrain" ? "Modelled relief" : "Navaro") +
    (state.step === 3
      ? " · M2 walk"
      : state.step === 5
        ? " · H3 shelter exercise"
        : scale > 0.62 && state.buildings === "raised"
          ? " · Illustrative heights"
          : " · A4 / H3") +
    " · Fictional"
  );
}
