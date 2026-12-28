// Both QGIS geometry streams read the same local Maps edition.
import { readFileSync } from "node:fs";

export function parseTile(text, expected, version) {
  const source = text.trimEnd();
  if (!source.startsWith("solmaraTile(") || !source.endsWith(");")) throw Error("Invalid map tile");
  const [key, data, edition] = JSON.parse("[" + source.slice("solmaraTile(".length, -2) + "]");
  if (key !== expected) throw Error("Unexpected tile identifier " + key);
  if (!/^[0-9a-f]{16}$/.test(edition) || (version && version !== edition))
    throw Error("Unexpected edition at " + key);
  return { data, edition };
}

export function tile(key, expected) {
  return parseTile(readFileSync(new URL("../tiles/" + key + ".js", import.meta.url), "utf8"), key, expected);
}
