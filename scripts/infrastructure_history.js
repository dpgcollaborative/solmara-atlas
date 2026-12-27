const $ = (selector) => document.querySelector(selector);
const data = JSON.parse($("#data").textContent);
const fmt = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
const day = (d) => fmt.format(new Date(d + "T00:00:00Z"));
const esc = (v) =>
  String(v)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const words = (s) =>
  s
    .replaceAll("_", " ")
    .replace(/^(.)/, (c) => c.toUpperCase())
    .replace(/\bId\b/g, "ID");
const basis = { source: "Atlas event", assumption: "Assumption", snapshot: "P2 snapshot" };
const badge = (r) =>
  `<span class="tag ${r.basis}">${basis[r.basis]}${r.source ? " · " + esc(r.source) : ""}</span>`;
const sites = data.sites;
const stories = {
  counter: {
    topic: "Pyr · Separate fictional exercise",
    title: "Can the clerk offer another date?",
    lead: "Suppose the February civil visit is cancelled instead. Follow five earlier bookings through a decision at Carrowen. Check the directory and the booking calendar before promising a place.",
  },
  pyr: {
    topic: "Carrowen Harbour & Pyr Village",
    title: "What crossed to Pyr?",
    lead: "A visiting ID team, a civil counter and a vaccine shipment all depend on the sea. Follow them separately to see what the island could still do locally.",
    on: "2026-02-09",
    steps: [
      ["2022-08-19", "A visiting service"],
      ["2022-10-28", "Backup power"],
      ["2023-07-14", "Check the radio"],
      ["2025-05-31", "Equipment return"],
      ["2026-01-01", "The opening register"],
      ["2026-02-09", "Rough seas"],
      ["2026-02-16", "The next ID visit"],
      ["2026-02-23", "A civil session"],
      ["2026-02-24", "Return to Carrowen"],
      ["2026-04-21", "Health outreach"],
    ],
  },
  marindi: {
    topic: "Marindi · Public services",
    title: "How many places were available?",
    lead: "Trace a school extension, new hospital beds and a civil office return. A change to a counter schedule can take weeks to reach the register.",
    on: "2024-01-01",
    steps: [
      ["2015-01-01", "The earlier inventory"],
      ["2018-09-03", "The school expands"],
      ["2024-01-01", "A counter return"],
      ["2024-06-03", "The new ward"],
      ["2024-09-09", "Benefit deposits"],
      ["2025-08-04", "Desk refit"],
      ["2025-08-18", "The third desk"],
      ["2025-08-28", "Market & ATM"],
      ["2025-08-31", "Paving inspection"],
      ["2026-01-01", "The opening register"],
    ],
  },
  cyclone: {
    topic: "February 2025 · Carrowen district",
    title: "Was the clinic closed or silent?",
    lead: "Weekly reports covered five districts in the cyclone’s path. This exercise follows six illustrative clinics in one district and the school hall in Carrowen Harbour. Match a duty record to a missing report.",
    on: "2025-02-14",
    steps: [
      ["2025-02-11", "The school hall"],
      ["2025-02-14", "First weekly check"],
      ["2025-02-17", "Power and staffing"],
      ["2025-02-20", "A channel check"],
      ["2025-02-28", "Freight at the harbour"],
      ["2025-03-10", "Returns due"],
      ["2025-03-12", "Late returns"],
      ["2025-03-31", "End of follow-up"],
      ["2025-04-01", "Evidence expires"],
    ],
  },
  buildings: {
    topic: "Named sites · 1954–2025",
    title: "How old is the building?",
    lead: "Marindi District Hospital opened in 1967. Its present building dates to 1988. Explore the 69 current buildings used by 70 named sites. Use the door register to distinguish the school hall and the market ATM.",
  },
  network: {
    topic: "National network · 1965–2025",
    title: "When did these facilities open?",
    lead: "Select an opening year or district. This view counts the 261 permanent health facilities still listed on 1 January 2026. Facilities that closed earlier are absent. The map cannot establish past service levels.",
  },
};
const art = {
  pyr: `<path fill="#f3be7c" stroke="none" d="M253 77a33 33 0 1 1 66 0Z"/>
    <path d="M9 85Q50 68 76 77T145 80 M209 83Q252 74 280 83T348 78" />
    <path d="M63 81H269L244 108H86Z" fill="#125958"/><path d="M94 81V62H123V40H191V62H233V81M117 40H200M158 40V18L181 25L158 29" fill="#fbf8ee"/>
    <path d="M111 62H222M137 49H148M163 49H174M113 71H123M141 71H151M169 71H179M197 71H207" stroke-width="4"/>
    <path d="M22 111Q39 105 56 111T90 111T124 111T158 111T192 111T226 111T260 111T294 111T328 111M69 121H132M158 121H251"/>`,
  marindi: `<circle cx="286" cy="50" r="36" stroke="none" fill="#f3be7c"/>
    <path d="M25 110H335M55 110V57H127V31H217V57H292V110" fill="#f8efd9"/>
    <path d="M47 57H127V110M116 31H227M217 110V57H300M137 110V77H208V110M166 78V110M179 78V110"/>
    <path d="M172 43V64M161 53H183" stroke-width="7" stroke="#a95433"/>
    <path d="M71 75H83M98 75H110M71 93H83M98 93H110M234 75H246M261 75H273M234 93H246M261 93H273" stroke-width="6"/>`,
  cyclone: `<path d="M58 67Q23 70 23 48Q24 27 48 32C54 6 87 5 100 22Q125 17 141 35Q164 60 133 67Z" fill="#dfebe4"/>
    <path d="M10 80H74Q91 80 90 91T69 96M103 80H127M162 26H231Q258 26 244 12M125 97H162"/>
    <path d="M188 111V71H310V111M158 112H339M171 71L248 34L325 71Z" fill="#f3be7c"/>
    <path d="M233 110V82H265V110M200 84H219V97H200ZM279 84H298V97H279ZM249 82V110"/>`,
};

