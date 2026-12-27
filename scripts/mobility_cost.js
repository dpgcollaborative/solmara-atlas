// Scalar counterpart of scripts/mobility_profiles.py. Read thresholds and
// coefficients from the exported rules. Filter on status before using time.
(() => {
  "use strict";
  const ASSISTANCE = 1,
    UNKNOWN = 2,
    BLOCKED = 3;
  const finite = Number.isFinite,
    missing = Number.isNaN;
  function code(x, low, high, field) {
    if (!Number.isInteger(x) || x < low || x > high) throw RangeError(field);
  }
  function limits(pair, field, minimum = false) {
    if (
      pair.length !== 2 ||
      !finite(pair[0]) ||
      !finite(pair[1]) ||
      pair[0] < 0 ||
      pair[1] < 0 ||
      (minimum ? pair[0] < pair[1] : pair[0] > pair[1])
    ) {
      throw RangeError(field);
    }
  }
  function validate(p, season) {
    if (!["rail", "open", "assistance", "blocked"].includes(p.stairs)) throw RangeError("stairs");
    if (!finite(p.speed_mps) || p.speed_mps <= 0) throw RangeError("speed_mps");
    for (const key of [
      "uphill_factor",
      "downhill_factor",
      "up_step_s",
      "down_step_s",
      "rest_s_per_50m",
    ]) {
      if (!finite(p[key]) || p[key] < 0) throw RangeError(key);
    }
    limits(p.width_m, "width_m", true);
    limits(p.grade_pct, "grade_pct");
    if (p.crossfall_pct !== null) limits(p.crossfall_pct, "crossfall_pct");
    code(season.hazard_status, 0, BLOCKED, "hazard_status");
    if (p.surface_status.length !== 5) throw RangeError("surface_status");
    if (season.surface_factor.length !== 5) throw RangeError("surface_factor");
    for (let i = 0; i < 5; i++) {
      code(p.surface_status[i], 0, BLOCKED, "surface_status");
      const x = season.surface_factor[i];
      if (!finite(x) || x <= 0) throw RangeError("surface_factor");
    }
  }

  globalThis.travelCost = function travelCost(
    rules,
    profile,
    weather,
    length_m,
    grade_pct,
    width_m,
    steps,
    surface,
    crossfall_pct,
    handrail,
    barrier,
  ) {
    const p = rules.profiles[profile],
      season = rules.weather[weather];
    validate(p, season);
    if (!finite(length_m) || length_m < 0) throw RangeError("length_m");
    if (!(finite(width_m) || missing(width_m)) || width_m < 0) throw RangeError("width_m");
    if (!(finite(grade_pct) || missing(grade_pct))) throw RangeError("grade_pct");
    if (!(finite(crossfall_pct) || missing(crossfall_pct))) throw RangeError("crossfall_pct");
    code(steps, -1, 2147483647, "steps");
    code(handrail, -1, 1, "handrail");
    code(surface, 0, 4, "surface");
    code(barrier, -1, 3, "barrier");

    // Keep the first cause when several conditions give the same severity.
    let status = 0,
      reason = 0;
    function flag(severity, cause) {
      if (severity > status) {
        status = severity;
        reason = cause;
      }
    }
    if (season.hazard_status && barrier > 0) flag(season.hazard_status, barrier);
    if (season.hazard_status && barrier === -1) flag(UNKNOWN, 4);
    const stair = steps > 0,
      policy = p.stairs;
    if (stair && policy === "blocked") flag(BLOCKED, 5);
    if (stair && policy === "assistance") flag(ASSISTANCE, 5);
    if (steps === -1 && policy !== "open") flag(UNKNOWN, 6);
    if (stair && policy === "rail") {
      if (handrail === 0) flag(ASSISTANCE, 7);
      if (handrail === -1) flag(UNKNOWN, 8);
    }
    if (width_m < p.width_m[1]) flag(BLOCKED, 9);
    if (width_m < p.width_m[0]) flag(ASSISTANCE, 9);
    if (missing(width_m)) flag(UNKNOWN, 10);

    const steep = Math.abs(grade_pct),
      cross = Math.abs(crossfall_pct);
    if (steps === -1 && policy !== "blocked" && steep > p.grade_pct[0]) flag(UNKNOWN, 6);
    if ((steps === 0 || policy === "blocked") && steep > p.grade_pct[1]) flag(BLOCKED, 11);
    if (!stair && steep > p.grade_pct[0]) flag(ASSISTANCE, 11);
    if (!stair && missing(grade_pct)) flag(UNKNOWN, 12);
    if (p.crossfall_pct !== null) {
      if (cross > p.crossfall_pct[1]) flag(BLOCKED, 13);
      if (cross > p.crossfall_pct[0]) flag(ASSISTANCE, 13);
      if (missing(cross)) flag(UNKNOWN, 14);
    }
    flag(p.surface_status[surface], surface === 0 ? 16 : 15);
    if (status === BLOCKED) return [Infinity, status, reason];

    const factor = grade_pct > 0 ? p.uphill_factor : p.downhill_factor;
    const effort = stair || missing(grade_pct) ? 1 : 1 + (steep * factor) / 100;
    const delay =
      grade_pct > 0
        ? p.up_step_s
        : grade_pct < 0
          ? p.down_step_s
          : Math.min(p.up_step_s, p.down_step_s);
    const moving = (length_m / p.speed_mps) * effort + Math.max(steps, 0) * delay;
    const seconds = moving * season.surface_factor[surface] + (length_m / 50) * p.rest_s_per_50m;
    return [seconds, status, reason];
  };
})();
