// Street drawing is spatial. Registered analysis, address lookups and comparison
// still use the untouched register, whose door numbers are stable across views.
export function streetParts(d) {
  const cells = new Map();
  function cell(x, y) {
    const l = Math.floor(x / 600) * 600,
      b = Math.floor(y / 600) * 600;
    const key = l + "," + b;
    if (!cells.has(key))
      cells.set(key, {
        box: [l, b, l + 600, b + 600],
        houses: [],
        trees: [],
        gardens: [],
        nodes: {},
        segments: [],
      });
    return cells.get(key);
  }
  const at = (xy) => cell(d.origin[0] + xy[0] / 100, d.origin[1] + xy[1] / 100);
  const { fronts, plan, trees, lots, profiles, design, edge, ...rest } = d.fabric;
  const doors = d.buildings.map(() => []);
  const used = new Set();
  for (const [i, door] of d.doors.entries()) {
    const owner = at(d.buildings[door[1]][0]);
    // Keep original node IDs so paths that merge at a lane remain shared.
    for (let j = door[5]; j !== null && !owner.nodes[j]; j = d.nodes[j][2]) {
      owner.nodes[j] = d.nodes[j];
      used.add(j);
    }
    doors[door[1]].push([i, door, design?.paths[i], plan?.characters[i]]);
  }
  // A path may cross several tiles without passing another house.
  for (const j of used) {
    const node = d.nodes[j],
      next = node[2],
      owner = at(node);
    if (next !== null && !owner.nodes[j])
      owner.segments.push([j, node[0], node[1], d.nodes[next][0], d.nodes[next][1]]);
  }
  for (const [i, building] of d.buildings.entries()) {
    const part = at(building[0]);
    part.houses.push([i, building, lots[i], profiles[i], doors[i]]);
  }
  for (const [i, tree] of trees.entries()) cell(tree[0], tree[1]).trees.push([i, tree]);
  if (design) for (const garden of design.gardens) at(garden[1]).gardens.push(garden);
  const fabric = {
    ...rest,
    design: design && {
      lawns: design.lawns,
      courts: design.courts,
      courtLinks: design.courtLinks,
    },
  };
  const base = { id: d.id, name: d.name, origin: d.origin, bounds: d.bounds, lines: d.lines, fabric };
  return { base, parts: [...cells.values()] };
}

// Reassemble in source order. Visual variation and links depend on original
// indices, even when a neighbouring cell comes into view.
export function streetWindow(base, parts) {
  const buildings = [],
    buildingIds = [],
    doors = [],
    doorIds = [],
    nodes = [];
  const segments = parts.flatMap((p) => p.segments);
  for (const p of parts) Object.assign(nodes, p.nodes);
  const fabric = { ...base.fabric, lots: [], profiles: [], trees: [] };
  if (fabric.design) {
    fabric.plan = { characters: [] };
    fabric.design = { ...fabric.design, paths: [], gardens: parts.flatMap((p) => p.gardens) };
  }
  const byIndex = ([a], [b]) => a - b;
  const foliage = parts.flatMap((p) => p.trees).sort(byIndex);
  fabric.trees = foliage.map(([, tree]) => tree);
  const treeIds = foliage.map(([i]) => i);
  for (const [id, building, lot, profile, entries] of parts.flatMap((p) => p.houses).sort(byIndex)) {
    const index = buildings.length;
    buildings.push(building);
    buildingIds.push(id);
    fabric.lots.push(lot);
    fabric.profiles.push(profile);
    for (const [key, door, path, character] of entries) {
      const row = door.slice();
      row[1] = index;
      if (fabric.design) {
        fabric.design.paths.push(path);
        fabric.plan.characters.push(character);
      }
      doors.push(row);
      doorIds.push(key);
    }
  }
  return { ...base, fabric, buildings, buildingIds, doors, doorIds, nodes, segments, treeIds };
}
