// All content and names come from checked local training inputs.
const $ = (selector) => document.querySelector(selector);
const { days, answers, cases, cells, sites, tracker, files, locations, families, measures } = JSON.parse(
  $("#data").textContent,
);
const titles = { marindi: "One birth", dhis2: "DHIS2", opencrvs: "OpenCRVS", openspp: "OpenSPP" };
const state = {
  day: 0,
  mode: "health",
  report: 0,
  year: 2024,
  month: 2,
  step: 0,
  intake: false,
  replay: false,
  family: days[0].openspp.group,
  office: "HF-002",
  reply: "matched",
};
let page;
const date = (day) =>
  new Date(day + "T12:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
const escapeText = (val) =>
  String(val)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
function heading(label, title, body) {
  return `<div class="intro"><div><div class="eyebrow">${label}</div><h1>${title}</h1><p>${body}</p></div><div class="edition"><strong>Offline rehearsal</strong> Fictional data · No live connection</div></div>`;
}
const note = (text) => `<p class="callout">${text}</p>`;
const tabs = (options, active, key = "mode") =>
  `<div class="tabs">${Object.entries(options)
    .map(
      ([v, label]) => `<button data-${key}="${v}" aria-pressed="${v === String(active)}">${label}</button>`,
    )
    .join("")}</div>`;
const metrics = (items) =>
  `<div class="metrics">${items.map(([number, label]) => `<div><strong>${number.toLocaleString("en-GB")}</strong> <span>${label}</span></div>`).join("")}</div>`;
function table(head, rows) {
  return `<div class="table"><table><thead><tr>${head.map((h) => `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows.map(([id, label, ...data]) => `<tr${id ? ' id="' + id + '"' : ""}><th scope="row">${label}</th>${data.map((v, i) => `<td data-label="${head[i + 1]}">${v}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
function save(name, bytes) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([bytes], { type: "application/octet-stream" }));
  a.download = name.split("/").pop();
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
function downloads() {
  const names = Object.keys(files)
    .filter((name) => name.startsWith(page + "/"))
    .sort();
  return `<section class="files"><h3>Files for this exercise</h3><div class="actions"><label>Full file, all dates<select id="file">${names.map((name) => `<option value="${name}" ${name.endsWith("/README.md") ? "selected" : ""}>${name.split("/")[1]}</option>`).join("")}</select></label><button id="get">Download file ↓</button></div><p class="note">Start with README.md. Only load the supported inputs into a private training instance. Downloads include the whole file even when you select one day.</p></section>`;
}
const icons = [
  '<path d="M9 3h6v6h6v6h-6v6H9v-6H3V9h6Z"/>',
  '<path d="M5 3h10l4 4v14H5Z M14 3v5h5 M9 11h6 M9 15h4"/>',
  '<path d="M2 11 12 3l10 8M5 10v11h14V10M10 21v-6h4v6"/>',
];
function card(i, label, title, desc, lines) {
  const link = Object.keys(titles)[i + 1];
  return `<article><div class="row"><div><div class="label">${label}</div><h3>${titles[link]}</h3></div><div class="symbol"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">${icons[i]}</svg></div></div><h2>${title}</h2><p class="base">${desc}</p><div class="facts">${lines.map((line) => "<p>" + line + "</p>").join("")}</div><a href="#${link}">Explore ${titles[link]} →</a></article>`;
}
function check() {
  const opts = {
    matched: "Authorised match",
    unavailable: "Service unavailable",
    unmatched: "No match",
    refused: "Purpose refused",
    fifth_birthday: "Different child turning five",
  };
  return `<section class="panel split"><div class="stack"><div class="label">Optional exchange · 24 March</div><h2>What may the civil office confirm?</h2><p>For child support intake, ask only whether the child is registered and under five. The welfare office still decides what happens next.</p><label>Test outcome<select id="answer">${Object.entries(
    opts,
  )
    .map(
      ([key, title]) => `<option value="${key}" ${state.reply === key ? "selected" : ""}>${title}</option>`,
    )
    .join(
      "",
    )}</select></label><p class="note">${state.reply === "fifth_birthday" ? "This boundary test uses a different child. Today is their fifth birthday." : state.reply === "matched" ? "This example assumes the welfare office has permission to ask." : "No facts returned. Do not record a negative answer or make a decision."}</p></div><div class="stack"><h3>Illustrative response</h3><pre id="reply">${JSON.stringify(answers[state.reply], null, 2)}</pre><small>These test responses are independent of the draft. No service is contacted.</small></div></section>`;
}
function marindi() {
  const { day: i } = state;
  const { date: when, dhis2: h, opencrvs: c, openspp: s } = days[i];
  const recent = h.events.at(-1);
  const prompts = [
    [
      "Opening",
      "Who lives in Marindi?",
      "Start with Elvessa Corgan’s household in the January registry. Each service holds a different part of the story.",
    ],
    [
      "Clinic",
      "The first visit",
      "Elvessa visits the community health centre. Which records should change outside the clinic?",
    ],
    [
      "Delivery",
      "One birth at the hospital",
      "The hospital records Nela’s delivery and sends a notification. Can the registrar confirm receipt?",
    ],
    [
      "Follow-up",
      "Has the birth been registered?",
      "Check what the hospital sent and what the registrar can establish today.",
    ],
    [
      "Registration",
      "The civil office records the birth",
      "Check the household count. Registration alone does not add a member to the welfare registry.",
    ],
    [
      "Intake",
      "Nela joins the household",
      "The welfare office records intake. Can a civil check settle the programme decision?",
    ],
    [
      "Child visit",
      "Whose visit is this?",
      "It is Nela’s six-week visit. Keep the child’s clinical record separate from her mother’s.",
    ],
  ];
  const [_, title, detail] = prompts[i];
  return (
    heading(
      "Marindi · January to April 2026",
      "One birth, three services",
      "Follow Elvessa’s family through health care, civil registration and social protection. Choose a day to see what each office can establish.",
    ) +
    `<div class="dates" role="group" aria-label="Story date">${days.map((d, k) => `<button data-day="${k}" aria-pressed="${k === i}">${date(d.date)}<span>${prompts[k][0]}</span></button>`).join("")}</div>
 <div class="row focus"><div aria-live="polite"><div class="label">Step ${i + 1} of 7 · ${date(when)} 2026</div><h2>${title}</h2><p>${detail}</p></div><div class="actions"><button id="prev" ${i ? "" : "disabled"}>← Back</button><button class="dark" id="next" ${i === 6 ? "disabled" : ""}>Next step →</button></div></div>
 <section class="cards" id="roles" aria-label="Agency records">
 ${card(0, "Health worker", recent ? recent.action : "No visit yet", recent ? escapeText(sites[recent.site]) + " · " + recent.site + ". " + (i === 6 ? "The child has a separate record." : h.births ? "Both entries describe the same delivery." : "The contact belongs to Elvessa.") : "The clinical timeline starts with the mother’s first visit in this exercise.", [recent ? date(recent.date) + " · " + recent.sources.join(" + ") : "Mother · P-001", h.births ? "1 birth · BIRTH-01" : "0 births in this case"])}
 ${card(1, "Registrar", c.registered ? "Birth registered" : c.notification ? "Notification sent" : "No notification", c.registered ? "Marindi Civil Registration Office recorded the birth. The number is unspecified." : c.notification ? "The hospital sent the notice. This does not establish that the office received it." : "The civil office has no birth record for this case.", [c.registered ? "17 Mar · " + c.office + " · " + c.source : c.notification ? "12 Mar · HF-002" : "No declaration shown", c.notification ? "Receipt unknown" : "0 registrations"])}
 ${card(2, "Welfare officer", s.members + " members", s.drafts ? "Nela has joined the Corgan household. The Child Support Grant membership is still in draft." : "The January register lists four people in Elvessa’s household. No intake has changed it.", [s.group + " · " + s.people + " people in sample", s.drafts ? "1 draft · 0 payments" : "0 drafts · 0 payments"])}
 </section>
 <div class="rail"><button id="save">Save this day’s records ↓</button><small>Combined presenter notes · Selected day only</small></div>` +
    (when === answers.matched.as_of ? check() : "")
  );
}
const fromFile = (name) => cells.filter((x) => x.file === name + ".json");
const byField = (data, key) => data.filter((x) => x.code === "XS_" + key);
const total = (data, key) => byField(data, key).reduce((sum, x) => sum + Number(x.value), 0);
function health() {
  const all = fromFile("health");
  const current = all.filter((x) => x.period === "20260101");
  const hospital = all.filter((x) => x.site_id === "HF-002");
  return `<section class="panel" id="health"><div class="label">1 January 2026 · National directory</div><h2>What could the facilities provide?</h2>
 ${metrics([
   [new Set(current.map((x) => x.site_id)).size, "health sites"],
   [total(current, "BEDS"), "installed beds"],
   [total(current, "NURSES"), "nurses listed"],
   [total(current, "MIDWIVES"), "midwives listed"],
 ])}
 <h3>Marindi District Hospital · HF-002</h3>
 <p>In August 2025 the desk offered fewer appointment slots. Compare desk slots with the separate observations of bed capacity.</p>
 ${table(
   ["Date", "Reported measure", "Capacity"],
   hospital.map((x) => {
     const p = x.period;
     const day = p.slice(0, 4) + "-" + p.slice(4, 6) + "-" + p.slice(6);
     return ["", date(day) + " " + p.slice(0, 4), escapeText(measures[x.code]), x.value];
   }),
 )}
 ${note("These figures describe capacity. No staff rota, attendance or treatment outcome is implied.")}</section>`;
}
function school() {
  const data = fromFile("education").filter((x) => x.period === state.year + "0101");
  const chosen = (id) => data.filter((x) => x.site_id === id);
  return `<section class="panel"><div class="row"><div><div class="label">Education · January snapshots</div><h2>Who gains a classroom on Pyr?</h2></div>
 <label>School year<select id="year">${Array.from({ length: 12 }, (_, i) => 2015 + i)
   .map((y) => `<option ${state.year === y ? "selected" : ""}>${y}</option>`)
   .join("")}</select></label></div>
 <p>Compare 2023 with 2024. The exercise assigns 30 seats to each equipped room per shift.</p>
 ${["SC-005", "SC-001"]
   .map((id) => {
     const here = chosen(id),
       p = total(here, "PRIMARY"),
       s = total(here, "LOWER");
     return `<h3>${escapeText(sites[id])} · ${id}</h3>
  <div class="bar" aria-hidden="true"><span style="flex:${p}">${p}</span>${s ? `<span style="flex:${s}">${s}</span>` : ""}</div>
  <p>${total(here, "ROOMS")} rooms · ${p} primary seats · ${s} lower secondary seats · ${p + s} total seats per shift</p>`;
   })
   .join("")}
 ${note("One room moved from primary to lower secondary at Pyr. The two levels share a site. Seats tell us neither enrolment nor attendance.")}</section>`;
}
function storm() {
  const report = state.report,
    monthly = report === 2;
  const rows = fromFile(["cyclone-first", "cyclone-corrected", "cyclone-monthly"][report]);
  const clinics = [...new Set(rows.map((r) => r.site_id))];
  const display = (group, key, yes, no) => {
    const cell = byField(group, key)[0];
    return !cell ? '<span class="unknown">Unknown</span>' : cell.value === "1" ? yes : no;
  };
  return `<section class="panel"><div class="label">2025 cyclone · Carrowen district</div><h2>Did a missing report mean the clinic closed?</h2>
 ${tabs(["14 Feb · First report", "16 Feb · Correction", "31 Mar · Monthly review"], report, "report")}
 <p>${monthly ? "February reports were due on 10 March. Read the district’s record as of 31 March." : "These six clinics describe the same day, 14 February. Only the date of the review changes."}</p>
 ${table(
   monthly ? ["Clinic", "February return"] : ["Clinic", "Service", "Channel", "Weekly return"],
   clinics.map((id) => {
     const group = rows.filter((x) => x.site_id === id);
     return [
       id,
       escapeText(sites[id]) + "<small>" + id + "</small>",
       ...(monthly
         ? [display(group, "ON_TIME", "On time", display(group, "LATE", "Late", "Outstanding"))]
         : [
             display(group, "OPEN", "Open", "Closed"),
             display(group, "CHANNEL", "Available", "Down"),
             display(group, "WEEKLY", "Received", "Outstanding"),
           ]),
     ];
   }),
 )}
 ${note(["Five weekly returns are missing. Tamor appears closed. Which entries are still unknown?", "Tamor was open but could not report. Of the five missing returns, three clinics were open without a working channel, one was closed and one remains unknown.", "Three reports were on time, two arrived late and one is outstanding. This monthly return is separate from the weekly check."][report])}</section>`;
}
function care() {
  return `<section class="panel"><div class="label">Optional Tracker exercise · 2026</div><h2>One delivery, two participants</h2>
 <p>Load the three steps in order. Record the delivery on the mother’s enrollment. The hospital starts a separate enrollment for the baby.</p>
 ${table(
   ["Date", "Event", "Participant", "Site", "Event UID"],
   tracker.map((x) => [
     "",
     date(x.occurredAt.slice(0, 10)),
     x.reference + "<small>" + x.source_ids.replace("|", " + ") + "</small>",
     x.subject === "P-001" ? "Mother" : "Child",
     x.site,
     "<code>" + x.event + "</code>",
   ]),
 )}
 ${note("The March child reference matches the April participant in the readback file. No relationship record or clinical data is sent to another system.")}</section>`;
}
function climate() {
  const values = fromFile("islands-climate");
  const stations = {
    "HF-012": "Pyr Village",
    "HF-004": "Carrowen Harbour",
    "HF-011": "Nor Village",
    "HC-001": "Marindi",
  };
  const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const month = state.month;
  const point = (id, field, n) =>
    values.find((x) => x.site_id === id && x.code === "XS_" + field && Number(x.period.slice(-2)) === n)
      .value;
  const rain = monthNames.map((_, i) => Number(point("HF-012", "RAIN_MM", i + 1)));
  const visits = fromFile("islands-service");
  return `<section class="panel"><div class="row"><div><div class="label">1995–2014 · Typical months</div><h2>When is Pyr wettest?</h2></div><label>Compare places in<select id="month">${monthNames.map((name, i) => `<option value="${i + 1}" ${i + 1 === month ? "selected" : ""}>${name}</option>`).join("")}</select></label></div>
    <p>Monthly rainfall in Pyr Village, in millimetres. Select a month to compare four places.</p>
    <div class="rain" role="group" aria-label="Typical monthly rainfall on Pyr">${rain.map((value, i) => `<button data-month="${i + 1}" aria-label="${monthNames[i]} · ${value} mm" aria-pressed="${i + 1 === month}"><span style="height:${(value * 100) / Math.max(...rain)}px"></span>${monthNames[i]}</button>`).join("")}</div>
    ${table(
      [monthNames[month - 1] + " · Place", "Reference site", "Rainfall (mm)", "Mean temperature (°C)"],
      Object.entries(stations).map(([id, name]) => [
        "",
        name,
        id,
        point(id, "RAIN_MM", month),
        point(id, "TEMP_C", month),
      ]),
    )}
    ${note("These are simulated place averages. DHIS2 uses 2024 to display the twelve months. They cannot explain a cancelled crossing or reconstruct the 2025 cyclone.")}</section>
    <section class="panel"><div class="label">Pyr · Service records in 2026</div><h2>What reached the island?</h2>
    ${table(
      ["Date", "Evidence", "Recorded occurrence"],
      visits.map((x) => [
        "",
        date(x.period.slice(0, 4) + "-" + x.period.slice(4, 6) + "-" + x.period.slice(6)),
        x.code === "XS_CARGO_HELD" ? "E-157" : "E-164",
        x.code === "XS_CARGO_HELD"
          ? "Vaccine cargo stayed at Carrowen Harbour."
          : "A team made a catch-up vaccination visit.",
      ]),
    )}
    <p>There is no receipt linking the February shipment to the April visit. Leave the delivery date and number of doses unknown.</p></section>`;
}
function dhis() {
  return (
    heading(
      "DHIS2 · Service reporting",
      "Read the service record",
      "Compare facilities, classrooms, typical weather and cyclone reports. Use the separate Tracker exercise for the family’s clinical contacts.",
    ) +
    tabs(
      {
        health: "Health",
        school: "Education",
        storm: "Cyclone",
        climate: "Climate & islands",
        care: "Tracker",
      },
      state.mode,
    ) +
    { health, school, storm, climate, care }[state.mode]()
  );
}
function pyr() {
  const { step: i } = state;
  const p = cases.pyr;
  const s = p.steps[i];
  const labels = [
    "Save offline",
    "Send after reconnecting",
    "Retry the first submission",
    "Check the worker’s role",
    "Correct the spelling",
    "Retry the correction",
    "Review at Carrowen",
  ];
  return `<section class="panel"><div class="label">Pyr · Fictional home birth · ${p.case_ref}</div>
 <h2>One declaration across a broken connection</h2>
 <p>The visiting team at ${p.visiting_site} reports to ${p.office} in Carrowen. This example places the birth at home in Pyr Village (${p.commune_code}). Verify the test mandate covers Pyr before any action.</p>
 <div class="focus row"><div aria-live="polite"><div class="label">Step ${i + 1} of 7 · ${s.actor === p.worker ? "Field worker" : "Registrar"} ${s.actor}</div><h2>${labels[i]}</h2><p>${escapeText(s.result)} ${s.before ? s.before + " → " + s.after : ""}</p></div><div class="actions"><button id="backward" ${i ? "" : "disabled"}>← Back</button><button class="dark" id="forward" ${i === 6 ? "disabled" : ""}>Next step →</button></div></div>
 <h3>${s.declarations} declaration${s.declarations === 1 ? "" : "s"} · Version ${s.version} · 0 registrations</h3>
 <p>${s.operation ? "Operation " + s.operation + ". " : ""}${i === 3 ? "Permission to declare does not give the worker permission to register." : i === 6 ? "The registrar sees both versions. Stop here before any decision." : "An identical retry should return the existing record. A change to the spelling is a new version."}</p>
 ${note("A separate tabletop case. No scheduled boat, visit, opening day or successful registration is assumed.")}</section>`;
}
function directory() {
  const selected = locations.find((x) => x.site_id === state.office);
  const admin = selected.commune_code;
  const office = locations.find((x) => x.site_id === selected.reporting_office);
  const roles = { health: "Health facility", counter: "Civil office", visiting: "Visiting counter" };
  const point =
    selected.position === "entrance"
      ? "Entrance linked to " + selected.door_id
      : selected.position === "centre"
        ? "Settlement centre used as a travel proxy"
        : "Outreach visit only";
  return `<section class="panel"><div class="label">1 January 2026 · Location directory</div>
 <h2>Which site should the clerk select?</h2><p>Try the hospital and office in Marindi, then compare the visiting counter on Pyr with its reporting office in Carrowen.</p>
 <div class="actions">${["HF-002", "PS-002", "PS-008", "PS-004"].map((key) => `<button data-office="${key}" aria-pressed="${key === state.office}">${key}</button>`).join("")}</div>
 <label>Find an Atlas site<select id="office">${Object.entries(roles)
   .map(
     ([role, label]) =>
       `<optgroup label="${label}">${locations
         .filter((x) => x.role === role)
         .map(
           (x) =>
             `<option value="${x.site_id}" ${x === selected ? "selected" : ""}>${x.site_id} · ${escapeText(x.name)}</option>`,
         )
         .join("")}</optgroup>`,
   )
   .join("")}</select></label>
 <div class="stack" id="match" aria-live="polite">
 <h3>${escapeText(selected.name)} · ${roles[selected.role]}</h3>
 ${table(["Place", "Commune", "OpenCRVS seed ID", "DHIS2 unit"], [["", selected.place_id, admin, selected.seed_id || "No permanent site", selected.dhis2 || "Outside health reporting"]])}
 <p>${point}.</p>
 ${note(office ? `This team reports to ${escapeText(office.name)} (${office.site_id}) in ${office.commune_code}. Verify the registrar’s authority in ${admin} separately. Do not select the counter as a home birthplace.` : "Core assigns its own UUID. Match it using the external ID and parent in the current training system. A location alone grants no permission to act.")}
 </div></section>`;
}
function roster() {
  const h = families[state.family];
  const list = h.members.map((x) => ["", escapeText(x.name), x.id, "January register"]);
  if (state.family === days[0].openspp.group && state.intake)
    list.push(["", escapeText(cases.marindi.birth.child), "Unassigned", "24 March intake"]);
  return `<section class="panel"><div class="row"><h2>Household members</h2><label>Choose a group<select id="family">${Object.entries(
    families,
  )
    .map(
      ([id, f]) =>
        `<option value="${id}" ${state.family === id ? "selected" : ""}>${id} · ${escapeText(f.place)}</option>`,
    )
    .join("")}</select></label></div>
 <div id="roster" class="stack" aria-live="polite"><h3>${escapeText(h.place)} · ${state.family}</h3>
 ${table(["Member", "Atlas person ID", "Source"], list)}</div>
 <p class="note">This sample contains only the nine named households. The intake action always concerns the Corgan household.</p></section>`;
}
function civil() {
  const m = cases.marindi;
  return (
    heading(
      "OpenCRVS · Birth registration",
      "From notification to review",
      "Rehearse the Marindi declaration or try a lost reply on Pyr. The CSVs supply locations and annual statistics. The case prompts are separate.",
    ) +
    tabs(
      { marindi: "Marindi birth", pyr: "Pyr offline declaration", directory: "Location directory" },
      state.mode,
    ) +
    (state.mode === "directory"
      ? directory()
      : state.mode === "pyr"
        ? pyr()
        : `<section class="panel"><div class="label">Marindi · ${m.case_ref}</div>
 <h2>What did the registrar receive?</h2>
 ${table(
   ["Date in 2026", "Office", "Record available"],
   [
     [
       "",
       date(m.birth.date),
       "Hospital · " + m.birth.site_id,
       "One birth and outgoing notification · " + m.birth_ref,
     ],
     ["", "16 Mar", "Civil office", "Receipt unknown. No registration shown."],
     [
       "",
       date(m.registration.date),
       "Registrar · " + m.registration.office,
       "Registered in the story · " + m.registration.source_id,
     ],
   ],
 )}
 <p>Choose the hospital as the place of birth. P-001 identifies Elvessa. The civil office records the registration. The story gives no number for the certificate.</p>
 ${note("The reference form requires a value for child.gender. The source leaves it unspecified. Stop at required fields with no evidence. Never submit the exercise as a vital event.")}</section>
 <section class="panel"><h3>Location check</h3>${metrics([
   [82, "areas below country"],
   [261, "health facilities"],
   [22, "permanent offices"],
   [3, "visiting counters excluded"],
 ])}
 <p>Keep the Atlas site ID when matching records. The registry assigns its own identifiers. The visiting counters belong to permanent offices.</p></section>`)
  );
}
function welfare() {
  const s = days[state.intake ? 5 : 0].openspp;
  return (
    heading(
      "OpenSPP · Social protection",
      "The Corgan household",
      "Compare the January register with the intake desk on 24 March. Rehearse a repeat visit without adding a second child.",
    ) +
    `<section class="panel"><div class="label">Marindi · ${s.group} · 2026.8-P2</div>
 <div aria-live="polite" class="stack"><h2>${state.intake ? "24 March · One draft membership" : "1 January · Four household members"}</h2>
 <h3>${s.people} people in ${s.groups} households across six settlements</h3>
 ${metrics([
   [s.members, "Corgan household members"],
   [s.drafts, "draft memberships"],
   [s.awards, "awards"],
   [s.payments, "payments"],
 ])}
 <p>${state.replay ? "<strong>Same draft reopened.</strong> No additional child or membership was created." : ""}</p>
 <p>${state.intake ? "Nela is now the fifth member. Her Child Support Grant membership stays in Draft." : "In the OpenSPP wizard choose January Household. Registration on 17 March does not automatically change household membership."}</p></div>
 <div class="actions"><button id="intake" class="dark">${state.intake ? "Repeat March Intake" : "March Intake"} →</button><button id="restart">Restart walkthrough</button></div>
 ${note("In the training database stop at Draft. Leave Verify Eligibility and Enroll untouched. The walkthrough can restart here. In OpenSPP, January reopens the current record and cannot rewind March.")}</section>
 ${roster()}
 <section class="panel"><h3>Choose the same edition for both steps</h3><p>Use the 2026.8-P2 option in the Solmara Demo wizard. The earlier 2026.4 sample has 22 people in eight households. Replay it in a different database.</p></section>`
  );
}
const screens = { marindi, dhis2: dhis, opencrvs: civil, openspp: welfare };
function render(key) {
  const output = $("main");
  const selected = $("#file")?.value;
  output.innerHTML = screens[page]() + (page === "marindi" ? "" : downloads());
  if (selected?.startsWith(page + "/")) $("#file").value = selected;
  if (key) $(key)?.focus({ preventScroll: true });
}
function route() {
  const [hash, detail] = location.hash.slice(1).split("/");
  page = Object.hasOwn(screens, hash) ? hash : "marindi";
  state.mode = page === "dhis2" ? "health" : "marindi";
  if (page === "dhis2" && ["health", "school", "climate", "storm", "care"].includes(detail))
    state.mode = detail;
  if (page === "opencrvs" && ["marindi", "pyr", "directory"].includes(detail)) state.mode = detail;
  if (page === "marindi" && days.some((item) => item.date === detail))
    state.day = days.findIndex((item) => item.date === detail);
  document.title = titles[page] + " · Solmara Atlas";
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.hash === "#" + page) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  render();
  window.scrollTo(0, 0);
}
$("main").addEventListener("click", (ev) => {
  const b = ev.target.closest("button");
  if (!b || b.disabled) return;
  const { id, dataset: d } = b;
  if (id === "save") {
    const item = days[state.day];
    return save("marindi-" + item.date + ".json", JSON.stringify(item, null, 2) + "\n");
  }
  if (id === "get") return save($("#file").value, files[$("#file").value]);
  if (id === "next" || id === "prev") state.day += id === "next" ? 1 : -1;
  if (id === "forward" || id === "backward") state.step += id === "forward" ? 1 : -1;
  if (id === "restart" || id === "intake") {
    state.replay = state.intake && id === "intake";
    state.intake = id === "intake";
    state.family = days[0].openspp.group;
  }
  if (d.office) state.office = d.office;
  if (d.month != null) state.month = Number(d.month);
  if (d.day != null) state.day = Number(d.day);
  if (d.mode) state.mode = d.mode;
  if (d.report != null) state.report = Number(d.report);
  if (days[state.day].date !== answers.matched.as_of) state.reply = "matched";
  let key = id ? "#" + id : "[data-" + Object.keys(d)[0] + "='" + Object.values(d)[0] + "']";
  if (id === "next" && state.day === 6) key = "#prev";
  if (id === "prev" && state.day === 0) key = "#next";
  if (id === "forward" && state.step === 6) key = "#backward";
  if (id === "backward" && state.step === 0) key = "#forward";
  render(key);
});
$("main").addEventListener("change", ({ target }) => {
  if (target.id === "year") state.year = Number(target.value);
  else if (target.id === "month") state.month = Number(target.value);
  else if (target.id === "family") state.family = target.value;
  else if (target.id === "office") state.office = target.value;
  else if (target.id === "answer") state.reply = target.value;
  else return;
  render("#" + target.id);
});
window.addEventListener("hashchange", route);
route();
