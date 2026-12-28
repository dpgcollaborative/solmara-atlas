// The first door usually opens the principal building. An ATM or
// second entrance can share it and must remain independently selectable.
export function entrancesByBuilding(doors) {
  const found = new Map();
  for (const [index, v] of doors.entries()) {
    const primary = found.get(v[1]);
    if (!primary) found.set(v[1], { index, v });
    else if (primary.other === undefined) primary.other = index;
    else throw Error("Review additional entrance " + v[4]);
  }
  return found;
}

export function localPaint(style) {
  switch (style) {
    case "Port approaches":
    case "Shoreline lanes":
    case "Island footpaths":
      return "port";
    case "Urban infill":
    case "Industrial streets":
      return "civic";
    case "Hillside paths":
    case "Farm tracks":
    case "Inland gardens":
      return "hills";
    case "Market streets":
    case "Irrigated plots":
      return "courts";
    default:
      return "residential";
  }
}

// Short walks are encoded as a private segment plus an optional shared tail.
// These are horizontal plan lengths, independent of any journey-time model.
export function mappedApproach(d, index) {
  const door = d.doors[index],
    pts = door[2].slice();
  // Navaro's shared passages are stored in tenths of a millimetre.
  const path = d.fabric?.design?.paths[index];
  if (path) for (const n of path) pts.push(n / 100);
  for (let j = door[5]; j !== null;) {
    const [x, y, next] = d.nodes[j];
    pts.push(x, y);
    j = next;
  }
  return pts;
}
// A street can reach an existing entrance by a different path, even if
// the house stays put. Compare the paths before rounding their lengths.
export function approachComparison(raw, design, current, index) {
  const b = raw.doors[index][1];
  const moved = design.buildings[b] !== raw.buildings[b];
  const from = mappedApproach(raw, index),
    to = mappedApproach(design, index);
  const differs = moved || from.length !== to.length || from.some((n, i) => n !== to[i]);
  const designed = differs && current === design;
  return {
    moved: moved && designed,
    designed,
    comparison: differs ? doorSummary(designed ? raw : design, index).metres : null,
  };
}
export function doorSummary(d, index) {
  const b = d.doors[index][1];
  const [, kind, , built] = d.fabric.profiles[b];
  const [, , floors, material, , roof] = d.buildings[b];
  const walk = mappedApproach(d, index);
  let length = 0;
  for (let i = 2; i < walk.length; i += 2)
    length += Math.hypot(walk[i] - walk[i - 2], walk[i + 1] - walk[i - 1]);
  return {
    kind,
    built,
    floors,
    material,
    roof,
    metres: Math.round(length / 100),
    other: d.doors.findIndex((entry, i) => i !== index && entry[1] === b),
  };
}

// Illustrative street sections in metres for registered and added links.
// The settlement pattern tells us about its setting, never its road quality.
const settings = {
  "Shoreline lanes": ["#e7e2bb", "#b1c083", "#d0c595", "#dce4ae", "#c6d39e"],
  "Island footpaths": ["#ecdeac", "#c6d095", "#cebd88", "#e2d59d", "#d3db9a"],
  "Market streets": ["#e5d7b6", "#c0c78a", "#dbbc8f", "#c7d6a1", "#d7ceaa"],
  "Outer neighbourhoods": ["#dfddbd", "#b7cf9f", "#dec9a8", "#cddda4", "#dcc994"],
  "Urban infill": ["#e2d5be", "#c0c899", "#cfbaa0", "#d6c6af", "#cfd397"],
  "Port approaches": ["#d9d4bc", "#b7cba3", "#cdbb9e", "#c9c4a4", "#b5bea2"],
  "Industrial streets": ["#d6cfbf", "#bdc4a0", "#c1b7ab", "#cec6b1", "#d0bf98"],
  "Hillside paths": ["#a8c788", "#89b270", "#c8ab7d", "#b8c982", "#96b981"],
  "Farm tracks": ["#dee0a8", "#b1c472", "#d9bb8d", "#bcc883", "#cfce96"],
  "Irrigated plots": ["#d5e0a4", "#a8c375", "#dac18a", "#b5c884", "#c8d791"],
  "Inland gardens": ["#c8d8a1", "#9ebd72", "#ceb989", "#c3d582", "#b5c78b"],
};
export function landscape(style) {
  const [ground, ...yards] = settings[style];
  return {
    ground,
    yards,
    urban: ["Urban infill", "Industrial streets", "Market streets", "Port approaches"].includes(style),
  };
}
export function streetProfile(style, kind) {
  const { urban } = landscape(style);
  const road = kind === "road",
    lane = kind === "lane",
    jetty = kind === "jetty";
  const width = road ? 7.2 : lane ? 4.2 : kind === "trail" ? 2.45 : jetty ? 2.3 : 1.55;
  const edge = road ? (urban ? 1.05 : 0.72) : lane ? (urban ? 0.74 : 0.42) : 0.16;
  return { width, edge, motor: road || lane, urban };
}
export function localRoofPlanes(form, count) {
  return form !== "flat" && count === 4;
}

// Unit circles keep each illustrated tree inside its reserved footprint.
// The centre and outer lobes are reused in the aerial and street views.
export function crownRecipe(kind, index) {
  let s = (index + 1) * 48817;
  const random = () => {
    s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
    return s / 4294967296;
  };
  const n = kind === "palm" ? 9 : kind === "pine" ? 12 : 7 + (index % 4);
  const parts = [];
  for (let k = 0; k < n; k++) {
    const angle = ((k + 0.21 * random()) * Math.PI * 2) / n + index * 2.39;
    const r = kind === "palm" ? 0.1 : kind === "pine" ? 0.16 : 0.26 + random() * 0.18;
    const distance = 0.76 + random() * 0.24 - r;
    parts.push([distance * Math.cos(angle), distance * Math.sin(angle), r]);
  }
  return parts;
}

export function frameApproach(points) {
  const east = points.map((p) => p[0]),
    north = points.map((p) => p[1]);
  const l = Math.min(...east),
    r = Math.max(...east),
    b = Math.min(...north),
    t = Math.max(...north);
  const pad = Math.max(9, Math.max(r - l, t - b) * 0.12);
  return [
    [l - pad, b - pad],
    [r + pad, t + pad],
  ];
}

export function houseNumber(label) {
  if (/^\d+ m /.test(label)) return;
  return label.match(/^\d+[A-Z]?\b/)?.[0];
}
