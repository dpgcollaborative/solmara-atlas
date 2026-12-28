// The registered district always stays available for comparisons and casework.
// Guides and Places share a derived view that dies with the source tile.
const designedCities = new WeakMap();
export const cityCharacters = ["port", "civic", "residential", "courts", "hills"];
export const cityStudySites = {
  olive: {
    name: "Old Olive Road",
    short: "Old Olive",
    xy: [408153, 8881775],
    close: [408216, 8881767],
    span: 345,
    copy: "Follow Old Olive Road west. Two rows of homes now face one another across the street. The space behind them opens into quieter yards.",
  },
  quay: {
    name: "Port Avenue",
    short: "Waterfront",
    xy: [407787, 8881284],
    span: 345,
    copy: "The offices stayed in place. The proposal connects the gaps between them to Port Avenue and gives the buildings behind them a way out.",
  },
  civic: {
    name: "Civic quarter",
    short: "Civic quarter",
    xy: [407206, 8881563],
    span: 385,
    copy: "The registration office, ID centre and welfare office keep their entrances. Shorter side streets run behind the public counters.",
  },
  garden: {
    name: "Garden streets",
    short: "Garden streets",
    xy: [406127, 8882760],
    span: 274,
    copy: "Front gardens set the houses back from the kerb. Rows of trees follow the curves of the older residential streets.",
  },
  court: {
    name: "South west courts",
    short: "Shared courts",
    xy: [407230, 8881045],
    span: 198,
    copy: "Look between the houses. Several entrances share a paved landing before the path reaches the street.",
  },
  hill: {
    name: "Western hills",
    short: "West hills",
    xy: [403121, 8882371],
    span: 260,
    copy: "Short streets and footways climb the western slope. The homes keep more of their original angles here than in the port.",
  },
};
// A narrow map needs a crop that still includes the named street.
export function streetFrame(site, available) {
  const span = Math.min(site.span, available / 2.35);
  const t = Math.min(1, (1 - span / site.span) * 1.95);
  const xy = site.close ? site.xy.map((x, i) => x + t * (site.close[i] - x)) : site.xy;
  return { span, xy };
}
export function cityPlanEnabled(s, publicMap = false) {
  if (s.mode === "explore") return s.layer === "places" && s.layout !== "register";
  return (
    s.mode === "navaro" &&
    s.extent === "city" &&
    (publicMap || (s.step !== 3 && s.step !== 5)) &&
    s.layout !== "register"
  );
}

// The analysis layers and saved journey exercises retain the exact G2
// positions, access nodes and travel times. Never patch the cached input.
export function streetTile(d, s, publicMap = false) {
  if (!d) return d;
  if (d.fabric?.plan) return cityPlanEnabled(s, publicMap) ? proposedCity(d) : d;
  if (
    s.layout === "register" ||
    !d.fabric?.fronts ||
    !(s.mode === "explore" ? s.layer === "places" : s.mode === d.fabric.village)
  )
    return d;
  return proposedCity(d);
}

export function proposedCity(d) {
  if (!d || d.fabric?.landscaped || d.fabric?.design) return d;
  const cached = designedCities.get(d);
  if (cached) return cached;
  const city = !!d.fabric.plan,
    plan = d.fabric.plan || d.fabric.fronts,
    edge = d.fabric.edge;
  if (!plan) throw Error("Street design missing. Open a matching copy of Solmara Maps.");
  const buildings = d.buildings.slice(),
    lots = d.fabric.lots.slice();
  const doors = city
    ? d.doors.map(([name, b, coords, site, id]) => [name, b, coords, site, id, null])
    : d.doors.slice();
  const nodes = city ? [] : d.nodes.slice();
  // Outer lots use the same local datum and original footprint. Replace
  // a street move once so the building never accrues rounding errors.
  const outskirts = new Map(edge?.moves.map((row) => [row[0], row]));
  const design = city && edge ? { ...plan, paths: plan.paths.slice() } : plan;
  for (const move of plan.moves) {
    const branch = outskirts.get(move[0]);
    const [i, x, y, u, v, stopX, stopY] = branch || move;
    if (city && branch) design.paths[i] = [stopX * 100, stopY * 100];
    if (!city) {
      doors[i] = d.doors[i].slice();
      doors[i][5] = nodes.push([stopX, stopY, null]) - 1;
    }
    const row = doors[i],
      b = row[1],
      [, , gx, gy] = row[2];
    const transform = (src) => {
      const result = new Array(src.length);
      for (let j = 0; j < src.length; j += 2) {
        const dx = src[j] - gx,
          dy = src[j + 1] - gy;
        result[j] = Math.round(x + (dx * u - dy * v) / 1e7);
        result[j + 1] = Math.round(y + (dx * v + dy * u) / 1e7);
      }
      return result;
    };
    const [ring, ...features] = buildings[b];
    buildings[b] = [transform(ring), ...features];
    row[2] = transform(row[2]);
    lots[b] = transform(lots[b]);
  }
  const lines = city
    ? d.lines.concat(
        plan.newStreets.map((r) => ["infill", "", r]),
        plan.passages.map((r) => ["passage", "", r])
      )
    : d.lines.concat(plan.links.map(([kind, path]) => [kind, "", path]));
  if (edge) for (const [kind, path] of edge.links) lines.push([kind, "", path]);
  const thin = new Set(plan.thin);
  const toWorld = ([x, y, r]) => [d.origin[0] + x / 100, d.origin[1] + y / 100, r / 100];
  const trees = city ? plan.trees.map(toWorld) : d.fabric.trees.filter((_, i) => !thin.has(i));
  const remove = new Set(edge?.thin);
  const town = {
    ...d,
    doors,
    buildings,
    lines,
    nodes,
    fabric: {
      ...d.fabric,
      design: city ? design : undefined,
      landscaped: true,
      lots,
      trees: edge
        ? trees.filter((_, i) => !remove.has(i)).concat(edge.trees.map((row) => [...toWorld(row), "orchard"]))
        : trees,
    },
  };
  designedCities.set(d, town);
  return town;
}

// Unnumbered buildings use a relative locator in A4. A nearby named street is
// an orientation cue, never a new address or a guarantee of street access.
export function addressHeading(d, door) {
  const [name, b, coords] = door;
  if (!/^\d+ m [a-z-]+ of the town centre$/i.test(name)) return { title: name };
  const kind = d.fabric.profiles[b][1];
  let nearest = 8500 ** 2,
    near = "";
  const x = coords[2],
    y = coords[3];
  for (const [type, label, line] of d.lines) {
    if (!label || !["lane", "road"].includes(type)) continue;
    for (let i = 2; i < line.length; i += 2) {
      const dx = line[i] - line[i - 2],
        dy = line[i + 1] - line[i - 1];
      const u = x - line[i - 2],
        v = y - line[i - 1];
      const t = Math.max(0, Math.min(1, (u * dx + v * dy) / (dx * dx + dy * dy || 1)));
      const sq = (u - t * dx) ** 2 + (v - t * dy) ** 2;
      if (sq < nearest) {
        near = label;
        nearest = sq;
      }
    }
  }
  return { title: kind[0].toUpperCase() + kind.slice(1), near, locator: name };
}
