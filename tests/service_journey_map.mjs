import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { runInNewContext } from "node:vm";
import { gunzipSync } from "node:zlib";

const read = (path) => readFile(new URL("../" + path, import.meta.url), "utf8");
const source = await read("scripts/service_journey_map.js");
const { journeyMap, JourneyView } = runInNewContext(source + "\n({journeyMap, JourneyView})", {
  devicePixelRatio: 2,
  requestAnimationFrame: (fn) => fn(),
  ResizeObserver: class {
    constructor(fn) {
      this.resize = fn;
    }
    observe(canvas) {
      canvas.resize = this.resize;
    }
  },
});
const base = [301990, 8850875];
const start = { xy: base, label: "A home off Orchard Lane" };
const end = { xy: [302035, 8850900], label: "Community health centre" };
const journey = {
  start,
  end,
  phase: 0,
  coords: [base, [302020, 8850875], end.xy],
  land: [
    [
      [301000, 8851000],
      [303000, 8851000],
      [302000, 8850000],
    ],
  ],
  network: {
    places: { A: 1, B: 2 },
    edges: [
      { a: 1, b: 2, xy: [base, end.xy], ferry: "", vehicle: [true, true] },
      { a: 2, b: 3, xy: [end.xy, [302100, 8851100]], ferry: "F1" },
    ],
  },
};

test("fit keeps endpoints and detours clear of controls even for an island crossing", () => {
  const view = new JourneyView(320, 290);
  const points = [base, end.xy, [471234, 8900210], [460000, 8730940]];
  view.fit(points);
  for (const point of points) {
    const [x, y] = view.point(point);
    assert.ok(x > 10 && x < 320 - 58 && y > 64 && y < 290 - 45);
  }
  assert.ok(view.point(points[2])[1] < view.point(points[3])[1]);
  assert.ok(view.point(points[2])[0] > view.point(points[3])[0]);
  const [x, y] = view.point(points[2]);
  view.zoom(2.5, x, y);
  const [u, v] = view.point(points[2]);
  assert.ok(Math.hypot(x - u, y - v) < 1e-6, "zoom keeps the focused point fixed");
  view.fit([base, base]);
  assert.ok(Number.isFinite(view.s) && view.s > 0);
});

test("distance bar uses metres at a legible width across map scales", () => {
  const view = new JourneyView(360, 480);
  for (const scale of [0.0004, 0.006, 0.09, 0.5, 2, 48]) {
    view.s = scale;
    const m = view.scaleMetres();
    assert.ok(m * scale >= 24 && m * scale <= 110);
    assert.ok([1, 2, 5].includes(m / 10 ** Math.floor(Math.log10(m))));
  }
});

// Record actual draw commands including transforms, route styles and label positions.
function recording(width = 320, height = 325) {
  const strokes = [],
    labels = [],
    images = [],
    events = {};
  const noop = () => {};
  const g = {
    beginPath() {
      this.points = [];
    },
    moveTo(x, y) {
      this.points.push([x, y]);
    },
    lineTo(x, y) {
      this.points.push([x, y]);
    },
    setLineDash(dash) {
      this.dash = dash;
    },
    stroke() {
      strokes.push({
        ink: this.strokeStyle,
        width: this.lineWidth,
        points: this.points,
        dash: this.dash,
      });
    },
    drawImage(...args) {
      images.push(args);
    },
    measureText: (s) => ({ width: s.length * 7 }),
    fillText(text, x, y) {
      labels.push({ text, x, y });
    },
    fillRect: noop,
    strokeRect: noop,
    translate: noop,
    rotate: noop,
    setTransform: noop,
    save: noop,
    restore: noop,
    fill: noop,
    closePath: noop,
    scale: noop,
    arc: noop,
    rect: noop,
    clip: noop,
    roundRect: noop,
  };
  const canvas = {
    clientWidth: width,
    clientHeight: height,
    style: {},
    getContext: () => g,
    setPointerCapture: noop,
    setAttribute: noop,
    addEventListener(k, fn) {
      events[k] = fn;
    },
  };
  const map = journeyMap(canvas);
  return { map, canvas, strokes, labels, images, events };
}

