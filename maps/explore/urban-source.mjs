import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { createHash } from "node:crypto";
import { pathToFileURL } from "node:url";
import { readOverview, checkInputs } from "./atlas.mjs";
import { readCapital } from "./capital-data.mjs";
import { mobilityDigest } from "./capital-walk.mjs";

// The local plan can change its own display geometry. The case stories,
// physical counters and regional service calculations stay on their editions.
export function urbanSource(chart, guide, versions, trees) {
  const town = chart.places.find((p) => p.id === guide.id);
  const counters = chart.sites.filter((s) => s.place === town.id);
  const [l, b, r, t] = guide.bounds;
  const near = ([x, y]) => x >= l - 550 && x <= r + 550 && y >= b - 550 && y <= t + 550;
  const nearby = (items) => items.filter((k) => k.xy.some(near)).map((k) => k.xy);
  return {
    place: town.id,
    reference: [versions.g2, versions.p2, mobilityDigest],
    origin: town.xy,
    trees,
    lock: [
      ...new Set([
        ...counters.map((s) => s.door).filter(Boolean),
        ...Object.values(guide.anchors).map((a) => a.id),
        "D-0649-213157", // Finch Road
        "D-0649-282372", // unnumbered courtyard west of the centre
      ]),
    ].sort(),
    sites: counters.filter((s) => !s.door && s.source === "register").map((s) => s.xy),
    walk: guide.walk.xy,
    coast: chart.islands.find((k) => k.name === "Solmara").xy,
    land: chart.regions.find((k) => k.id === town.communeId).rings,
    regional: nearby(chart.roads),
    rivers: nearby(chart.rivers),
    lakes: nearby(chart.lakes),
    fields: nearby(chart.fields),
  };
}

export const sourceKey = (source) => createHash("sha256").update(JSON.stringify(source)).digest("hex");
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const versions = checkInputs(),
    chart = readOverview(),
    { guide, fabric } = readCapital(chart);
  process.stdout.write(JSON.stringify(urbanSource(chart, guide, versions, fabric.trees)));
}

export function verifyUrban(plan, key, size) {
  if (plan.source !== key) throw Error("Navaro street study source changed. Rebuild the design before use.");
  if (
    plan.stats.gates !== size ||
    plan.characters.length !== size ||
    /[^0-4]/.test(plan.characters) ||
    plan.paths.length !== size ||
    plan.paths.some((m) => m.length % 2 || !m.every(Number.isSafeInteger))
  )
    throw Error("Review Navaro characters and paths");
  const kinds = new Set(["garden", "grove", "beds", "yard"]);
  if (
    !plan.gardens?.length ||
    plan.gardens.some(
      ([type, ring]) => !kinds.has(type) || ring.length !== 8 || !ring.every(Number.isSafeInteger)
    )
  )
    throw Error("Review Navaro garden plots");
  if (
    !plan.courts?.length ||
    plan.courtLinks?.length < 3 * plan.courts.length ||
    !plan.courtLinks?.every((r) => r.length === 4 && r.every(Number.isSafeInteger))
  )
    throw Error("Review Navaro court links");
  let previous = -1;
  for (const [i, x, y, u, v] of plan.moves) {
    if (
      ![i, x, y, u, v].every(Number.isSafeInteger) ||
      i <= previous ||
      i >= size ||
      Math.abs(Math.hypot(u, v) - 1e7) > 1
    )
      throw Error("Invalid Navaro move");
    previous = i;
  }
  if (plan.moves.length !== plan.stats.moved) throw Error("Missing Navaro move");
}

export function readUrban(chart, guide, versions, trees) {
  const data = JSON.parse(gunzipSync(readFileSync(new URL("./navaro-plan.json.gz", import.meta.url))));
  const source = urbanSource(chart, guide, versions, trees);
  verifyUrban(
    data,
    sourceKey(source),
    guide.areas.reduce((n, a) => n + a.doors, 0)
  );
  return data;
}
