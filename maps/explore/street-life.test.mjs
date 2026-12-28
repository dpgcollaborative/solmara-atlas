import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { features, readOverview } from "./atlas.mjs";
import { readAddressPlace } from "./local.mjs";
import { plantEdges, settlementStyles } from "./settlement-data.mjs";
import { quayDetails } from "./quays.mjs";
import { fits } from "./capital-greens.mjs";
import { streetLife } from "./street-life.mjs";

const chart = readOverview(),
  styles = settlementStyles(chart),
  plant = plantEdges(chart);
const crossings = ["crossings", "street_crossings", "net_crossings"].flatMap((layer) =>
  features("reference/solmara.gpkg", layer, "-t_srs", "EPSG:32744").map((f) => f.geometry.coordinates)
);

for (const id of ["ST-0012", "ST-0516", "ST-0692", "ST-0904"]) {
  test(id + " street illustrations fit their roads, away from doors, crossings and roofs", () => {
    const raw = readAddressPlace(id),
      style = styles.get(id);
    const tile = { id, origin: chart.places.find((p) => p.id === id).xy };
    const quay = ["ST-0012", "ST-0516"].includes(id) ? quayDetails(tile, raw, chart, style) : null;
    const fabric = { quay, trees: plant(raw, style, quay?.apron.flat(), true) };
    const life = streetLife(tile, raw, chart, style, fabric);
    assert.deepEqual(life, streetLife(tile, raw, chart, style, fabric));
    assert.ok(life.some((r) => r[3] === "walk"));
    if (id === "ST-0904") assert.ok(life.every((r) => r[3] === "walk"));
    else
      for (const kind of ["car", "truck", "cycle"])
        assert.ok(
          life.some((r) => r[3] === kind),
          kind
        );
    if (style === "Irrigated plots") {
      const byStore = life.filter(([x, y]) => Math.hypot(x - 296439, y - 8852072) < 55);
      assert.ok(byStore.some((r) => r[3] === "truck"));
    }
    const shore = raw.areas.find(([k]) => k === "land")[2];
    const roads = raw.lines.filter(([k]) => k === "road");
    for (const [i, [x, y, angle, kind]] of life.entries()) {
      assert.ok(Number.isFinite(angle));
      const motor = kind === "car" || kind === "truck";
      const r = { car: 2.5, truck: 3.2, cycle: 1.1, walk: 0.6 }[kind];
      if (motor) assert.equal(roads.filter(([, , flat]) => !fits(flat, x, y, 4)).length, 1);
      if (quay) assert.ok(fits(quay.apron.flat(), x, y, r, "outside"));
      assert.ok(fits(shore, x, y, r, "inside"));
      for (const [a, b] of crossings) assert.ok(Math.hypot(x - a, y - b) >= 20 + r);
      for (const [a, b] of life.slice(0, i)) assert.ok(Math.hypot(x - a, y - b) >= 8);
      for (const [k, , line] of raw.lines)
        if (k === "river" || k === "path") assert.ok(fits(line, x, y, r + (k === "river" ? 14 : 1)));
      for (const d of raw.doors) assert.ok(fits(d.path, x, y, r + 1));
      for (const [, roof] of raw.buildings) assert.ok(fits(roof, x, y, r, "outside"));
    }
  });
}

test("the painter culls distant and offscreen figures and honours the aerial palette", () => {
  const script = readFileSync(new URL("./street-life-draw.js", import.meta.url), "utf8");
  function paint(scale, night, box) {
    const colors = [];
    const ctx = new Proxy(
      {},
      {
        get: () => () => {},
        set(_obj, key, value) {
          if (key === "fillStyle") colors.push(value);
          return true;
        },
      }
    );
    const draw = runInNewContext(script + "\ndrawStreetLife", {
      ctx,
      scale,
      night,
      box,
      originX: 0,
      originY: 0,
    });
    const life = ["car", "truck", "cycle", "walk"].map((kind, i) => [i * 12, 0, 0, kind, i]);
    draw({ fabric: { life } }, {});
    return colors;
  }
  const box = [-10, -10, 50, 10];
  assert.deepEqual(paint(0.25, false, box), []);
  assert.deepEqual(paint(4, false, [90, 90, 100, 100]), []);
  assert.notDeepEqual(paint(4, true, box), paint(4, false, box));
});
