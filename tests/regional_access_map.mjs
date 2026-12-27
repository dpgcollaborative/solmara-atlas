import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const read = (path) => readFile(new URL("../" + path, import.meta.url), "utf8");
const study = runInNewContext((await read("data/service-journeys/journeys.js")) + "\nstudy");
const regionalMap = runInNewContext(
  (await read("scripts/regional_access_map.js")) + "\nregionalMap",
  {
    devicePixelRatio: 2,
    requestAnimationFrame(fn) {
      fn();
    },
    ResizeObserver: class {
      constructor(fn) {
        this.fn = fn;
      }
      observe(canvas) {
        canvas.resize = this.fn;
      }
    },
  },
);
const edges = study.network.edges;
const pyr = edges.find((e) => e.ferry === "FR-02");
const walk = edges.find((e) => !e.ferry && e.b === pyr.b);
const boarding = [
  { mode: "walk", xy: walk.xy, from: "Landing access", to: "Pyr jetty" },
  { mode: "ferry", xy: pyr.xy.toReversed(), from: "Pyr jetty", to: "Mainland jetty" },
];
const empty = { land: [], network: { edges: [] }, places: [] };
const colors = ["#985121", "#185da1", "#08665b"];

function record(width = 360, height = 380, data = study) {
  const strokes = [],
    labels = [],
    dots = [],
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
      this.dash = Array.from(dash);
    },
    stroke() {
      strokes.push({
        points: this.points,
        color: this.strokeStyle,
        dash: this.dash,
        width: this.lineWidth,
      });
    },
    arc(x, y, r) {
      dots.push({ x, y, r });
    },
    measureText(text) {
      return { width: text.length * 7 };
    },
    fillText(text, x, y, limit = Infinity) {
      labels.push({ text, x, y, r: Math.min(this.measureText(text).width, limit) / 2 });
    },
    setTransform() {
      strokes.length = labels.length = dots.length = 0;
    },
    save: noop,
    restore: noop,
    fill: noop,
    fillRect: noop,
    roundRect: noop,
    strokeText: noop,
    rect: noop,
    clip: noop,
    closePath: noop,
  };
  const canvas = {
    clientWidth: width,
    clientHeight: height,
    style: {},
    getContext: () => g,
    setPointerCapture: noop,
    addEventListener(type, handler) {
      events[type] = handler;
    },
  };
  const map = regionalMap(canvas, data);
  const trace = (color) => strokes.find((s) => s.color === color && s.points.length > 1);
  return { map, canvas, events, strokes, labels, dots, trace };
}

function checkLabels(labels, w, h) {
  for (const [i, { x, y, r, text }] of labels.entries()) {
    assert.ok(x - r >= 0 && x + r <= w && y > 7 && y < h - 7, text);
    assert.ok(x + r <= w - 60 || y - 7 >= 146, text + " under controls");
    for (const b of labels.slice(0, i))
      assert.ok(
        Math.abs(x - b.x) > r + b.r || Math.abs(y - b.y) > 15,
        text + " overlaps " + b.text,
      );
  }
}

test("J1 Pyr boarding uses the crossing bends and a distinct transfer point", () => {
  const { map, canvas, trace, labels, dots } = record(900, 630);
  map.show(boarding, -1);
  assert.equal(canvas.width, 1800);
  assert.equal(canvas.height, 1260);
  const ferry = trace(colors[1]);
  assert.ok(ferry.dash.length);
  assert.equal(ferry.points.length, pyr.xy.length);
  assert.deepEqual(ferry.points[0], trace(colors[0]).points.at(-1));
  assert.ok(ferry.points[0][1] > ferry.points.at(-1)[1]);
  assert.ok(
    dots.some(({ x, y, r }) => x === ferry.points[0][0] && y === ferry.points[0][1] && r >= 4),
  );
  for (const text of ["Landing access", "Pyr jetty", "Mainland jetty", "Pyr Island"])
    assert.ok(
      labels.some((l) => l.text === text),
      text,
    );
  checkLabels(labels, 900, 630);
  map.show([], -1);
  for (const text of ["Navaro", "Nor Island", "Pyr Island"])
    assert.ok(
      labels.some((l) => l.text === text),
      text,
    );
  checkLabels(labels, 900, 630);
});

