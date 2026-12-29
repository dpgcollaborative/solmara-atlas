import assert from "node:assert/strict";

// Match G2 and A4 at both junctions, in centimetres. Shared by the
// builder and the viewer, including the simplified country chart.
export function roadKey([x, y], [u, v]) {
  const a = Math.round(x * 100) + "," + Math.round(y * 100);
  const b = Math.round(u * 100) + "," + Math.round(v * 100);
  return a < b ? a + "/" + b : b + "/" + a;
}

// Keep G2 geometry for analysis and the GIS export. Only the drawing
// needs the interior vertices of A4 roads. Both chart resolutions use
// the same road indices and preserve the two endpoints.
export function streetBends(roads) {
  const index = new Map(),
    values = {};
  for (const [i, { type, xy }] of roads.entries()) {
    if (!xy.length || type === "trail" || type === "ferry") continue;
    const key = roadKey(xy[0], xy.at(-1));
    assert.ok(!index.has(key), "Ambiguous public road " + key);
    index.set(key, i);
  }
  function add({ origin, lines }) {
    for (const [kind, , flat] of lines) {
      if (kind !== "road") continue;
      const start = [origin[0] + flat[0] / 100, origin[1] + flat[1] / 100],
        end = [origin[0] + flat.at(-2) / 100, origin[1] + flat.at(-1) / 100];
      const i = index.get(roadKey(start, end));
      if (i === undefined) continue;
      const xy = roads[i].xy;
      const forward =
        Math.round((start[0] - xy[0][0]) * 100) === 0 && Math.round((start[1] - xy[0][1]) * 100) === 0;
      const offsets = [];
      const first = forward ? 0 : flat.length - 2;
      for (let j = 2; j < flat.length - 2; j += 2) {
        const k = forward ? j : first - j;
        offsets.push(flat[k] - flat[first], flat[k + 1] - flat[first + 1]);
      }
      if (values[i]) assert.deepEqual(values[i], offsets, "Conflicting A4 road geometry for " + i);
      values[i] = offsets;
    }
  }
  // An empty list is significant when a curved chart line becomes straight.
  function result() {
    return Object.fromEntries(
      Object.entries(values).filter(([i, bends]) => bends.length || roads[i].xy.length > 2)
    );
  }
  return { add, result };
}
