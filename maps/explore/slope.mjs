import { localRelief } from "./atlas.mjs";
import { groundSample } from "./village-data.mjs";

// A low-pass sample keeps interpolated road crowns out of the landform
// and softens changes of gradient at the 100 m national cell boundaries.
function average(dem, x, y, radius) {
  let total = 0;
  for (const dx of [-radius, 0, radius]) {
    for (const dy of [-radius, 0, radius]) {
      const z = groundSample(dem, [x + dx, y + dy]);
      if (z === null) throw Error("Incomplete Orvan terrain");
      total += z;
    }
  }
  return total / 9;
}

export function hillsideRelief(id, dem) {
  if (id !== "ST-0904") throw Error("Review terrain extent outside Orvan");
  const local = localRelief(id);
  const midX = local.left + (local.width * local.step) / 2;
  const midY = local.top - (local.height * local.step) / 2;
  const size = 257,
    step = 8;
  const left = midX - (size * step) / 2,
    top = midY + (size * step) / 2;
  // Store signed row differences at 2 cm precision for tile compression.
  // The precision keeps the light smooth. It is not survey accuracy.
  const bytes = Buffer.alloc(size * size * 2);
  for (let j = 0; j < size; j++) {
    const y = top - (j + 0.5) * step;
    let previous = 40000;
    for (let i = 0; i < size; i++) {
      const x = left + (i + 0.5) * step;
      const distance = Math.max(Math.abs(x - midX), Math.abs(y - midY));
      const t = Math.max(0, Math.min(1, (492 - distance) / 112));
      const blend = t * t * (3 - 2 * t);
      const base = average(dem, x, y, 24);
      const z = blend ? base + blend * (average(local, x, y, 4) - base) : base;
      const height = Math.round(z * 50);
      bytes.writeInt16LE(height - previous, 2 * (j * size + i));
      previous = height;
    }
  }
  return { left, top, size, step, delta: bytes.toString("base64") };
}
