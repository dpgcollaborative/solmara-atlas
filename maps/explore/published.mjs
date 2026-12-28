// Supply a recursive GitHub tree on stdin. Comparison is read-only and optional.
// This checks the selected P2 raw inputs, not the parity of the apps or maps.
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { checkInputs, publishedSources } from "./atlas.mjs";

const { published } = checkInputs();
const { tree, truncated } = JSON.parse(readFileSync(0, "utf8"));
assert.ok(!truncated && Array.isArray(tree), "Incomplete upstream tree");
const files = new Map(tree.filter((f) => !f.type || f.type === "blob").map((f) => [f.path, f.sha]));
const changed = [];
for (const [name, { blob }] of publishedSources()) {
  if (files.get(name) !== blob) changed.push(name);
}
assert.equal(
  changed.length,
  0,
  "Review P2 inputs before changing editions. Differences in " + changed.join(", ")
);
console.log("All " + published + " published inputs match the selected P2 sources.");
