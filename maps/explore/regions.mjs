import assert from "node:assert/strict";

function bounds(points) {
  const x = points.map((p) => p[0]),
    y = points.map((p) => p[1]);
  return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)];
}

function area(ring) {
  let twice = 0;
  for (let i = 1; i < ring.length; i++) {
    const [x, y] = ring[i - 1],
      [u, v] = ring[i];
    twice += x * v - y * u;
  }
  return Math.abs(twice) / 2;
}

// Measure clearance from every edge, rejecting candidates outside or in holes.
function clearance(rings, x, y) {
  let inside = false,
    nearest = Infinity;
  for (const ring of rings) {
    for (let i = 1; i < ring.length; i++) {
      const [a, b] = ring[i - 1],
        [c, d] = ring[i];
      const dx = c - a,
        dy = d - b;
      if (b > y !== d > y && x < a + ((y - b) * dx) / dy) inside = !inside;
      const t = Math.max(0, Math.min(1, ((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy || 1)));
      nearest = Math.min(nearest, (x - a - t * dx) ** 2 + (y - b - t * dy) ** 2);
    }
  }
  return inside ? nearest : 0;
}

// A small grid is enough for display labels. Centroids can land offshore.
function labelPoint(polygons) {
  const largest = polygons.reduce((a, b) => (area(a[0]) > area(b[0]) ? a : b));
  const [west, south, east, north] = bounds(largest[0]);
  let best = 0,
    point;
  for (let i = 0; i < 24; i++) {
    for (let j = 0; j < 24; j++) {
      const x = west + ((i + 0.5) * (east - west)) / 24,
        y = south + ((j + 0.5) * (north - south)) / 24;
      const distance = clearance(largest, x, y);
      if (distance > best) {
        best = distance;
        point = [x, y];
      }
    }
  }
  assert.ok(point, "Missing interior label point");
  return point;
}

export function readRegions(features, places) {
  const controls = features("reconciled/population/areas.csv").map((f) => f.properties);
  const regions = [];
  for (const [level, layer] of [
    ["district", "adm2"],
    ["commune", "adm3"],
  ]) {
    const expected = new Map(controls.filter((p) => p.level === level).map((p) => [p.code, p]));
    const shapes = features("reference/solmara.gpkg", layer, "-t_srs", "EPSG:32744");
    for (const { properties: p, geometry } of shapes) {
      const { admin_code: id, parent_code: parent } = p;
      const name = p[layer + "_name"],
        control = expected.get(id);
      assert.ok(control && control.name === name && control.parent === parent, "Check P2 area " + id);
      expected.delete(id);
      assert.equal(geometry.type, "MultiPolygon", id);
      const rings = geometry.coordinates.flat();
      const xy = labelPoint(geometry.coordinates);
      const members = places.filter((place) => place[level + "Id"] === id);
      if (level === "commune")
        assert.ok(
          members.every((place) => place.districtId === parent),
          id
        );

      // Sum people before calculating any shares. A zero is a valid reach count.
      const counts = { residents: 0, older: 0, dry: 0, rain: 0, delay: 0 };
      for (const place of members) for (const key of Object.keys(counts)) counts[key] += place[key];
      assert.equal(counts.residents, p.residents, id);
      assert.equal(counts.residents, +control.residents, id);
      assert.equal(counts.older, +control.age65_plus, id);
      regions.push({ id, level, name, parent, xy, bounds: bounds(rings.flat()), rings, ...counts });
    }
    assert.equal(expected.size, 0, "Missing G2 areas for " + level);
  }
  return regions;
}

// Subdivide only grid squares that contain occupied entrances from different
// settlements. Every filled square then has exactly one value and click target.
// No number of people, ages or individual door locations go into this shape.
export function partitionBlocks(entrances) {
  const result = new Map([...entrances.keys()].map((id) => [id, []]));
  function split(points, size) {
    const tiles = new Map();
    for (const point of points) {
      const [x, y] = point;
      const w = Math.floor(x / size) * size,
        s = Math.floor(y / size) * size;
      const key = w + "," + s;
      if (!tiles.has(key)) tiles.set(key, { w, s, items: [] });
      tiles.get(key).items.push(point);
    }
    for (const { w, s, items } of tiles.values()) {
      const id = items[0][2];
      if (items.every((point) => point[2] === id)) result.get(id).push([w, s, size]);
      else {
        assert.ok(size > 18.75, "Indistinguishable settlement footprints at " + w + "," + s);
        split(items, size / 2);
      }
    }
  }
  split(
    [...entrances].flatMap(([id, points]) => points.map(([x, y]) => [x, y, id])),
    150
  );
  return result;
}