test("routes and disconnections have different cartographic meaning", () => {
  for (const [overrides, ink] of [
    [{}, "#00695d"],
    [{ unknown: true }, "#705689"],
    [{ blocked: true, unknown: true }, "#9f3c30"],
  ]) {
    const { map, strokes, labels, canvas } = recording();
    map.show({ ...journey, ...overrides });
    assert.equal(canvas.width, 640);
    const trace = strokes.find((s) => s.ink === ink && s.points.length === 3);
    assert.ok(trace);
    if (overrides.blocked) assert.ok(trace.dash.length > 0);
    assert.ok(labels.some((t) => t.text === start.label));
    assert.ok(labels.some((t) => t.text === end.label));
  }
  for (const destination of [end.xy, base]) {
    const { map, strokes, labels } = recording();
    map.show({ ...journey, coords: [], blocked: true, end: { ...end, xy: destination } });
    assert.ok(!strokes.some((s) => ["#00695d", "#9f3c30", "#705689"].includes(s.ink)));
    const a = labels.find((t) => t.text === start.label);
    const b = labels.find((t) => t.text === end.label);
    assert.ok(Math.abs(a.y - b.y) > 25, "labels remain separate even at a shared stop");
  }
});

test("pinch, pan, keyboard, resize and fit use the same camera", () => {
  const { map, canvas, events, strokes } = recording();
  map.show(journey);
  const route = () =>
    strokes.findLast((s) => s.ink === "#00695d" && s.width === 4.6 && s.points.length === 3).points;
  const before = route();
  const pointer = (pointerId, offsetX, offsetY) => ({ pointerId, offsetX, offsetY, button: 0 });
  events.pointerdown(pointer(1, 50, 120));
  events.pointermove(pointer(1, 80, 120));
  assert.ok(Math.abs(route()[0][0] - before[0][0] - 30) < 1e-6);
  events.pointerdown(pointer(2, 120, 120));
  events.pointermove(pointer(2, 160, 120));
  const span = (p) => p.at(-1)[0] - p[0][0];
  assert.ok(Math.abs(span(route()) / span(before) - 2) < 1e-6);
  events.pointercancel(pointer(1, 80, 120));
  events.pointerup(pointer(2, 160, 120));
  events.keydown({ key: "Home", preventDefault() {} });
  assert.deepEqual(route(), before);
  map.zoom(1.6);
  assert.ok(span(route()) > span(before));
  map.fit();
  assert.deepEqual(route(), before);
  canvas.clientWidth = 690;
  canvas.resize();
  assert.ok(span(route()) > span(before));
});

test("M2 Orvan draws both terrain layers, roofs, steps and the proposal only in phase 1", async () => {
  const blob = await read("data/mobility-national/places/ST-0904.js");
  const local = JSON.parse(gunzipSync(Buffer.from(blob.split('"')[1], "base64")));
  local.tile = {};
  local.contextTile = {};
  const [a, b] = local.flights.find((row) => !row[2].startsWith("ENTRY:"));
  const coords = [local.nodes[a], local.nodes[b]];
  for (const phase of [0, 1]) {
    const { map, strokes, images } = recording(800, 540);
    map.show({
      local,
      phase,
      coords,
      start: { ...start, xy: coords[0] },
      end: { ...end, xy: coords[1] },
    });
    assert.deepEqual(
      images.map((im) => im[0]),
      [local.contextTile, local.tile],
    );
    assert.ok(
      strokes.some((s) => s.ink === "#684126"),
      "step treads visible",
    );
    assert.equal(
      strokes.some((s) => s.ink === "#297161"),
      Boolean(phase),
      "side ramp",
    );
    map.zoom(0.1);
    assert.ok(
      strokes.some((s) => s.ink === "#655e50"),
      "building edges visible",
    );
  }
});

test("both labels survive narrow landscape layouts with near-coincident or opposite pins", () => {
  for (const [w, h] of [
    [280, 200],
    [320, 220],
    [375, 320],
    [720, 240],
  ]) {
    for (let i = 0; i < 24; i++) {
      const angle = (Math.PI * i) / 12;
      const xy = [base[0] + Math.sin(angle) * 250, base[1] + Math.cos(angle) * 250];
      const { map, labels } = recording(w, h);
      map.show({ ...journey, end: { ...end, xy }, coords: [] });
      for (const { label } of [start, end]) {
        const marker = labels.find((t) => t.text === label);
        assert.ok(marker, w + " × " + h + " heading " + i * 15 + "° missing " + label);
        assert.ok(marker.x < w - 58 && marker.y > 14 && marker.y < h - 14);
      }
    }
  }
});