function download(name, rows, columns = Object.keys(rows[0])) {
  const csv =
    [columns, ...rows.map((r) => columns.map((k) => r[k]))]
      .map((row) => row.map((v) => '"' + String(v).replaceAll('"', '""') + '"').join(","))
      .join("\r\n") + "\r\n";
  saveCSV(name + ".csv", csv);
}
function saveCSV(name, csv) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
for (const name of Object.keys(data.downloads)) {
  const option = document.createElement("option");
  option.value = name;
  option.textContent = words(name.slice(0, -4));
  $("#dataset").append(option);
}
$("#dataset").value = "changes.csv";
$("#saveTable").onclick = () => {
  const name = $("#dataset").value;
  saveCSV(name, data.downloads[name]);
};
const current = { name: "pyr", on: "", known: "", year: 2025, district: "all" };
for (const input of [$("#on"), $("#known")]) {
  input.min = data.first;
  input.max = data.last;
}
const valid = (d) =>
  /^\d{4}-\d\d-\d\d$/.test(d) &&
  d >= data.first &&
  d <= data.last &&
  !Number.isNaN(Date.parse(d)) &&
  new Date(d).toISOString().slice(0, 10) === d;
function remember() {
  const { name, on, known, year, district } = current;
  const query = new URLSearchParams(stories[name].steps ? { on, known } : { year, district });
  if (stories[name].steps && $("#site").value) query.set("site", $("#site").value);
  history.replaceState(null, "", "#" + name + "?" + query);
}

