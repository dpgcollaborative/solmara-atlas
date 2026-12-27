"use strict";

function journeyPrices(cash) {
  return {
    collection: "none",
    work: "shift",
    support: "none",
    companion: false,
    wage: 0,
    helperWage: 0,
    meal: 0,
    room: 0,
    care: 0,
    fee: 0,
    cash,
    bus: 10,
    stage: 6,
    shortFerry: 40,
    pyr: 180,
  };
}

function costJourney(t, b, prices = {}) {
  const defaults = journeyPrices(b.cash);
  const o = t.options,
    story = b.id === "HH-0000003" && o.site === "BK-006";
  if (b.id !== "example" && (b.door !== o.door || b.place !== o.place))
    throw Error("Choose the registered home for this budget");
  for (const k of Object.keys(prices))
    if (!Object.hasOwn(defaults, k)) throw Error("Unknown cost " + k);
  const p = { ...defaults, ...prices };
  const choices = {
    collection: ["none", "both", "missed", "pension", "retry", "canceled"],
    work: ["shift", "hourly"],
    support: ["none", "voucher", "refund"],
    companion: [true, false],
  };
  for (const [k, v] of Object.entries({
    ...p,
    opening: b.opening,
    income: b.income,
    spending: b.spending,
  })) {
    if (
      choices[k]
        ? !choices[k].includes(v)
        : !(k === "cash" && v === null) && (!Number.isInteger(v) || v < 0 || v > 10000000)
    )
      throw Error("Check " + k);
  }
  const plan = p.collection,
    replace = plan !== "none";
  if (replace && !story) throw Error("Collection requires the Pyr household and BK-006");
  const base = b.opening + b.income - b.spending;
  const party = 1 + Number(p.companion),
    day = 86400;
  function ticket(l) {
    if (l.mode === "walk") return 0;
    if (l.mode === "bus") return p.bus + p.stage * Math.max(0, Math.ceil(l.metres / 5000) - 1);
    if (l.mode === "ferry" && l.line === "FR-02") return p.pyr;
    if (l.mode === "ferry" && l.line === "FR-01") return p.shortFerry;
    throw Error("No fare for this ride");
  }
  if (replace && plan !== "canceled" && o.visit === 0) throw Error("Allow time for the collection");
  const outward =
    t.out.arrival === null ? null : t.out.legs.reduce((s, l) => s + ticket(l) * party, 0);
  const result = {
    prices: p,
    party,
    base,
    outward,
    events: [],
    need: null,
    reserve: null,
    gap: null,
    balance: null,
    total: null,
    net: null,
    share: null,
  };
  if (plan === "canceled") {
    if (t.status !== "outbound_unavailable" || !o.closed.includes("FR-02"))
      throw Error("Cancellation requires FR-02 closed");
    result.balance = base + b.transport - b.income;
    return result;
  }
  if (t.status !== "complete") return result;
  const repeats = plan === "retry" ? 2 : 1;
  const dep = Number(o.departure.slice(0, 2)) * 3600 + Number(o.departure.slice(3)) * 60;
  const end = t.nights * day + t.home.arrival,
    visit = t.visit.endOffset * day + t.visit.end;
  const events = result.events;
  let fares = 0,
    relief = 0,
    food = 0,
    lodging = 0,
    care = 0,
    fees = 0,
    lost = 0,
    shifts = 0,
    workSeconds = 0,
    received = 0;
  for (let i = 0; i < repeats; i++) {
    const add = (at, label, amount) => {
      if (amount) events.push({ at: at + i * 7 * day, label, amount });
    };
    let refund = 0;
    function rides(legs, offset) {
      for (const l of legs) {
        if (l.mode === "walk") continue;
        const price = ticket(l);
        const subsidy = p.support === "none" ? 0 : price;
        fares += price * party;
        relief += subsidy;
        if (p.support === "refund") refund += subsidy;
        add(
          offset + l.start,
          l.line + " · " + l.from + " to " + l.to,
          price * party - (p.support === "voucher" ? subsidy : 0),
        );
      }
    }
    rides(t.out.legs, 0);
    for (let d = 0; d <= t.nights; d++) {
      const a = d * day;
      if (end <= a && end !== dep) break;
      if (end > dep) {
        add(Math.max(a, dep), "Replacement care", p.care);
        care += p.care;
      }
      for (const hour of [12, 18]) {
        const at = a + hour * 3600;
        if (dep <= at && at < end) {
          add(at, hour === 12 ? "Lunch" : "Dinner", party * p.meal);
          food += party * p.meal;
        }
      }
      if (d < t.nights) {
        add(Math.max(t.out.arrival, a + 72000), "Shared room", p.room);
        lodging += p.room;
      }
      const overlap = Math.max(0, Math.min(end, a + 57600) - Math.max(dep, a + 28800));
      if ((o.day - 1 + d) % 7 < 5 && overlap > 0) {
        shifts++;
        workSeconds += overlap;
        const f = p.work === "shift" ? 1 : overlap / 28800;
        lost += Math.round(p.wage * f) + (p.companion ? Math.round(p.helperWage * f) : 0);
      }
    }
    add(visit, "Visit fee", p.fee);
    fees += p.fee;
    if (replace && plan !== "missed" && i === repeats - 1) {
      received = plan === "pension" ? 1600 : b.income;
      add(visit, "Collected at bank", -received);
    }
    rides(t.home.legs, t.nights * day);
    add(end, "Fare refund at home", -refund);
  }
  events.sort((a, b) => a.at - b.at);
  let spent = 0,
    need = 0,
    reserve = 0;
  for (const event of events) {
    spent += event.amount;
    reserve += Math.max(0, event.amount);
    need = Math.max(need, spent);
    event.remaining = p.cash === null ? null : p.cash - spent;
  }
  const net = fares - relief + food + lodging + care + fees,
    total = net + lost;
  if (spent !== net - received) throw Error("Cash ledger does not reconcile");
  const adjustment = replace ? b.transport - b.income + received : 0;
  return {
    ...result,
    repeats,
    received,
    fares,
    relief,
    food,
    lodging,
    care,
    fees,
    lost,
    workSeconds,
    shifts,
    net,
    total,
    reserve,
    need,
    adjustment,
    gap: p.cash === null ? null : Math.max(0, need - p.cash),
    balance: base + adjustment - total,
    share: b.income ? total / b.income : null,
  };
}
if (typeof module !== "undefined") module.exports = { costJourney };
