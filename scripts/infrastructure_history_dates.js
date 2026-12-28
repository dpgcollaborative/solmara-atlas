// Date strings are validated ISO local dates. Never move a return across midnight.
function recordAt(rows, on, known) {
  const available = rows.filter((r) => r.effective <= on && r.recorded <= known);
  const old = new Set(available.map((r) => r.replaces));
  const order = (a, b) =>
    a.effective.localeCompare(b.effective) ||
    a.recorded.localeCompare(b.recorded) ||
    a.key.localeCompare(b.key);
  const ledger = available.filter((r) => !old.has(r.key)).sort(order);
  const latest = new Map();
  for (const r of ledger) {
    if (r.kind === "state") latest.set(r.site_id + "/" + r.aspect, r);
    else if (r.effective === on) latest.set(r.key, r);
  }
  const state = Array.from(latest.values()).filter((r) => !r.until || on < r.until);
  return { state, ledger, available: available.sort(order) };
}

// The recorded ledger has already excluded superseded and future changes.
// Date-only ISO values use UTC here to count calendar dates across clock changes.
function recordedIntervals(ledger, on, known) {
  const msPerDay = 86400000;
  const edge = new Date(Date.parse(on) + msPerDay).toISOString().slice(0, 10);
  const following = new Map(),
    periods = [];
  for (const r of [...ledger].reverse()) {
    if (r.kind !== "state") continue;
    const pair = r.site_id + "/" + r.aspect;
    let until = following.get(pair) || edge;
    let limit = following.has(pair) ? "next_record" : "cutoff";
    if (r.until && r.until <= until) {
      until = r.until;
      limit = "expiry";
    }
    const calendar_days = (Date.parse(until) - Date.parse(r.effective)) / msPerDay;
    periods.push({ ...r, until, calendar_days, limit, reviewed_by: known });
    following.set(pair, r.effective);
  }
  return periods.reverse();
}
