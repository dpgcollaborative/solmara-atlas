import assert from "node:assert/strict";
import test from "node:test";
import { streetFeatures, streetTiles } from "./qgis-streets.mjs";
import { proposedCity } from "./urban.mjs";

test("street export keeps the two entrances and the annex when a plan moves a different home", () => {
  const ring = [0, 0, 100, 0, 100, 100, 0, 100];
  const raw = {
    id: "ST-0001",
    name: "Example",
    origin: [400000, 8800000],
    buildings: [0, 1, 2].map(() => [ring, "housing", 1, "tile", "#9d5346", "hip"]),
    doors: [
      ["One", 0, [0, 0, 0, -100], null, "D1", null],
      ["Two", 0, [100, 0, 100, -100], "ATM", "D2", null],
      ["Three", 1, [0, 0, 0, -100], null, "D3", null],
    ],
    lines: [
      ["road", "West Coast Road", [5, 6, 5, 6]],
      ["lane", "First", [0, -100, 500, -100]],
    ],
    nodes: [],
    fabric: {
      profiles: [0, 1, 2].map(() => [0, "house"]),
      lots: [ring, ring, ring],
      parks: [],
      gardens: [["beds", ring]],
      trees: [[400006, 8800005, 2, "shade"]],
      fronts: { moves: [[2, 300, -100, 1e7, 0, 300, -200]], links: [["path", [300, -100, 300, -200]]] },
    },
  };
  const rows = Array.from(streetFeatures(raw));
  const layer = (name) => rows.filter(([table]) => table === name);
  const houses = layer("proposed_buildings");
  assert.equal(houses.length, 3);
  assert.equal(houses[2][1].door_id, "");
  assert.deepEqual(
    layer("proposed_doors").map(([, a]) => a.map_id),
    [houses[0][1].map_id, houses[0][1].map_id, houses[1][1].map_id]
  );
  assert.equal(layer("proposed_doors")[1][1].site_id, "ATM");
  assert.deepEqual(layer("registered_doors")[2][2].coordinates, [400000, 8800000]);
  assert.deepEqual(layer("proposed_doors")[2][2].coordinates, [400003, 8800000]);
  assert.deepEqual(houses[1][2].coordinates[0][0], [400003, 8800000]);
  assert.equal(houses[1][1].moved, 1);
  assert.deepEqual(
    layer("streets").map(([, a]) => a.layout),
    ["registered", "proposed"]
  );
  assert.equal(layer("streets")[0][1].map_id, "ST-0001:street:1");
  assert.deepEqual(layer("gardens")[0][2].coordinates[0].at(-1), [400000, 8800000]);
  assert.deepEqual(layer("trees")[0][2].coordinates, [400006, 8800005]);
});

test("a published settlement exports the same ground plan as Maps", () => {
  const [raw] = streetTiles();
  const city = proposedCity(raw);
  const index = city.buildings.findIndex((b, i) => b !== raw.buildings[i]);
  assert.ok(index >= 0);
  const rows = Array.from(streetFeatures(raw));
  const [, attrs, geom] = rows.filter(([name]) => name === "proposed_buildings")[index];
  assert.equal(attrs.place_id, raw.id);
  const [x, y] = city.buildings[index][0];
  assert.deepEqual(geom.coordinates[0][0], [raw.origin[0] + x / 100, raw.origin[1] + y / 100]);
});

test("a change of approach does not imply a different footprint or door", () => {
  const raw = streetTiles().find((s) => s.id === "ST-0649");
  const houses = new Map(),
    doors = new Map();
  for (const [table, row, geometry] of streetFeatures(raw)) {
    if (!table.endsWith("_buildings") && !table.endsWith("_doors")) continue;
    const buildings = table.endsWith("_buildings");
    const seen = buildings ? houses : doors;
    const id = buildings ? row.map_id : row.door_id;
    const key = JSON.stringify(geometry.coordinates);
    if (table.startsWith("registered")) seen.set(id, key);
    else assert.equal(row.moved, Number(key !== seen.get(id)), id);
  }
  assert.ok(doors.size && houses.size);
});
