export function shelterPhase(shelter, phase) {
  // A pad can change use. In April, the emergency kit is replaced by a
  // transitional shelter in place, or removed, following the H3 exercise.
  const items = shelter.pads
    .map(([first, next, ring]) => [
      phase === "initial" ? first : phase === "recovery" ? next : "removed",
      ring,
    ])
    .filter(([kind]) => kind !== "removed");
  return {
    date: shelter.phases[phase],
    items,
    shelters: items.filter(([kind]) => kind !== "wash" && kind !== "water").length,
  };
}

// Fractions are distance along the plan, not elapsed minutes or observations.
export function routePoint(xy, fraction) {
  if (fraction <= 0) return xy[0];
  if (fraction >= 1) return xy.at(-1);
  const sizes = xy.map(([x, y], i) => (i ? Math.hypot(x - xy[i - 1][0], y - xy[i - 1][1]) : 0));
  let remaining = sizes.reduce((n, length) => n + length, 0) * fraction;
  for (let i = 1; i < xy.length; i++) {
    const len = sizes[i];
    if (len && remaining <= len) return xy[i - 1].map((p, j) => p + ((xy[i][j] - p) * remaining) / len);
    remaining -= len;
  }
  return xy.at(-1);
}
