import { test } from "node:test";
import assert from "node:assert/strict";
import { facingWalls } from "./capital.mjs";
import { urbanEntrance, urbanMaterials, urbanFacade, urbanRoof } from "./urban-architecture.mjs";

function building(fields = {}) {
  const item = {
    i: 17,
    district: "port",
    use: "housing",
    profile: [0, "apartments", "plain"],
    floors: 5,
    colour: "#ccc5b4",
    material: "concrete",
    form: "flat",
    ...fields,
  };
  return Object.freeze({ ...item, materials: urbanMaterials(item) });
}

function canvas() {
  const rects = [],
    transforms = [];
  let depth = 0;
  return {
    rects,
    transforms,
    save() {
      depth++;
    },
    restore() {
      depth--;
    },
    transform(...matrix) {
      transforms.push(matrix);
    },
    fillRect(x, y, w, h) {
      assert.ok([x, y, w, h].every(Number.isFinite) && w > 0 && h > 0);
      assert.ok(this.fillStyle);
      rects.push({ x, y, w, h, colour: this.fillStyle });
    },
    check() {
      assert.equal(depth, 0);
      for (const matrix of transforms) assert.ok(matrix.every(Number.isFinite));
    },
  };
}

test("walls vary within and across districts while roof paint and selection stay legible", () => {
  const paints = Array.from({ length: 24 }, (_, i) => building({ i }).materials);
  assert.ok(new Set(paints.map((m) => m.wall)).size >= 3);
  assert.ok(paints.every((m) => m.roof === "#ccc5b4"));
  assert.deepEqual(paints[17], building().materials);
  assert.notDeepEqual(paints[17], building({ district: "hills" }).materials);
  const lit = building({ lit: true }).materials;
  assert.equal(lit.wall, "#f5c286");
  assert.equal(lit.roof, "#df864b");
});

test("only the wall carrying the registered entrance has a door, including off-centre gates", () => {
  const face = (gate) => {
    const ctx = canvas();
    urbanFacade(ctx, building(), 14, 14, gate);
    return ctx.rects.filter((r) => r.y === 0 && r.h > 0.6 && r.w > 0.6);
  };
  assert.deepEqual(face(null), []);
  for (const gate of [1.32, 6, 12.77]) {
    const doors = face(gate);
    assert.equal(doors.length, 1);
    assert.ok(Math.abs(doors[0].x + doors[0].w / 2 - gate) < 1e-6);
  }
});

test("each storey has its own bays, with finer detail withheld at street overview scale", () => {
  function face(item, lift) {
    const ctx = canvas();
    urbanFacade(ctx, item, 12, lift, null);
    ctx.check();
    for (let level = 0; level < item.floors; level++) {
      assert.ok(ctx.rects.some((r) => r.y >= level && r.y + r.h <= level + 1 && r.h > 0.35 && r.w < 6));
    }
    assert.ok(ctx.rects.every((r) => r.y >= 0 && r.y + r.h <= item.floors + 1e-8));
    return ctx.rects;
  }
  const block = building();
  assert.ok(face(block, 4).length < face(block, 18).length);
  const home = building({ floors: 2, profile: [0, "house", "plain"] });
  assert.notDeepEqual(
    face(home, 8),
    face(building({ ...home, profile: [0, "shop-house", "awning"], use: "mixed" }), 8)
  );
  assert.deepEqual(face(home, 8), face(home, 8));
});

test("the same two storeys read differently on a house, court, shop and apartment block", () => {
  for (const lift of [4, 14]) {
    function windows(kind) {
      const item = building({
        i: 2,
        floors: 2,
        profile: [0, kind, "plain"],
        use: kind === "shop-house" ? "mixed" : "housing",
      });
      const ctx = canvas();
      urbanFacade(ctx, item, 12, lift, null);
      ctx.check();
      return ctx.rects.filter((r) => r.colour === item.materials.glass);
    }
    const house = windows("house"),
      court = windows("courtyard house"),
      flats = windows("apartments"),
      shop = windows("shop-house");
    assert.ok(house.length > 0 && house.length < flats.length);
    assert.ok(court.length > 0 && court[0].y > house[0].y && court[0].h < house[0].h);
    assert.ok(shop[0].y < house[0].y && shop[0].h > house[0].h);
    for (const bays of [house, court, flats, shop])
      assert.deepEqual([...new Set(bays.map((r) => Math.floor(r.y)))], [0, 1]);
  }
});

test("wide apartment walls have vertical accents that follow the recorded height", () => {
  for (const floors of [1, 2, 6]) {
    const item = building({ floors });
    const ctx = canvas();
    urbanFacade(ctx, item, 28, 8, null);
    const stacks = ctx.rects.filter(
      (r) => r.y > 0 && r.y < 0.2 && r.y + r.h === floors && r.colour === item.materials.trim
    );
    assert.ok(stacks.length >= 2 && stacks.every((r) => r.x >= 0 && r.x + r.w <= 28));
    ctx.check();
  }
});

