// Transport only. The full-resolution terrain, linework, hospital network
// and town prints stay byte-for-byte recoverable from the public files.
import { gzipSync, gunzipSync } from "node:zlib";
import { encodeLines } from "./chart-lines.mjs";
import { outline } from "./core.mjs";

const pack = (value) => gzipSync(Buffer.isBuffer(value) ? value : JSON.stringify(value)).toString("base64");

export function restoreHeights(samples) {
  let prev = 0;
  for (let i = 0; i < samples.length; i++) {
    const n = samples[i];
    samples[i] = n === -32768 ? -9999 : prev + n;
    prev = Math.max(0, samples[i]);
  }
  return samples;
}

export function splitChart(vectors, dem, grid) {
  const raw = gunzipSync(Buffer.from(grid, "base64"));
  const source = new Int16Array(raw.buffer, raw.byteOffset, raw.length / 2);
  if (dem.width % 3 || dem.height % 3 || source.length !== dem.width * dem.height)
    throw Error("Unexpected elevation grid");
  // Sample the middle of each 3x3 cell, never shift the map origin.
  const preview = new Int16Array(source.length / 9);
  const delta = new Int16Array(source.length);
  let prev = 0,
    j = 0;
  for (let i = 0; i < source.length; i++) {
    const n = source[i];
    if (n < 0 && n !== -9999) throw Error("Unknown elevation sentinel");
    if (i % 3 === 1 && Math.floor(i / dem.width) % 3 === 1) preview[j++] = n;
    delta[i] = n === -9999 ? -32768 : n - prev;
    prev = Math.max(0, n);
  }
  const contourBounds = vectors.contours.map(({ height, xy }) => {
    let west = Infinity,
      south = Infinity,
      east = -Infinity,
      north = -Infinity;
    for (const [x, y] of xy) {
      west = Math.min(west, x);
      east = Math.max(east, x);
      south = Math.min(south, y);
      north = Math.max(north, y);
    }
    return [height, Math.floor(west), Math.floor(south), Math.ceil(east), Math.ceil(north)];
  });
  const detail = {
    relief: { dem, grid: pack(Buffer.from(delta.buffer)) },
    access: vectors.reach.roads,
  };
  // Only affected districts are requested. Keep the measured town extent
  // and the 150 m inhabited-block silhouettes on the first view.
  for (const p of vectors.places) {
    const name = "towns-" + p.districtId.slice(3);
    (detail[name] ??= {})[p.id] = p.print;
    p.print = [null, null, null, null, p.print[4]];
  }
  vectors.reach.roads = [];
  for (const [key, groups] of Object.entries({
    water: ["islands", "lakes", "rivers"],
    roads: ["roads", "boundaries"],
    contours: ["contours"],
  })) {
    const fine = {};
    for (const name of groups) {
      fine[name] = vectors[name];
      // The ordinary distant drawing already uses 18 m. Keep that same
      // line through refinement, including both endpoints of every road.
      vectors[name] = fine[name]
        .filter((f) => name !== "contours" || f.height % 500 === 0)
        .map((f) => ({ ...f, xy: outline(f.xy, 18) }));
    }
    detail[key] = encodeLines(fine);
  }
  return {
    starter: {
      contourBounds,
      dem: { ...dem, width: dem.width / 3, height: dem.height / 3, step: dem.step * 3 },
      grid: pack(Buffer.from(preview.buffer)),
      overview: pack(encodeLines(vectors)),
    },
    detail,
  };
}