function contextCard(view, periods) {
  const { on, name, known } = current;
  const { state, ledger } = view;
  const find = (site, aspect) => state.find((r) => r.site_id === site && r.aspect === aspect);
  const record = (key) => ledger.find((r) => r.key === key);
  const duration = (key) => periods.find((r) => r.key === key)?.calendar_days;
  const answer = (headline, description, options = []) =>
    `<h3>${esc(headline)}</h3><p>${esc(description)}</p>` +
    (options.length
      ? `<div class="row">${options
          .map(([d, label]) => `<button data-review="${d}" aria-pressed="${d === known}">${label}</button>`)
          .join("")}</div>`
      : "");
  if (name === "cyclone" && on === "2025-02-14" && record("CY-002")) {
    const status = (site) => find(site, "clinic_service")?.value;
    const silent = state.filter((r) => r.aspect === "weekly_return" && r.value === "outstanding");
    const count = (value) => silent.filter((r) => status(r.site_id) === value).length;
    return answer(
      `${silent.length} weekly reports missing`,
      `Among those sites, ${count("open")} were listed as open, ${count("closed")} as closed and ${count(undefined)} had no confirmed status. Check Tamor's duty log under both reporting dates.`,
      [
        ["2025-02-14", "14 Feb · First return"],
        ["2025-02-16", "16 Feb · Review"],
      ],
    );
  }
  if (name === "cyclone" && on >= "2025-03-10" && on <= "2025-03-31" && record("CY-003")) {
    const reports = ledger.filter((r) => r.aspect === "february_return" && r.value === "received");
    const late = reports.filter((r) => r.effective > "2025-03-10").length;
    return answer(
      `${reports.length} of 6 monthly returns received`,
      `${reports.length - late} on time, ${late} late and ${6 - reports.length} still outstanding. A missing return leaves the number of visits unknown.`,
    );
  }
  if (name === "marindi" && on === "2024-01-01") {
    const r = find("PS-002", "appointment_slots");
    return answer(
      `${r?.value || "Unknown"} civil appointment slots`,
      "How much time did the registrar reserve for applicants? Keep 1 January fixed and compare the returns below.",
      [
        ["2024-01-01", "1 Jan"],
        ["2024-01-09", "9 Jan"],
        ["2024-01-16", "16 Jan"],
      ],
    );
  }
  if (name === "marindi" && on === "2025-08-18") {
    const refit = duration("MA-021");
    const slots = find("HF-002", "appointment_slots");
    return answer(
      refit ? `${slots.value} slots per staffed day` : "How many desks were available?",
      refit
        ? `By 18 August the register shows ${refit} calendar days of reduced capacity. Compare the desk log with the next day’s return. The bed count stays the same.`
        : "Compare two reporting dates for one hospital desk.",
      [
        ["2025-08-18", "18 Aug · Desk log"],
        ["2025-08-19", "19 Aug · Return"],
      ],
    );
  }
  if (name === "pyr" && on === "2022-10-28")
    return answer(
      "What would a power cut interrupt?",
      "Check the civil counter at Carrowen. The backup circuit and the date staff recorded it are separate facts.",
      [
        ["2022-10-28", "28 Oct · Desk log"],
        ["2022-11-02", "2 Nov · Return"],
      ],
    );
  if (name === "pyr" && on === "2026-02-09" && record("PY-007") && record("PY-008"))
    return answer(
      "Two services disrupted",
      "The ID team and the vaccine shipment have separate records. The nursing station’s daily hours and the civil counter’s next visit remain unconfirmed.",
    );
  if (name === "pyr" && on === "2026-02-23")
    return answer(
      record("PY-013")
        ? "The civil visit at PS-008 took place"
        : "Has the civil visit at PS-008 taken place?",
      record("PY-013")
        ? "The civil department allowed six intake slots. How many people actually arrived is unknown."
        : "A proposed session and a report that it happened are separate records.",
      [
        ["2026-02-23", "23 Feb · Visit"],
        ["2026-02-24", "24 Feb · Return"],
      ],
    );
  if (name === "pyr" && on === "2025-05-31") {
    return answer(
      find("HF-012", "task_light") ? "The light passed its test" : "Was the examination light working?",
      "Hold the equipment date at 31 May. Compare the original month-end extract with the next return.",
      [
        ["2025-05-31", "31 May"],
        ["2025-06-02", "2 June"],
      ],
    );
  }
  if (name === "pyr" && on === "2023-07-14") {
    return answer("Could the station use its radio?", "Check the repair log on two reporting dates.", [
      ["2023-07-14", "14 July"],
      ["2023-07-17", "17 July"],
    ]);
  }
  if (name === "cyclone" && on === "2025-02-11" && record("CY-001")) {
    return answer(
      "The hall has its own entrance",
      "The Atlas records the shelter opening. We still need a separate attendance record to say how many people stayed. School closure is unknown.",
    );
  }
  if (name === "marindi" && on === "2025-08-28" && record("MH-004"))
    return answer(
      "One building, two entrances",
      "The hall and its ATM have separate doors. Walking to the ATM, reaching the bank and withdrawing cash are three different tests.",
    );
  if (name === "marindi" && on === "2025-08-31")
    return answer(
      "Did the barrier come down in August?",
      "Compare the market entrance at month end with the council’s later return. The ATM has its own approach.",
      [
        ["2025-08-31", "31 Aug · At month end"],
        ["2025-09-02", "2 Sept · Review"],
      ],
    );
  if (name === "cyclone" && on === "2025-02-28") {
    const power = duration("HA-003"),
      freight = duration("HA-005");
    return answer(
      "Could the terminal accept freight?",
      power && freight
        ? `The register shows a freight pause of ${freight} calendar days and a power cut of ${power}. The scales require a separate check. Passenger sailings remain unknown.`
        : "Check the scales separately from the electricity supply. Passenger sailings remain unknown.",
      [
        ["2025-02-28", "28 Feb · Desk log"],
        ["2025-03-03", "3 Mar · Review"],
      ],
    );
  }
  if (name === "pyr" && on === "2026-02-24")
    return answer(
      "Has the paperwork reached Carrowen?",
      "The office records receipt separately from the visit. The packet gives no evidence that a specific birth was registered.",
      [
        ["2026-02-24", "24 Feb"],
        ["2026-02-25", "25 Feb"],
      ],
    );
  const events = state.filter((r) => r.kind === "event").length;
  return answer(
    day(on),
    `${events} same-day events and ${state.length - events} standing records. Evidence is limited to this study. Compare the day with a later reporting cutoff.`,
  );
}

