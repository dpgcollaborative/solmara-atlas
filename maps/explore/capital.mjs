// The guide follows places in the address register. Neighbourhood names
// belong to doors, and do not define new administrative boundaries.
export const cityChapter = [
  { title: "Navaro", stops: [], next: "Visit the port" },
  { title: "Port centre", stops: ["myrtle", "office", "station", "bank"], next: "Civic quarter" },
  { title: "Civic quarter", stops: ["registry", "identity", "welfare"], next: "Market footway" },
  { title: "Market footway", stops: ["home"], next: "Hospital" },
  { title: "North west", stops: ["hospital", "university"], next: "North east" },
  { title: "Old Falcon Avenue", stops: ["falcon"], next: "South west" },
  { title: "South west", stops: ["coast", "moor"], next: "West hills" },
  { title: "Western extension", stops: ["garden", "elm", "shop"], next: "City view" },
];
export const neighbourhoods = [
  ["Port centre", 1, "#b85026"],
  ["North west", 4, "#237569"],
  ["North east", 5, "#385f98"],
  ["South west", 6, "#9c4865"],
  ["Western extension", 7, "#7d641e"],
];

// A4 includes concave buildings and both winding directions. Orient each
// exposed edge consistently in screen coordinates before painting facades.
export function facingWalls(points, [dx, dy]) {
  const area = points.reduce((sum, [x, y], i) => {
    const [u, v] = points[(i + 1) % points.length];
    return sum + x * v - y * u;
  }, 0);
  const walls = [];
  for (let i = 0; i < points.length; i++) {
    const p = points[i],
      q = points[(i + 1) % points.length];
    const [a, b] = area > 0 ? [p, q] : [q, p];
    if ((b[0] - a[0]) * dy - (b[1] - a[1]) * dx > 0) walls.push([a, b]);
  }
  return walls;
}

// Reserve the rotated street label's envelope, including its halo.
export function labelExtent(w, h, angle) {
  const c = Math.abs(Math.cos(angle)),
    s = Math.abs(Math.sin(angle));
  return [c * w + s * h, s * w + c * h];
}
