import assert from "node:assert/strict";
import { bounds, fits } from "./capital-greens.mjs";
import { clearings } from "./village-greens.mjs";

// Illustration coordinates are metres in a frame attached to the G2 coast
// or A4 ring. Nothing here enters the address, access or routing layers.
function activityPlanner(clear, at, apron, occupied) {
  const edge = apron.flat();
  const activity = [];
  function place(x, y, radius, kind) {
    const p = at(x, y);
    if (!fits(edge, ...p, radius, "inside") || !clear(...p, radius)) return false;
    if (occupied.some(([a, b, d]) => Math.hypot(a - x, b - y) < radius + d)) return false;
    occupied.push([x, y, radius]);
    if (kind) activity.push([x, y, radius, kind]);
    return true;
  }
  return { place, activity };
}

function eastmere(raw, chart) {
  const shore = chart.islands.find((i) => i.name === "Solmara")?.xy;
  const i = shore?.findIndex(([x, y]) => x === 393937.27 && y === 8899772.32);
  assert.ok(i >= 6 && i + 6 < shore.length, "Review Eastmere shoreline");
  const centre = shore[i];
  const dx = shore[i - 6][0] - shore[i + 6][0];
  const dy = shore[i - 6][1] - shore[i + 6][1];
  const length = Math.hypot(dx, dy);
  const axis = [dx / length, dy / length];
  const at = (u, v) => [centre[0] + u * axis[0] - v * axis[1], centre[1] + u * axis[1] + v * axis[0]];
  const land = shore.flat();
  for (let x = -54; x <= 78; x += 2)
    assert.ok(
      fits(land, ...at(x, -0.5), 0.3, "inside") && fits(land, ...at(x, 0.5), 0.3, "outside"),
      "Review straight shoreline by Reed Drive"
    );
  const apron = [
    [-54, 0],
    [-48, -13],
    [22, -13],
    [38, -35],
    [73, -35],
    [78, 0],
  ].map(([u, v]) => at(u, v));
  const { clear } = clearings(raw, chart, centre, 180);
  const cranes = [-33, 37];
  for (const x of cranes) assert.ok(clear(...at(x, -6.5), 4.4), "Review quay crane base");
  const cargo = [];
  for (let y = -14; y >= -29; y -= 3) {
    for (const x of [44, 51, 58, 65]) {
      // Keep a working bay open between the stacks.
      if (y === -23 || (x === 51 && y >= -20) || (x === 65 && y === -29)) continue;
      if (clear(...at(x, y), 3.4)) cargo.push([x, y]);
    }
  }
  // Hull centre, length, beam. Check the full beam along every keel.
  const boats = [
    [0, 11.8, 102, 18],
    [-72, 10, 25, 8],
    [-98, 6, 14, 4],
    [-116, 5, 12, 4],
  ];
  for (const [x, y, length, beam] of boats)
    for (let u = -length / 2; u <= length / 2; u++)
      assert.ok(fits(land, ...at(x + u, y), beam / 2 + 0.5, "outside"), "Review Eastmere berth");
  const { place, activity } = activityPlanner(clear, at, apron, [
    ...cranes.map((x) => [x, -6.5, 4.4]),
    ...cargo.map(([x, y]) => [x, y, 3.4]),
  ]);
  place(-43, -7, 4.3, "truck");
  place(47, -7, 4.3, "truck");
  place(51, -18.5, 2.45, "forklift");
  for (const [x, y] of [
    [51, -14],
    [-24, -9],
    [-21, -9],
    [65, -29],
    [31, -15],
  ])
    place(x, y, 1.4, "pallet");
  for (const [x, y] of [
    [-38, -4],
    [-36, -3],
    [-25, -6],
    [-23, -5],
    [6, -6],
    [28, -11],
    [30, -10],
    [39, -12],
    [53, -8],
    [55, -8],
    [50, -22],
    [28, -17],
  ])
    place(x, y, 0.7, "person");
  return { centre, axis, apron, boats, cranes, cargo, activity };
}

