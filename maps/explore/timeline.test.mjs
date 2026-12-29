import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { storyState, linkFor } from "./core.mjs";
import { styleFor } from "./thematic.mjs";
test("share and restore time slices without inventing missing years or leaking time into other layers", () => {
  for (const [topic, at] of [
    ["urban", 1979],
    ["population", 2007],
    ["infrastructure", 1967],
  ]) {
    const s = storyState("#explore/1?layer=history&topic=" + topic + "&at=" + at + "&pick=XS-0101");
    assert.equal(s.layer, "history");
    assert.equal(s.at, at);
    assert.equal(s.topic, topic);
    assert.equal(styleFor(s, "commune"), "history");
    assert.deepEqual(storyState(linkFor(s)), s);
    assert.doesNotMatch(linkFor({ ...s, layer: "places" }), /topic=|at=/);
  }
  assert.equal(storyState("#explore/1?layer=history&topic=urban&at=1967").at, 2026);
  assert.equal(storyState("#explore/1?layer=history&topic=infrastructure").at, 2025);
  assert.equal(storyState("#explore/1?layer=history&topic=other").topic, "population");
});

test("the timeline keeps its panel while the first request is pending or unavailable", () => {
  const ui = readFileSync(new URL("./history-ui.js", import.meta.url), "utf8");
  const [loading, failed] = runInNewContext(
    ui +
      `
      historyPending = true;
      const pendingPanel = historyPanel();
      historyPending = false;
      historyError = true;
      [pendingPanel, historyPanel()];
    `,
    { atlas: { regions: [] }, document: { addEventListener() {} }, layerBar: () => "" }
  );
  for (const html of [loading, failed]) assert.match(html, /^<section class="timeline">.*<\/section>$/s);
  assert.match(loading, /role="status"/);
  assert.match(failed, /id="historyRetry"/);
});