function card(r, original) {
  const name = sites[r.site_id]?.name || "District reporting";
  const title =
    { power_loss: "If power fails", requires: "Requirements", id_intake: "ID intake" }[r.aspect] ||
    words(r.aspect);
  const prior = original.find((v) => v.site_id === r.site_id && v.aspect === r.aspect && v.kind === r.kind);
  const note =
    r.recorded > current.on
      ? `<p class="change-note">In the register on ${day(current.on)} · ${prior ? esc(words(prior.value)) : "No record yet"}</p>`
      : "";
  return `<article class="card ${r.kind}" data-key="${r.key}" data-site="${r.site_id}">
    <h4>${esc(name)}</h4><div class="kicker">${esc(title)} · ${r.kind === "event" ? "Event" : "Status"}</div>
    <div class="value">${esc(words(r.value).replaceAll("|", ", "))} <span class="unit">${esc(r.unit)}</span></div>
    ${note}<p>${esc(r.summary)}</p>${r.door_id ? `<p>Entrance · ${r.door_id}</p>` : ""}
    <div class="proof">${badge(r)} &nbsp; ${r.key} ${r.replaces ? " · Corrects " + r.replaces : ""}<br>
    Effective ${day(r.effective)} · Recorded ${day(r.recorded)}${r.until ? "<br>Check again on " + day(r.until) : ""}</div>
    </article>`;
}

function clinicTable(view) {
  const returns = view.ledger.filter((r) => r.aspect === "weekly_return");
  const show = current.name === "cyclone" && current.on < "2025-04-01" && returns.length;
  $("#triage").hidden = !show;
  if (!show) {
    $("#triage").replaceChildren();
    return;
  }
  const march = current.on >= "2025-03-01";
  const body = returns.map((row) => {
    const site = row.site_id;
    const status = (key) =>
      view.state.find((r) => r.site_id === site && r.aspect === key)?.value || "unknown";
    const service = status("clinic_service");
    const channel = status("reporting_channel");
    const receipt = view.ledger.find((r) => r.site_id === site && r.aspect === "february_return");
    const monthly = receipt
      ? day(receipt.effective)
      : view.ledger.some((r) => r.key === "CY-003")
        ? "Outstanding"
        : "Unconfirmed";
    return `<tr data-clinic="${site}"><td><button data-clinic-site="${site}" aria-pressed="${$("#site").value === site}">${esc(sites[site].place)}</button><small>${site}</small></td>
      <td data-label="Clinic" class="${service === "open" ? "good" : service === "closed" ? "flag" : ""}">${words(service)}</td>
      <td data-label="Channel">${words(channel)}</td><td data-label="14 Feb report">${words(row.value)}</td>
      ${march ? `<td data-label="Monthly receipt">${monthly}</td>` : ""}</tr>`;
  });
  $("#triage").innerHTML =
    `<table><caption>Six illustrative clinics · Status${march ? " and receipts" : ""} through ${day(current.on)}. Select a place to filter the evidence below.</caption>
     <thead><tr><th>Place</th><th>Clinic</th><th>Channel</th><th>14 Feb report</th>${march ? "<th>Monthly receipt</th>" : ""}</tr></thead>
     <tbody>${body.join("")}</tbody></table>`;
}

$("#triage").onclick = (e) => {
  const site = e.target.dataset.clinicSite;
  if (!site) return;
  $("#site").value = $("#site").value === site ? "" : site;
  renderFacts();
  $("#site").focus();
};

