import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";

let plans, edges;
export function planFor(tile) {
  if (!plans) {
    const raw = readFileSync(new URL("./settlement-plans.json.gz", import.meta.url));
    const data = JSON.parse(gunzipSync(readFileSync(new URL("./settlement-edges.json.gz", import.meta.url))));
    if (data.fronts !== createHash("sha256").update(raw).digest("hex"))
      throw Error("Rebuild the outskirts for the current street plans.");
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
