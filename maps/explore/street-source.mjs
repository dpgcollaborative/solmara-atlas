import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";

let plans, edges;

// Registered streets and analytical views keep their original coordinates. The
// block plans are authored in the same local centimetres as the outer lanes.
// Bind each one to its own lot, gate and planting order before using indices.
export function fitBlock(id, edge, block) {
  if (!edge) throw Error("Missing parent street plan at " + id);
  const hash = createHash("sha256").update(JSON.stringify(edge)).digest("hex");
  if (hash !== block.source) throw Error("Review the local street alignment at " + id);
  const moves = new Map(edge.moves.map((move) => [move[0], move]));
  for (const move of block.moves) moves.set(move[0], move);
  const prune = new Set(block.prune);
  return {
    ...edge,
    moves: [...moves.values()],
    links: edge.links.concat(block.links),
    trees: edge.trees.filter((_, i) => !prune.has(i)).concat(block.plant),
    thin: edge.thin.concat(block.thin),
    bounds: edge.bounds.map((v, i) => (i < 2 ? Math.min : Math.max)(v, block.bounds[i])),
  };
}
export function planFor(tile) {
  if (!plans) {
    const raw = readFileSync(new URL("./settlement-plans.json.gz", import.meta.url));
    const data = JSON.parse(gunzipSync(readFileSync(new URL("./settlement-edges.json.gz", import.meta.url))));
    if (data.fronts !== createHash("sha256").update(raw).digest("hex"))
      throw Error("Rebuild the outskirts for the current street plans.");
    const blocks = JSON.parse(readFileSync(new URL("./street-blocks.json", import.meta.url), "utf8"));
    for (const [id, block] of Object.entries(blocks)) data.places[id] = fitBlock(id, data.places[id], block);
    plans = JSON.parse(gunzipSync(raw));
    edges = data.places;
  }
  const plan = plans[tile.id];
  const fingerprint = createHash("sha256").update(JSON.stringify(tile)).digest("hex");
  const fringe = edges[tile.id];
  if (fringe && fringe.source !== fingerprint) throw Error("Rebuild the outskirts at " + tile.id);
  if (tile.fabric.plan) return;
  if (plan?.source !== fingerprint)
    throw Error(
      "Street plan source changed at " + tile.id + ". Export --street-inputs and rebuild the plans."
    );
  const { moves, links, thin } = plan;
  return { moves, links, thin };
}

export function addStreetDesign(tile, place) {
  const fronts = planFor(tile);
  if (fronts) tile.fabric.fronts = fronts;
  const edge = edges[tile.id];
  if (edge) {
    const { moves, links, bounds, thin, trees } = edge;
    tile.fabric.edge = { moves, links, thin, trees };
    place.edge = bounds;
    if (tile.fabric.plan) place.branches = links.length;
  }
}