function marindi(raw, chart) {
  const doors = ["MK-001", "AT-002"].map((id) => raw.doors.find((d) => d.site === id));
  const hall = doors[0]?.b;
  assert.ok(raw.buildings[hall]?.[3] === "market" && doors[1]?.b === hall, "Review market hall doors");
  const ring = raw.lines.find(([k, name]) => k === "lane" && name === "Market Square");
  const [l, b, r, t] = bounds(ring[2]);
  const centre = [(l + r) / 2, (b + t) / 2];
  assert.ok(r - l === 82 && t - b === 114, "Review Market Square");
  // The clipped gable texture assumes a north-south, 26 m by 36 m hall.
  const [west, south, east, north] = bounds(raw.buildings[hall][1]);
  assert.ok(east - west === 26 && north - south === 36, "Review market roof dimensions");
  const apron = [
    [l + 2.6, t - 2.6],
    [r - 2.6, t - 2.6],
    [r - 2.6, b + 2.6],
    [l + 2.6, b + 2.6],
  ];
  // A pair of facing rows leaves a walking aisle. Each 2.8 m disk
  // includes the shade, trestle and crates out front.
  const stalls = [];
  const { clear } = clearings(raw, chart, centre, 90);
  const at = (x, y) => [centre[0] + x, centre[1] - y];
  const { place, activity } = activityPlanner(clear, at, apron, []);
  function stall(x, y, turn) {
    // Offset faces across the aisle, retaining the regular pitch along it.
    const inset = Math.sin(x * 13 + y * 17) * 0.46;
    if (Math.abs(turn) === 1) x += inset;
    else y += inset;
    if (place(x, y, 2.8)) stalls.push([x, y, turn]);
  }
  for (const side of [-1, 1]) {
    for (let y = -29; y <= 21; y += 6) {
      if (y !== -5 && y !== 13) stall(side * 31, y, side);
      if (y !== -23 && y !== 7) stall(side * 21, y, -side);
    }
    for (let x = -29; x <= 31; x += 6) {
      if (Math.abs(x) < 4) continue;
      if (x !== -17 && x !== 19) stall(x, 42 * side, side === 1 ? 2 : 0);
      if (side === 1 && x !== 7 && x !== -23) stall(x, 32, 0);
    }
  }
  const shade = [];
  for (const side of [-1, 1]) {
    for (const x of [-32, -25, -12, 14, 28]) {
      const crown = x === -25 ? 2.45 : 3.1;
      const y = side * (x === -25 ? 48 : 49);
      if (place(x * side, y, crown)) shade.push([...at(x * side, y), crown, "palm"]);
    }
    for (const y of [-35.5, 25.5])
      if (place(side * 32.5, y, 3)) shade.push([...at(side * 32.5, y), 3, "shade"]);
  }
  for (const [x, y] of [
    [-16, 23],
    [-31, -5],
    [19, -42],
    [8, 31],
    [-17, 42],
    [13, -36],
  ])
    place(x, y, 2, "cart");
  // Group customers beside a counter and leave space to pass behind them.
  for (const [i, [x, y, turn]] of stalls.entries()) {
    if (i % 5 === 3) continue;
    const a = (turn * Math.PI) / 2;
    for (const step of i % 3 ? [-0.8, 1] : [0]) {
      const along = step + Math.sin(i) * 0.66;
      const out = 3.8 + (i % 4) * 0.25;
      place(
        x + along * Math.cos(a) - out * Math.sin(a),
        y + out * Math.cos(a) + along * Math.sin(a),
        0.7,
        "person"
      );
    }
  }
  for (const [x, y] of [
    [-17, -34],
    [-15, -33],
    [-3, -35],
    [21, -36],
    [-24, 24],
    [-12, 15],
    [-13, 14],
    [-9, 20],
    [-4, 23],
    [-3, 25],
    [7, 23],
    [12, 26],
    [18, 27],
    [20, 26],
    [28, -35],
  ])
    place(x, y, 0.7, "person");
  return { centre, apron, hall, walks: doors.map((d) => d.path), stalls, shade, activity };
}

export function quayDetails(tile, source, chart, style) {
  assert.equal(tile.id, source.id);
  if (tile.id === "ST-0012" && style === "Port approaches") return eastmere(source, chart);
  if (tile.id === "ST-0516" && style === "Market streets") return marindi(source, chart);
  throw Error("Review landmark style for " + tile.id);
}
