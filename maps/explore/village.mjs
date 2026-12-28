// Steps live in the URL. A village guide never changes the registered
// position of a home or substitutes a neighbouring service for a missing door.
export const villageChapters = {
  pyr: [
    ["Pyr Island", "To the jetty"],
    ["The walk to the jetty", "Into the village"],
    ["Pyr Village", "Visiting teams"],
    ["Two visiting teams", "Nursing station"],
    ["Pyr Nursing Station", "Replay"],
  ],
  fenyr: [
    ["Fenyr", "Into the village"],
    ["Between the gardens", "Walk to school"],
    ["The school trail", "At the school"],
    ["Fenyr Primary", "The first bus"],
    ["The first bus", "Replay"],
  ],
};

export function distanceLabel(m) {
  return m >= 1000 ? (m / 1000).toFixed(1) + " km" : Math.round(m) + " m";
}
export function durationLabel(value) {
  const n = Math.round(value),
    hours = Math.floor(n / 60),
    minutes = n % 60;
  return [hours ? hours + " h" : "", minutes || !hours ? minutes + " min" : ""].filter(Boolean).join(" ");
}

export function guideRoute(xy) {
  const stops = [0];
  let length = 0;
  for (let i = 1; i < xy.length; i++) {
    length += Math.hypot(xy[i][0] - xy[i - 1][0], xy[i][1] - xy[i - 1][1]);
    stops.push(length);
  }
  if (!Number.isFinite(length) || length <= 0) throw Error("Invalid guide route");
  return { xy, stops, length };
}

// Parameterise by plan distance. Walking speeds and waits come separately
// from the itinerary and never control the position of the distance handle.
export function routePosition(route, fraction) {
  const { xy, stops, length } = route;
  if (fraction <= 0) return xy[0];
  if (fraction >= 1) return xy.at(-1);
  const target = length * fraction;
  const i = stops.findIndex((d) => d >= target);
  const t = (target - stops[i - 1]) / (stops[i] - stops[i - 1]);
  return xy[i].map((x, j) => xy[i - 1][j] + t * (x - xy[i - 1][j]));
}
