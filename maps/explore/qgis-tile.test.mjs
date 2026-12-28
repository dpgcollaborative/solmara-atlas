import { parseTile } from "./qgis-tile.mjs";
import assert from "node:assert/strict";
import test from "node:test";

test("both GIS streams accept CRLF checkouts and reject mixed releases", () => {
  const text = 'solmaraTile("ST-0649","tile","1234567890abcdef");\r\n';
  assert.equal(parseTile(text, "ST-0649").data, "tile");
  assert.throws(() => parseTile(text, "ST-0649", "ffffffffffffffff"), /edition/);
  assert.throws(() => parseTile(text, "ST-0516"), /identifier/);
});