function describeSite(site) {
  const box = $("#operator");
  box.hidden = !site;
  box.replaceChildren();
  if (!site) return;
  const offers = data.offerings.filter((o) => o.site_id === site);
  const s = offers[0];
  const target = s.civil_office_site_id
    ? "Civil office " + s.civil_office_site_id
    : s.referral_site_id
      ? "Referral to " + s.referral_site_id
      : "";
  box.innerHTML = `<strong>${esc(s.operator_name)}</strong> · Directory on ${day(s.as_of)}<br>
    ${esc(s.site_services.replaceAll(",", ", "))} · ${esc(offers.map((o) => o.service).join(" · "))}${target ? " · " + esc(target) : ""}`;
}

function showPeriods(rows, prefix) {
  $("#durations").hidden = !rows.length;
  $("#spanNote").textContent =
    `Through ${day(current.on)} with records available by ${day(current.known)}. Count calendar dates, including weekends. The end date is the first day outside this period.`;
  const labels = { expiry: "Evidence expires", cutoff: "End of view", next_record: "Next record" };
  $("#periods").innerHTML = rows
    .slice()
    .reverse()
    .map(
      (r) =>
        `<tr data-period="${r.key}"><td>${esc(r.site_id)} · ${esc(words(r.aspect))}<small>${esc(words(r.value))} ${esc(r.unit)} · ${r.key}</small></td>
    <td>${day(r.effective)}</td><td>${day(r.until)}<small>${labels[r.limit]}</small></td>
    <td><b>${r.calendar_days} ${r.calendar_days === 1 ? "day" : "days"}</b><br>${badge(r)}</td></tr>`,
    )
    .join("");
  $("#savePeriods").onclick = () => download(prefix + "-periods", rows);
}

function showCards(rows, original) {
  const cards = $("#facts");
  const button = $("#expandFacts");
  cards.innerHTML =
    rows.map((r) => card(r, original)).join("") ||
    '<p class="empty">No active record at this cutoff. Earlier records may still appear in the evidence history below.</p>';
  const limit = 6;
  button.hidden = rows.length <= limit;
  function expand(all) {
    for (const [i, node] of Array.from(cards.children).entries()) node.hidden = !all && i >= limit;
    button.setAttribute("aria-expanded", all);
    button.textContent = all ? "Show first six records" : `Show all ${rows.length} records`;
  }
  button.onclick = () => expand(button.getAttribute("aria-expanded") !== "true");
  expand(false);
}

function renderFacts() {
  const { name, on, known } = current;
  $("#on").value = on;
  $("#known").value = known;
  $("#then").setAttribute("aria-pressed", on === known);
  $("#latest").setAttribute("aria-pressed", known === data.last);
  for (const button of document.querySelectorAll("[data-date]"))
    button.setAttribute("aria-pressed", button.dataset.date === on);
  const rows = data.changes.filter((r) => r.case === name);
  const view = recordAt(rows, on, known);
  const original = known > on ? recordAt(rows, on, on).state : [];
  const periods = recordedIntervals(view.ledger, on, known);
  const site = $("#site").value;
  const matches = (r) => !site || r.site_id === site;
  const state = view.state.filter(matches),
    available = view.available.filter(matches);
  const phase =
    on < data.opening ? "History" : on === data.opening ? "Opening snapshot" : "Optional scenario";
  $("#phase").textContent = phase + " · " + day(on);
  $("#phase").classList.toggle("scenario", on > data.opening);
  const superseded = new Set(available.map((r) => r.replaces));
  function order(r) {
    if (on === "2024-01-01" && r.site_id === "PS-002") return 0;
    if (on === "2025-02-14" && r.site_id === "HF-173" && r.aspect === "clinic_service") return 0;
    if (on === "2025-08-18" && r.site_id === "HF-002") return 0;
    if (on === "2025-02-28" && r.site_id === "TR-001") return 0;
    if (on === "2025-08-31" && r.aspect === "south_entrance") return 0;
    if (r.recorded > on) return 1;
    return r.effective === on && r.kind === "event" ? 2 : r.aspect === "clinic_service" ? 3 : 4;
  }
  state.sort(
    (a, b) => order(a) - order(b) || b.effective.localeCompare(a.effective) || a.key.localeCompare(b.key),
  );
  $("#prompt").innerHTML =
    (site ? '<div class="eyebrow">All sites in this exercise</div>' : "") + contextCard(view, periods);
  clinicTable(view);
  const prefix = `${name}-${site || "all"}-${on}-by-${known}`;
  describeSite(site);
  showCards(state, original);
  showPeriods(periods.filter(matches), prefix);
  $("#result").textContent = `${state.length} records for ${day(on)} · Known by ${day(known)}`;
  $("#trail").innerHTML = available
    .slice()
    .reverse()
    .map(
      (r) =>
        `<tr class="${superseded.has(r.key) ? "replaced" : ""}"><td>${day(r.effective)}</td><td>${day(r.recorded)}</td>
    <td>${esc(r.site_id || "Five districts")}<small>${esc(sites[r.site_id]?.name || "")}</small></td>
    <td>${esc(words(r.aspect))} · ${esc(words(r.value))} ${esc(r.unit)}
    <small>${esc(r.summary)}</small></td>
    <td>${badge(r)}<small>${r.key} ${superseded.has(r.key) ? " · Superseded" : ""}${r.replaces ? " · Replaces " + r.replaces : ""}</small></td></tr>`,
    )
    .join("");
  $("#download").onclick = () => download(prefix, state, Object.keys(data.changes[0]));
  remember();
}

