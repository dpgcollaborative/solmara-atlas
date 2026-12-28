// Cross-check the browser view against Python across every dated change boundary.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const getSource = (name) => readFileSync(new URL("../scripts/" + name, import.meta.url), "utf8");
const ctx = {};
runInNewContext(getSource("infrastructure_history_dates.js"), ctx);
const { changes, examples } = JSON.parse(readFileSync(0, "utf8"));
let count = 0;
for (const [on, known, state, ledger, periods] of examples) {
  const view = ctx.recordAt(changes, on, known);
  for (const [rows, expected] of [
    [view.state, state],
    [view.ledger, ledger],
  ]) {
    assert.equal(
      Array.from(rows, (r) => r.key)
        .sort()
        .join(","),
      expected,
      on + " by " + known,
    );
    count += 1;
  }
  const intervals = ctx.recordedIntervals(view.ledger, on, known);
  assert.equal(
    Array.from(intervals, (r) => r.key + "=" + r.until + "/" + r.calendar_days + "/" + r.limit).join(","),
    periods,
    on + " by " + known,
  );
  assert(intervals.every((r) => r.reviewed_by === known));
  count++;
}
assert(count > 1000);
console.log("Passed", count, "date and record comparisons");
