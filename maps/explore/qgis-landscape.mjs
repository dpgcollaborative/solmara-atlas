// EPSG:32744, one [layer, attributes, geometry] per line. Keep the G2 plots
// separate from the map's illustrative field patterns and canopy texture.
import { once } from "node:events";
import { pathToFileURL } from "node:url";
import { tile } from "./qgis-tile.mjs";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { gunzipSync } from "node:zlib";
import { fieldGroup, groundModel, patchNoise } from "./landscape.mjs";

const farms = ["#e6d59f", "#e9dfb4", "#c7dba4", "#b7cf9f", "#e4d7aa", "#cdda97"];
const meadows = ["#e6d49e", "#efe1af", "#d1df99", "#c8db9d", "#b8d099", "#d9dfa9"];
const terraces = ["#a6c85a", "#81a647", "#ddbb51", "#629959", "#c5cf69", "#c38f5b"];
const irrigated = ["#83c3bd", "#99c9a4", "#b2cb56", "#7bb656", "#e7c654", "#c1a864"];

// Reuse the viewer's subdivision of each strip at shared cross sections.
const fieldBeds = runInNewContext(
  readFileSync(new URL("./fields-draw.js", import.meta.url), "utf8") + "\nfieldBeds"
);

const inflate = (data) => gunzipSync(Buffer.from(data, "base64"));
function polygon(points) {
  const [x, y] = points[0];
  const last = points.at(-1);
  const ring = x === last[0] && y === last[1] ? points : [...points, points[0]];
  return { type: "Polygon", coordinates: [ring] };
}

function* villageFields({ id: place_id, origin: [e, n], fabric: { fields } }) {
  if (!fields) return;
  const { strips, hill, channels, ponds } = fields;
  const palette = hill ? terraces : irrigated;
  function metres(flat) {
    const points = [];
    for (let i = 0; i < flat.length; i += 2) points.push([e + flat[i] / 100, n + flat[i + 1] / 100]);
    return points;
  }
  for (const [i, [seed, ring, arm]] of strips.entries()) {
    const points = metres(ring);
    for (const [j, bed] of fieldBeds(points, hill, i).entries()) {
      const tone = j ? (seed + 1 + ((i * 11 + j * 7) % 5)) % 6 : seed;
      const kind = hill ? "terrace" : tone < 2 ? "flooded" : "planted";
      yield ["field_beds", { place_id, kind, tone, colour: palette[tone] }, polygon(bed)];
    }
    if (hill || arm) {
      const coordinates = points.slice(0, points.length / 2);
      yield ["field_edges", { place_id, kind: hill ? "wall" : "arm" }, { type: "LineString", coordinates }];
    }
  }
  for (const line of channels)
    yield ["field_channels", { place_id }, { type: "LineString", coordinates: metres(line) }];
  for (const ring of ponds) yield ["field_ponds", { place_id }, polygon(metres(ring))];
}

// Batch the centres drawn by ruralPaint into 4 x 4 cells for spatial indexing.
// The group shade is the mean woodland tint across its crowns, not a tree count.
function* canopy(dem, wood) {
  const { width, height, step, left, top } = dem;
  for (let row = 0; row < height; row += 4)
    for (let col = 0; col < width; col += 4) {
      const coordinates = [];
      let sum = 0;
      for (let y = row; y < Math.min(row + 4, height); y++)
        for (let x = col; x < Math.min(col + 4, width); x++) {
          const tint = wood[y * width + x];
          if (tint < 96) continue;
          const count = Math.floor((tint / 17) * patchNoise(x, y, 7));
          const cx = (x + 0.1 + 0.8 * patchNoise(x, y, 12)) * step;
          const cy = (y + 0.1 + 0.8 * patchNoise(x, y, 13)) * step;
          for (let k = 0; k < count; k++) {
            const dx = cx + (patchNoise(x, y, 31 + k) - 0.5) * 79;
            const dy = cy + (patchNoise(x, y, 51 + k) - 0.5) * 79;
            coordinates.push([left + dx, top - dy]);
          }
          sum += count * tint;
        }
      if (coordinates.length) {
        const shade = Math.round(sum / coordinates.length);
        yield ["canopy", { shade }, { type: "MultiPoint", coordinates }];
      }
    }
}

export function* landscape() {
  const { data, edition } = tile("overview");
  const atlas = JSON.parse(inflate(data.overview));
  for (const { xy, tone } of atlas.fields) yield ["farm_plots", { tone, colour: farms[tone] }, polygon(xy)];
  for (const [x, y, turn, mask] of atlas.meadows)
    for (const [k, { xy, tone }] of fieldGroup(x, y, turn).entries())
      if (mask & (1 << k)) yield ["meadows", { tone, colour: meadows[tone] }, polygon(xy)];
  for (const { id } of Object.values(data.villages))
    yield* villageFields(JSON.parse(inflate(tile(id, edition).data)));
  const grid = inflate(data.grid);
  const heights = new Int16Array(grid.buffer, grid.byteOffset, grid.length / 2);
  const { wood } = groundModel(data.dem, heights, atlas.cover, atlas.places);
  yield* canopy(data.dem, wood);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  for (const feature of landscape())
    if (!process.stdout.write(JSON.stringify(feature) + "\n")) await once(process.stdout, "drain");
}