function selectDate(on, known = on) {
  current.on = on;
  current.known = known;
  renderFacts();
  const button = $("#steps [aria-pressed=true]");
  if (button) $("#steps").scrollLeft = button.offsetLeft - $("#steps").offsetLeft - 10;
}

$("#steps").onclick = (e) => {
  const date = e.target.closest("[data-date]")?.dataset.date;
  if (date) {
    $("#site").value = "";
    selectDate(date);
  }
};
$("#prompt").onclick = (e) => {
  const date = e.target.dataset.review;
  if (date) {
    selectDate(current.on, date);
    $('#prompt [data-review="' + date + '"]')?.focus({ preventScroll: true });
  }
};
$("#site").onchange = renderFacts;
$("#then").onclick = () => selectDate(current.on);
$("#latest").onclick = () => selectDate(current.on, data.last);
for (const key of ["on", "known"]) {
  const input = $("#" + key);
  input.onchange = () => {
    if (!valid(input.value)) {
      input.value = current[key];
      return;
    }
    if (key === "on") selectDate(input.value);
    else selectDate(current.on, input.value);
  };
}

const types = {
  network: {
    hospitals: ["Hospitals", "#ac4128", 11],
    centres: ["Health centres", "#006959", 7.5],
    stations: ["Nursing stations", "#405d9b", 5],
  },
  buildings: {
    predates: ["Health facility older than building", "#ac4128", 9],
    linked: ["Other linked health facilities", "#006959", 8],
    other: ["Other buildings", "#405d9b", 6],
  },
};
$("#district").innerHTML =
  '<option value="all">All districts</option>' +
  data.districts.map((d) => `<option value="${d.code}">${esc(d.name)}</option>`).join("");