test("selection magnifies the selected leg and fit restores its extent", () => {
  const { map, trace, labels } = record();
  const span = () => trace(colors[0]).points.at(-1)[0] - trace(colors[0]).points[0][0];
  map.show(boarding, -1);
  const full = span();
  map.show(boarding, 0);
  const close = span();
  assert.ok(close > full * 3);
  for (const text of ["Landing access", "Pyr jetty"])
    assert.ok(
      labels.some((l) => l.text === text),
      text,
    );
  // Keep both ends in frame so the offscreen segment filter does not shorten the trace.
  map.zoom(1.25);
  assert.ok(Math.abs(span() - 1.25 * close) < 1e-6);
  map.fit();
  assert.equal(span(), close);
});

test("no line is inferred across a gap or a single location, even at phone widths", () => {
  for (const [w, h] of [
    [280, 200],
    [350, 320],
    [740, 260],
  ]) {
    const { map, labels, strokes } = record(w, h, empty);
    const from = "Carrowen Harbour",
      to = "Pyr Village";
    for (let i = 0; i <= 24; i++) {
      const a = (i * Math.PI) / 12;
      const xy =
        i === 24
          ? [[0, 0]]
          : [
              [0, 0],
              [3000 * Math.cos(a), 3000 * Math.sin(a)],
            ];
      map.show([{ mode: "gap", xy, from, to }], -1);
      assert.ok(!strokes.some((s) => colors.includes(s.color)));
      for (const name of [from, to])
        assert.ok(
          labels.some((l) => l.text === name),
          name + " heading " + i,
        );
      checkLabels(labels, w, h);
    }
    map.show([{ mode: "walk", xy: [], from, to }], 0);
    assert.ok(!strokes.some((s) => colors.includes(s.color)));
  }
});

test("bus geometry stays clear of controls and responds to drag, pinch, wheel, keyboard and resize", () => {
  const { map, trace, events, canvas } = record(310, 280, empty);
  const route = () => trace(colors[2]).points;
  const span = () => route()[1][0] - route()[0][0];
  map.show([
    {
      mode: "bus",
      xy: [
        [100, 100],
        [1000, 500],
        [850, 230],
      ],
      from: "Wharf",
      to: "Market",
    },
  ]);
  const before = route();
  const length = span();
  for (const [x, y] of before) assert.ok(x > 10 && x < 250 && y > 10 && y < 270);
  const pointer = (pointerId, offsetX) => ({ pointerId, offsetX, offsetY: 120, button: 0 });
  events.pointerdown(pointer(1, 50));
  events.pointermove(pointer(1, 70));
  assert.ok(Math.abs(route()[0][0] - before[0][0] - 20) < 1e-6);
  events.pointerdown(pointer(2, 110));
  events.pointermove(pointer(2, 150));
  assert.ok(Math.abs(span() / length - 2) < 1e-6);
  events.pointercancel(pointer(1, 70));
  events.pointerup(pointer(2, 150));
  const [offsetX, offsetY] = route()[0];
  events.wheel({ offsetX, offsetY, deltaY: -100, deltaMode: 0, preventDefault() {} });
  assert.ok(span() > length * 2);
  assert.ok(Math.hypot(route()[0][0] - offsetX, route()[0][1] - offsetY) < 1e-6);
  events.keydown({ key: "Home", preventDefault() {} });
  assert.deepEqual(route(), before);
  canvas.clientWidth = 720;
  canvas.resize();
  assert.ok(span() > length);
});

test("a gap between actual Pyr ports carries no background sailing trace", () => {
  const { map, strokes } = record();
  map.show([{ ...boarding[1], mode: "gap" }], -1);
  assert.ok(!strokes.some((s) => s.color === "#719fae" || s.color === colors[1]));
});

test("a short walk does not queue every remote dashed road at street scale", () => {
  const { map, strokes } = record();
  const xy = edges.find((e) => e.kind === "terminal_link" && e.m < 10).xy;
  map.show([{ mode: "walk", xy, from: "Landing", to: "Quay" }], 0);
  const background = strokes.filter((s) => s.dash.length && s.color !== colors[0]);
  assert.ok(background.every((s) => s.points.length < 500));
});
