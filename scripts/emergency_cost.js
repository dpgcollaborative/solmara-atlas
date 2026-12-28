// Use the same selected path, profile and time as Service access. K1 can wait
// for a full session and a return. Only complete itineraries have a full price.
const costs = library[slug].cost;
const moneyText = {
  cyclone: {
    title: "Who can pay for an extra night?",
    intro:
      "A detour can leave too little time at the clinic. Compare leaving earlier with a free room for the night. All amounts are hypothetical stelo (XSL).",
    question:
      "If the crossing reopens late, who can wait for the next clinic session? Can an earlier departure replace the need for lodging?",
    blocked:
      "The inspection closures interrupt the route. Try Clear one crossing. Paying a fare alone cannot open the road.",
  },
  drought: {
    title: "What does a free walk cost?",
    intro:
      "Test a briefing at the market. Compare the bus fare with a missed shift on foot. The seed pickup in the exercise happens elsewhere. Amounts in XSL.",
    question:
      "Try the 15:00 trip. Does a voucher help if there is no ride? The cost model assumes a later market session. A one-off briefing could be missed entirely.",
    blocked:
      "Try Improve local paths. Restoring transport alone leaves the wheelchair route to the market entrance blocked.",
  },
  ash: {
    title: "Who can pay before the ferry leaves?",
    intro:
      "Test a bank visit from Pyr. Compare a fare voucher with a refund after returning home. No withdrawal or benefit is assumed. Amounts in XSL.",
    question:
      "Try taking a companion, then leave at 10:00. A fare voucher covers one passenger. Who pays for the second ticket and a possible night away?",
    blocked:
      "Try Resume sailings. The wheelchair example still faces a barrier at the home. Neither a fare voucher nor a refund makes the crossing available.",
  },
  slope: {
    title: "How far can we price this journey?",
    intro:
      "The hall needs a separate opening decision. Use the harbour stop to price a different round trip that ends before the hall. Amounts in XSL.",
    question:
      "Could a team meet residents closer to home? The 10-hour limit tests a search assumption. It is not a suggested walking duration or an evacuation plan.",
    blocked:
      "Keep the route and the opening decision separate. Compare the rainy day or reopening with a 10-hour regional walking limit. The stop test excludes the last leg to the school.",
  },
}[slug];
const moneySelect = (id, label, items) => {
  for (const [key, title] of items) element("option", $(id), title).value = key;
  $(id).value = label;
};
moneySelect(
  "#means",
  slug === "drought" ? "pocket" : "limited",
  costs.budgets.map((b) => [b.id, b.label]),
);
moneySelect(
  "#support",
  "none",
  Object.entries(costs.policies).map(([k, v]) => [k, v.label]),
);
$("#targetControl").hidden = slug !== "slope";
$("#exploreCost").onclick = () => setMode(true, true, true);
$("#inspectRoute").onclick = () => setMode(true);
for (const id of ["#party", "#support", "#means", "#costTarget"]) $(id).onchange = updateAccess;
$("#tryHarbour").onclick = () => {
  $("#costTarget").value = "stop";
  $("#traveller").value = "walk";
  timeChoice.value = "alt";
  active = "response";
  updateAccess();
  $("#costHeadline").scrollIntoView({ block: "center" });
};
function costTrip(stage) {
  return costs.journeys[
    $("#costTarget").value + "/" + stage + "/" + $("#traveller").value + "/" + timeChoice.value
  ];
}
function chosenBudget() {
  return costs.budgets.find((b) => b.id === $("#means").value);
}
function assess(plan, budget) {
  if (!plan)
    return {
      test: "unpriced",
      gap: null,
      balance: null,
      need: null,
      total: null,
      net: null,
      lost: null,
    };
  const gap = Math.max(0, plan.need - budget.cash);
  const balance = budget.opening + budget.income - budget.spending - plan.total;
  return { ...plan, gap, balance, test: balance < 0 ? (gap ? "both" : "month") : gap ? "cash" : "fits" };
}
function problem(trip) {
  return trip.status === "outbound_unavailable"
    ? statusText[trip.access]
    : {
        activation_unknown: "Hall activation unknown",
        no_return: "No return found",
        no_visit: "No full visit",
      }[trip.status];
}
function partyFare(t, one) {
  return t.outward === null ? null : t.outward * (one ? 1 : 2);
}
function priceCard(btn, name) {
  const t = costTrip(name),
    plan = t.plans?.[$("#party").value][$("#support").value];
  btn.classList.toggle("fail", !plan);
  element("strong", btn, plan ? "XSL " + num(plan.need) : problem(t));
  if (plan) {
    element(
      "small",
      btn,
      "Needed up front · " + (t.nights ? t.nights + " night" + (t.nights === 1 ? "" : "s") : "Same day"),
    );
    element("small", btn, "Cost with lost pay · " + num(plan.total));
  } else element("small", btn, "Round trip unpriced");
}
const costLabels = { cash: "Cash short", month: "Month short", both: "Both short", fits: "Fits both" };
function cashSummary(result) {
  if (result.test === "fits")
    return "This trip fits both limits. XSL " + num(result.balance) + " remains at month-end.";
  const missing = [];
  if (result.gap) missing.push("XSL " + num(result.gap) + " short before returning home");
  if (result.balance < 0) missing.push("XSL " + num(-result.balance) + " short at month-end");
  return missing.join(" · ") + ".";
}
function tableBody(id, head) {
  const table = $(id);
  table.replaceChildren();
  row(element("thead", table), head, "th");
  return element("tbody", table);
}
function compareRow(section, select, id, title, values) {
  const line = row(section, ["", ...values]);
  const button = element("button", line.cells[0], title);
  const current = $(select).value === id;
  button.setAttribute("aria-pressed", String(current));
  line.classList.toggle("current", current);
  button.onclick = () => {
    $(select).value = id;
    updateAccess();
    $(select === "#means" ? "#budgetTable .current button" : "#policyTable .current button").focus({
      preventScroll: true,
    });
  };
  return line;
}
function debt(cell, flag) {
  cell.classList.toggle("debt", flag);
}
function costTables(plans, budget, policy, plan) {
  $("#policyNote").textContent =
    budget.label +
    " · " +
    num(budget.cash) +
    " available now, " +
    num(budget.opening + budget.income - budget.spending) +
    " left after regular bills. Select a row to test one change.";
  let body = tableBody("#policyTable", ["Help", "Need", "Gap", "Month-end"]);
  for (const [id, help] of Object.entries(costs.policies)) {
    const p = assess(plans[id], budget);
    const line = compareRow(body, "#support", id, help.label, [num(p.need), num(p.gap), num(p.balance)]);
    debt(line.cells[2], p.gap > 0);
    debt(line.cells[3], p.balance < 0);
  }
  $("#budgetNote").textContent =
    costs.policies[policy].label +
    " · The trip needs " +
    num(plan.need) +
    " in cash. Expenses and lost pay together cost " +
    num(plan.total) +
    ".";
  body = tableBody("#budgetTable", ["Budget", "Cash", "Month-end", "Test"]);
  for (const b of costs.budgets) {
    const p = assess(plan, b);
    const line = compareRow(body, "#means", b.id, b.label, [
      num(b.cash),
      num(p.balance),
      costLabels[p.test],
    ]);
    debt(line.cells[1], p.gap > 0);
    debt(line.cells[2], p.balance < 0);
  }
  body = tableBody("#expenses", ["Item", "XSL"]);
  for (const [label, value] of [
    ["Tickets before support", plan.fares],
    ["Fare relief", -plan.relief],
    ["Meals", plan.food],
    ["Shared lodging", plan.lodging],
    ["Replacement care", plan.care],
    ["Visit fee", plan.fees],
    ["Net expenses", plan.net],
    ["Lost pay", plan.lost],
    ["Total cost", plan.total],
    ["Month-end balance", plan.balance],
  ]) {
    const tr = row(body, [label, num(value || 0)]);
    if (["Net expenses", "Total cost", "Month-end balance"].includes(label)) tr.className = "key";
  }
}
const weekdays = ["Tue", "Wed", "Thu", "Fri", "Sat"];
function moneyTime(seconds, offset = 0) {
  return weekdays[offset + Math.floor(seconds / 86400)] + " " + clock(seconds % 86400);
}
function cashTimeline(p, budget) {
  const panel = $("#cashNeed");
  panel.replaceChildren();
  const body = tableBody("#flow", ["Time", "Payment", "Cash left"]);
  let remaining = budget.cash,
    first;
  for (const event of p.events) {
    remaining -= event.amount;
    const line = row(body, [moneyTime(event.at), event.label, num(remaining)]);
    element(
      "small",
      line.cells[1],
      (event.amount < 0 ? "Credit " : "Paid ") + num(Math.abs(event.amount)),
    );
    debt(line.cells[2], remaining < 0);
    if (!first && remaining < 0) first = event;
  }
  if (!p.events.length) element("td", element("tr", body), "No cash changes hands.").colSpan = 3;
  const scale = Math.max(p.need, budget.cash, 1);
  element("p", panel, "Available now · " + num(budget.cash) + " XSL");
  const line = element("div", panel);
  line.className = "meter";
  element("span", line).style.width = (100 * budget.cash) / scale + "%";
  element("i", line).style.width = (100 * p.gap) / scale + "%";
  element("p", panel, "Peak cash needed · " + num(p.need) + " XSL");
  element(
    "p",
    panel,
    first
      ? "First shortfall · " + moneyTime(first.at) + " · " + first.label + "."
      : "Cash covers every payment in this example.",
  ).className = first ? "day debt" : "day key";
}
function showCost() {
  const t = costTrip(active),
    budget = chosenBudget(),
    policy = $("#support").value,
    party = $("#party").value;
  const stop = $("#costTarget").value === "stop";
  $("#partyNote").hidden = party !== "pair";
  const plans = t.plans?.[party],
    plan = assess(plans?.[policy], budget);
  $("#conditions").textContent =
    "K1 · Tuesday " +
    t.route.departure +
    " · " +
    t.route.weather +
    " · " +
    (stop
      ? "Harbour stop only, no hall visit"
      : demo.hours[0]
        ? "Service hours " + demo.hours.join("–")
        : "Activation required");
  $("#accessPath").textContent =
    demo.origin + " → " + (stop ? "Carrowen Harbour stop" : demo.destination);
  $("#priced").hidden = !plans;
  $("#noPrice").hidden = Boolean(plans);
  $("#costHeadline").classList.toggle("good", plan.test === "fits");
  $("#costQuestion").textContent = moneyText.question;
  const fare = partyFare(t, party === "solo");
  if (plans) {
    $("#costHeadline").textContent = cashSummary(plan);
    $("#costTiming").textContent =
      (stop ? "Harbour stop only. " : "") +
      "Arrival " +
      moneyTime(t.arrival) +
      " · " +
      (stop ? "Stop" : "Visit") +
      " " +
      moneyTime(t.visit.start, t.visit.offset) +
      " · Home " +
      moneyTime(t.home.arrival, t.home.offset) +
      ". " +
      (t.nights ? "Assumes a place to stay and a later return. " : "") +
      (t.local_help
        ? "A local path requires help. " +
          (party === "solo"
            ? "This solo price excludes a helper."
            : "A companion fare cannot confirm suitable help.")
        : "Physical access remains unverified.");
    costTables(plans, budget, policy, plan);
    cashTimeline(plan, budget);
  } else {
    $("#costHeadline").textContent = problem(t) + ". A full journey cost is unknown.";
    $("#costTiming").textContent =
      fare === null
        ? "No outward arrival. No fare assumed."
        : "Gross outward fare only · " +
          num(fare) +
          " XSL. A one-way price cannot establish affordability.";
    $("#costBlock").textContent = t.reason + " " + moneyText.blocked;
    $("#tryHarbour").hidden = slug !== "slope";
  }
  const fee = costs.fees[slug],
    prices = { ...costs.prices[party], fee, ...costs.policies[policy].changes };
  const info = $("#costRules div");
  info.replaceChildren();
  for (const text of [
    "Illustrative budgets in XSL. Opening funds are 600, including cash on hand. Income is 6,500. Regular bills are 6,000 or 6,740 for Higher bills. The selected trip is additional. No bank withdrawal, grant, borrowing or other credit is assumed.",
    "Baseline charges are 40 per meal, 250 per shared night and " +
      fee +
      " per visit. Bus tickets start at 10. Pyr ferry tickets cost 180 each way. A weekday shift lost costs 300 per working traveller. A companion adds their own fare, meals and missed shifts, plus 60 per day for a different person providing replacement care.",
    "K1 waits for a full 30-minute session, then tests a return for up to three nights. The service access view tests a same-day return 30 minutes after arrival regardless of hours. Later sessions, accommodation, help and a safe route are unconfirmed. Charges are hypothetical. Cash support never changes the route.",
    "Displayed times round down to the minute. The ledger uses exact times for meals at noon and 18:00. A return just after 18:00 includes dinner. Tickets fall due on reaching the boarding point. Any overlap with weekday work from 08:00 to 16:00 costs a shift.",
    "Route from " +
      t.route.door +
      " to " +
      (t.route.site || t.route.to) +
      ". The exercise does not associate this door with any named household or decision.",
  ])
    element("p", info, text);
  $("#saveCost").onclick = () => {
    const { label, id, ...amounts } = budget;
    const input = { route: t.route, prices, budget: amounts };
    const result = {
      ...plan,
      status: t.status,
      outward: fare,
      arrival: t.arrival,
      nights: t.nights,
      visit: t.visit,
      home: t.home,
      access: t.access,
      local_help: t.local_help,
    };
    const payload = {
      exercise: slug,
      walk_review: walkReview(),
      target: stop ? "stop" : "service",
      stage: active,
      variant: timeChoice.value,
      party,
      policy,
      budget: id,
      edition: costs.edition,
      manifest_sha256: costs.manifest_sha256,
      parents: library[slug].parents,
      input,
      result,
      comparisons: plans
        ? Object.fromEntries(Object.entries(plans).map(([key, p]) => [key, assess(p, budget)]))
        : null,
    };
    const link = element("a", document.body);
    link.download = slug + "-affordability.json";
    link.href = URL.createObjectURL(
      new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" }),
    );
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 2000);
  };
}