function network() {
  const { name, year, district } = current;
  const buildings = name === "buildings";
  const categories = types[name];
  const action = buildings ? "Built" : "Opened";
  const noun = buildings ? "buildings" : "facilities";
  const source = buildings ? data.buildings : data.facilities;
  const period = buildings ? "built_year" : "opening_year";
  const matches = (d) => district === "all" || d === district;
  $("#year").value = year;
  $("#yearLabel").textContent = year;
  $("#verb").textContent = action;
  $("#district").value = district;
  $("#legend").innerHTML = Object.values(categories)
    .map(([label, color]) => `<span><i style="background:${color}"></i>${label}</span>`)
    .join("");
  $("#mapHint").textContent = buildings
    ? "The dots mark current main entrances. The date describes the present building. Earlier occupants and moves are unknown."
    : "G2 boundaries and January 2026 locations. Dots can overlap. A register point is an approximate location.";
  const area = source.filter((s) => matches(s.district_code));
  const live = area.filter((s) => s[period] <= year);
  const marker = (s) => {
    const [, color, r] = categories[s.category];
    const [x, y] = s.xy;
    const id = buildings ? `data-building="${s.host_building_id}"` : `data-facility="${s.site_id}"`;
    return `<circle ${id} cx="${x}" cy="${y}" r="${r}" fill="${color}" stroke="#fff" stroke-width="1.6">
      <title>${esc(s.name)} · ${s[period]}</title></circle>`;
  };
  $("#map").innerHTML =
    `<svg viewBox="0 0 980 915" role="img" aria-label="${live.length} ${noun} by ${year}, in their January 2026 locations">
    ${data.districts.map((d) => `<path d="${d.path}" fill-rule="evenodd" fill="${matches(d.code) ? "#fff8dd" : "#e6e9db"}" stroke="#647d7b" stroke-width="1.8"><title>${esc(d.name)}</title></path>`).join("")}
    ${[...live]
      .sort((a, b) => categories[a.category][2] - categories[b.category][2])
      .map(marker)
      .join("")}
    <g fill="#34575c" text-anchor="middle" font-size="24"><text x="905" y="61">N</text><path d="M905 70L895 115L905 109L915 115Z"/></g></svg>`;
  const sum = (field) => live.reduce((n, r) => n + r[field], 0);
  $("#totals").innerHTML =
    `<span><b>${live.length} / ${area.length}</b> ${action} by ${year}</span>
      <span><b>${live.filter((s) => +s[period] === year).length}</b> ${action} that year</span>` +
    (buildings
      ? `<span><b>${sum("site_count")}</b> Sites today</span><span><b>${sum("entrances")}</b> Doors today</span>`
      : "");
  $("#columns").innerHTML = buildings
    ? "<th>Built</th><th>Building in 2026</th><th>Doors</th>"
    : "<th>Opened</th><th>Facility in 2026</th><th>Location</th>";
  $("#stock").innerHTML =
    [...live]
      .reverse()
      .map((s) =>
        buildings
          ? `<tr><td>${s.built_year}</td><td>${esc(s.name)}<small>${s.site_ids.split("|").join(" · ")}${s.opening_year ? " · Health site opened " + s.opening_year : ""}</small></td>
      <td>${s.entrances}<small>${s.entrances === 2 ? (s.site_ids === "SC-006" ? "School & shelter" : "Market & ATM") : "Main"}</small></td></tr>`
          : `<tr><td>${s.opening_year}</td><td>${esc(s.name)}<small>${s.site_id} · ${categories[s.category][0]}</small></td>
    <td>${esc(s.position)}<small>${esc(s.place_id)}</small></td></tr>`,
      )
      .join("") || '<tr><td colspan="3">No matching records in the opening register.</td></tr>';
  $("#facilityList").scrollTop = 0;
  let bars = "";
  const first = Number($("#year").min);
  for (let y = first; y <= 2025; y++) {
    const n = area.filter((s) => s[period] <= y).length;
    bars += `<button data-year="${y}" class="${y <= year ? "before" : ""}" aria-pressed="${y === year}" tabindex="-1"
      title="${y} · ${n} ${noun}" aria-label="${y}, ${n} ${noun}" style="height:${(100 * n) / Math.max(1, area.length)}%"></button>`;
  }
  $("#profile").innerHTML =
    `<div>${bars}</div><div class="axis"><span>${first}</span><span>2025</span></div>`;
  $("#saveNetwork").onclick = () =>
    download(
      `${noun}-${district}-${year}`,
      live,
      Object.keys(source[0]).filter((k) => k !== "xy"),
    );
  remember();
}
$("#profile").onclick = (e) => {
  if (e.target.dataset.year) {
    current.year = +e.target.dataset.year;
    network();
  }
};
$("#year").oninput = (e) => {
  current.year = +e.target.value;
  network();
};
$("#district").onchange = (e) => {
  current.district = e.target.value;
  network();
};

// The cancellation exercise has no path into the history or its filters.
function counterExercise(branch, requested) {
  const rows = data.counter.filter((r) => r.branch === branch);
  const step = Number.isInteger(requested) && requested >= 1 && requested <= rows.length ? requested : 1;
  const r = rows[step - 1];
  for (const button of document.querySelectorAll("[data-branch]")) {
    button.setAttribute("aria-pressed", button.dataset.branch === branch);
    button.onclick = () => counterExercise(button.dataset.branch, 1);
  }
  $("#stamp").textContent = day(r.recorded) + " · " + r.site_id + " · " + words(r.step);
  $("#role").textContent = r.role;
  $("#action").textContent = r.summary;
  $("#cancelDate").textContent = day(r.original_date);
  $("#review").textContent = words(r.review);
  $("#published").textContent = words(r.directory);
  $("#supply").textContent = words(r.booking);
  $("#free").textContent = r.available;
  $("#follow").textContent = r.follow_up;
  $("#proposal").textContent = r.replacement_date
    ? "Proposed visit · " + day(r.replacement_date)
    : "No replacement date yet";
  $("#tickets").innerHTML = Array.from({ length: r.capacity }, (_, i) => {
    if (i < r.rebooked) return '<span class="rebooked">✓</span>';
    if (i < r.rebooked + r.accepted) return '<span class="new">+1</span>';
    if (r.available) return '<span class="available">1</span>';
    return "<span>·</span>";
  }).join("");
  $("#places").textContent =
    `${r.released} of ${r.capacity} slots released · ${r.rebooked} rebooked · ${r.pending_prior} earlier bookings unresolved`;
  $("#requests").textContent = `${r.requests} new requests · ${r.accepted} accepted · ${r.declined} declined`;
  $("#stepLabel").textContent = `Step ${step} of ${rows.length}`;
  const slider = $("#stageIndex");
  slider.max = rows.length;
  slider.value = step;
  slider.oninput = () => counterExercise(branch, +slider.value);
  $("#previousStage").disabled = step === 1;
  $("#nextStage").disabled = step === rows.length;
  $("#previousStage").onclick = () => counterExercise(branch, step - 1);
  $("#nextStage").onclick = () => counterExercise(branch, step + 1);
  $("#saveExercise").onclick = () => download(r.trace + "-through-" + step, rows.slice(0, step));
  history.replaceState(null, "", "#counter?" + new URLSearchParams({ branch, step }));
}
$("#tryCounter").onclick = () => {
  show("counter");
  $("#exercise [aria-pressed=true]").focus();
};
$("#backToVisit").onclick = () => {
  show("pyr", new URLSearchParams({ on: "2026-02-23" }));
  $("#on").focus();
};

function show(name, args = new URLSearchParams()) {
  const story = stories[name];
  current.name = name;
  document.title = story.title + " · Solmara Atlas";
  for (const button of document.querySelectorAll("[data-case]"))
    button.setAttribute("aria-pressed", button.dataset.case === (name === "counter" ? "pyr" : name));
  $("#topic").textContent = story.topic;
  $("#title").textContent = story.title;
  $("#lead").textContent = story.lead;
  $("#sketch").innerHTML =
    `<svg viewBox="0 0 350 138" stroke="#24565a" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" fill="none">${art[name === "counter" ? "pyr" : name] || art.marindi}</svg>`;
  $("#exercise").hidden = name !== "counter";
  $("#tryCounter").hidden = name !== "pyr";
  $("#tables").hidden = $("#readingNotes").hidden = name === "counter";
  if (name === "counter") {
    $("#network").hidden = $("#cases").hidden = true;
    counterExercise(args.get("branch") === "refused" ? "refused" : "resumed", Number(args.get("step")));
    return;
  }
  $("#network").hidden = !!story.steps;
  $("#cases").hidden = !story.steps;
  if (!story.steps) {
    $("#year").min = name === "buildings" ? 1954 : 1965;
    const value = Number(args.get("year"));
    current.year = Number.isInteger(value) && value >= Number($("#year").min) && value <= 2025 ? value : 2025;
    current.district = data.districts.some((d) => d.code === args.get("district"))
      ? args.get("district")
      : "all";
    network();
    return;
  }
  $("#audit").open = false;
  $("#durations").open = false;
  const ids = [
    ...new Set(data.changes.filter((r) => r.case === name && r.site_id).map((r) => r.site_id)),
  ].sort();
  $("#site").innerHTML =
    '<option value="">All sites and reports</option>' +
    ids.map((id) => '<option value="' + id + '">' + id + " · " + esc(sites[id].name) + "</option>").join("");
  if (ids.includes(args.get("site"))) $("#site").value = args.get("site");
  $("#steps").innerHTML = story.steps
    .map(([date, label]) => `<button data-date="${date}"><time>${day(date)}</time>${label}</button>`)
    .join("");
  const on = valid(args.get("on")) ? args.get("on") : story.on;
  selectDate(on, valid(args.get("known")) ? args.get("known") : on);
}
function route() {
  const [name, query] = location.hash.slice(1).split("?");
  show(Object.hasOwn(stories, name) ? name : "pyr", new URLSearchParams(query));
}
document.querySelector("nav").onclick = (e) => {
  if (e.target.dataset.case) show(e.target.dataset.case);
};
window.addEventListener("hashchange", route);
route();
