"use strict";

// Clock fields are local seconds. Offsets count midnights from departure.
// A stay is at the destination itself, with no assumed onward lodging transfer.
// Weather, closures, delay and boarding assumptions persist across days.
function journeyCostTime(engine, study, data, input) {
  const { minNights = 0, resume = "05:00", ...request } = input;
  if (!Number.isInteger(minNights) || minNights < 0 || minNights > 3)
    throw Error("Use an integer minNights from 0 to 3");
  if (typeof resume !== "string" || !/^([01]\d|2[0-3]):[0-5]\d$/.test(resume))
    throw Error("Use local time HH:MM for resume");

  const { home: immediate, ...out } = engine.trip(request, data);
  const o = out.options,
    site = engine.sites.get(o.site),
    dest = site?.place_id || o.to;
  const midnight = 86400,
    morning = engine.secs(resume),
    duration = o.visit * 60;
  const weekday = (offset) => ((o.day - 1 + offset) % 7) + 1;
  const result = {
    out,
    home: null,
    visit: null,
    nights: null,
    requiredNights: null,
    seconds: null,
    attempts: [],
    options: { ...o, minNights, resume },
  };
  function finish(status, reason) {
    return { ...result, status, reason };
  }
  if (out.arrival === null) return finish("outbound_unavailable", out.reason);
  if (site?.category === "shelter")
    return finish("activation_unknown", "The hall has no confirmed activation or service hours.");

  // M2 paths vary with direction, weather and closures, but not clock time.
  // Reuse only the local walks of an existing return. If R1 found no return,
  // ask for each walk separately without requiring a new outbound crossing.
  const direct = dest === o.place;
  function returnWalks() {
    const local = { ...o, departure: "00:00", visit: 0 };
    if (direct) {
      const back = immediate.arrival === null ? engine.trip(local, data).home : immediate;
      if (back.arrival === null) return { failure: back };
      return { first: back.legs[0], status: back.status, reason: back.reason };
    }
    if (immediate.arrival !== null) {
      return {
        first: site ? immediate.legs[0] : null,
        last: o.door ? immediate.legs.at(-1) : null,
      };
    }
    function doorAndStop(place, door) {
      const { site, ...opts } = local;
      return engine.trip({ ...opts, place, door, to: place }, data);
    }
    const departure = site ? doorAndStop(dest, site.door_id) : null;
    if (departure?.arrival === null) return { failure: departure };
    const arrival = o.door ? doorAndStop(o.place, o.door).home : null;
    if (arrival?.arrival === null) return { failure: arrival };
    return {
      first: departure ? { ...departure.legs[0], from: site.name } : null,
      last: arrival?.legs[0],
    };
  }

  let walks;
  function returnTrip(offset, start) {
    if (!offset && start === out.arrival + duration) return immediate;
    walks ??= returnWalks();
    if (walks.failure) return walks.failure;
    const { first, last } = walks;
    const enter = start + (first?.seconds ?? 0);
    let route;
    if (direct) {
      route = { legs: [], status: walks.status, reason: walks.reason, arrival: enter };
    } else {
      const daily = { ...o, day: weekday(offset), full: offset ? [] : o.full };
      const { places } = study.network;
      route = engine.regional(engine.schedule(daily), daily, places[dest], places[o.place], enter);
      if (route.arrival === null) return route;
    }
    const arrival = route.arrival + (last?.seconds ?? 0);
    if (arrival >= midnight)
      return { status: "no_service", arrival: null, reason: "The return would run past midnight." };
    const legs = [...route.legs];
    if (first) legs.unshift({ ...first, start, end: enter });
    if (last) legs.push({ ...last, start: route.arrival, end: arrival });
    return { ...route, window: "return", arrival, seconds: arrival - start, legs };
  }

  // Use the first full regular session, even if the traveller requested extra
  // nights. Early ferry-day opening times are unspecified. Stops have no hours.
  for (let offset = 0; offset <= 3; offset++) {
    const day = weekday(offset);
    const attempt = (status, reason) => result.attempts.push({ day, offset, status, reason });
    const ready = offset === 0 ? out.arrival : morning;
    if (!result.visit) {
      const start = site ? Math.max(ready, engine.secs(site.opens)) : ready;
      const end = start + duration;
      if (
        site &&
        (!site.days.includes(String(day)) ||
          start >= engine.secs(site.closes) ||
          end > engine.secs(site.closes))
      ) {
        attempt("no_visit", "No regular opening window fits the entire visit today.");
        continue;
      }
      const endOffset = offset + Math.floor(end / midnight);
      result.visit = {
        day,
        offset,
        start,
        end: end % midnight,
        endOffset,
        endDay: weekday(endOffset),
      };
    }
    const visit = result.visit;
    if (offset < visit.endOffset) {
      attempt("visiting", "The stay at this stop extends into the next day.");
      continue;
    }
    if (result.requiredNights !== null && offset < minNights) {
      attempt("stay", "Staying by choice.");
      continue;
    }
    const start = offset === visit.endOffset ? Math.max(ready, visit.end) : ready;
    const home = returnTrip(offset, start);
    if (home.arrival === null) {
      attempt(home.status, home.reason);
      continue;
    }
    result.requiredNights ??= offset;
    if (offset < minNights) {
      attempt("stay", "A return was possible today. Staying by choice.");
      continue;
    }
    attempt("complete", home.reason);
    result.home = { ...home, day, offset, start };
    result.nights = offset;
    result.seconds = offset * midnight + home.arrival - engine.secs(o.departure);
    return finish("complete", "A return fits the timetable and selected assumptions.");
  }
  if (!result.visit) return finish("no_visit", "No full visit fits within three nights.");
  return finish("no_return", "No return fits the selected stay and timetable within three nights.");
}

if (typeof module !== "undefined") module.exports = { journeyCostTime };