test("a domestic roof uses a timber shade instead of an apartment stair enclosure", () => {
  function roof(kind) {
    const ctx = canvas();
    const item = building({ i: 2, floors: 2, profile: [0, kind, "plain"] });
    urbanRoof(
      ctx,
      item,
      [
        [0, 0],
        [36, 0],
        [36, 30],
        [0, 30],
      ],
      3
    );
    ctx.check();
    return ctx.rects;
  }
  const slats = (r) => r.w < 0.3 && r.h > 1;
  assert.ok(roof("house").filter(slats).length >= 3);
  assert.ok(roof("courtyard house").filter(slats).length >= 3);
  assert.equal(roof("apartments").filter(slats).length, 0);
});

test("rooftop detail follows the rotated roof, leaves small stores alone and restores the transform", () => {
  const paint = (item, p, scale) => {
    const ctx = canvas();
    urbanRoof(
      ctx,
      item,
      p.map(([x, y]) => [x * scale, y * scale]),
      scale
    );
    ctx.check();
    return ctx;
  };
  const corners = [
    [2, 3],
    [2, 15],
    [10, 15],
    [10, 3],
  ];
  const slab = paint(building(), corners, 7);
  assert.ok(slab.rects.length > 0);
  assert.equal(slab.transforms.length, 1);
  assert.ok(Math.abs(slab.transforms[0][0]) < 1e-6);
  const store = building({ use: "store", form: "gable", material: "metal", floors: 1 });
  assert.equal(
    paint(
      store,
      [
        [0, 0],
        [0, 2.6],
        [2.6, 2.6],
        [2.6, 0],
      ],
      7
    ).rects.length,
    0
  );
  const tiles = building({ form: "gable", material: "tile" });
  const metal = building({ form: "gable", material: "metal" });
  assert.notDeepEqual(paint(tiles, corners, 10).rects, paint(metal, corners, 10).rects);
  assert.equal(paint(tiles, corners, 2).rects.length, 0);
});

test("compact roof equipment keeps its clear space and shade can sit at either end of the parapet", () => {
  function roof(i, accessory) {
    const ctx = canvas();
    urbanRoof(
      ctx,
      building({ i, profile: [0, "apartments", accessory] }),
      [
        [0, 0],
        [24, 0],
        [24, 14],
        [0, 14],
      ],
      2
    );
    return ctx.rects;
  }
  for (const kind of ["solar", "vent", "tank"]) assert.deepEqual(roof(17, kind), []);
  const positions = Array.from({ length: 12 }, (_, i) => roof(i, "plain")[0].x);
  assert.ok(positions.some((x) => x < 6) && positions.some((x) => x > 6));
});

test("domestic shutters stop above the shop windows", () => {
  const item = building({ i: 1, use: "mixed", floors: 2, profile: [0, "shop-house", "awning"] });
  const ctx = canvas();
  urbanFacade(ctx, item, 12, 16, 5);
  const screens = ctx.rects.filter((r) => r.colour === item.materials.trim && r.h > 0.3 && r.w < 0.65);
  assert.ok(screens.length && screens.every((r) => r.y >= 1));
});

// Resolve the physical face in signed centimetres, before camera rounding.
test("a corner entrance follows its approach and picks only one wall at every scale", () => {
  const ccw = [0, 0, 1000, 0, 1000, 800, 0, 800];
  const cw = [0, 0, 0, 800, 1000, 800, 1000, 0];
  for (const ring of [ccw, cw]) {
    const [a, b, t] = urbanEntrance(ring, [1000, 0, 1450, 0]);
    assert.deepEqual(
      [ring[2 * a], ring[2 * a + 1], ring[2 * b], ring[2 * b + 1], t],
      [1000, 800, 1000, 0, 8]
    );
    const [i, j, u] = urbanEntrance(ring, [1000, 0, 1000, -250]);
    assert.deepEqual([ring[2 * i], ring[2 * i + 1], ring[2 * j], ring[2 * j + 1], u], [1000, 0, 0, 0, 0]);
    assert.equal(urbanEntrance(ring, [560, 0, 560, -150])[2], 4.4);
    assert.equal(urbanEntrance(ring, [560, 120, 560, -150]), null);
    assert.equal(urbanEntrance(ring, null), null);
  }
  const rotated = [3100, 4400, 3900, 5000, 3420, 5640, 2620, 5040];
  for (const scale of [4, 9.831, 10, 19]) {
    const points = [];
    for (let i = 0; i < rotated.length; i += 2)
      points.push([12 + (rotated[i] * scale) / 100, 100 - (rotated[i + 1] * scale) / 100]);
    const [a, b, metres] = urbanEntrance(rotated, [3900, 5000, 4020, 4840]);
    const hits = facingWalls(points, [-0.2 * scale, -scale]).filter(
      ([x, y]) => x === points[a] && y === points[b]
    );
    assert.equal(hits.length, 1);
    assert.equal(metres, 0);
  }
});
