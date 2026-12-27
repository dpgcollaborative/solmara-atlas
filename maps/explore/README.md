# Solmara Maps

Build a single offline map from the Atlas checkout. The build needs Node 24, GDAL with PROJ data (`ogr2ogr`, `gdalwarp` and `gdal_translate` on PATH), the unpacked current geography and services, the partner exercises and Journey Costs. The browser only needs the resulting HTML and support for gzip via DecompressionStream.

Run from the root of the Atlas checkout. Pick an unused output path.

```sh
node --test maps/explore/*.test.mjs
node maps/explore/build.mjs /path/to/Solmara-Maps.html
node maps/explore/offline.mjs /path/to/Solmara-Maps.html
```

The last command uses Playwright with its Chromium channel. Supply a Playwright ES module path in `SOLMARA_PLAYWRIGHT` if installed elsewhere. An optional second argument names an existing directory for screenshots.

## Run a demonstration

- Start with Halvi. Compare dry and rainy days. Look at the 13:45 check-in, then the cash required before collection. The final choice compares a single successful collection with a return trip a week later.
- Switch to Nela. Pause on 16 March and ask which organisation has evidence of receipt. Advance to 24 March and vary the authorised civil response. Neither the notification nor any check awards a grant.
- In Explore, select Hospital access. Compare a rainy journey with an extra 15 minutes after a settlement stop. Select any settlement for the local counts. Use the search field for a place, service, story or address such as 4 Orchard Lane, Marindi.

Arrow keys step through a story. Use the target to recover the view after panning. A saved URL fragment selects the story, step, layer, selected feature and scenario choices. Raw file URLs refer to the current machine. When sharing the offline file, append the fragment to the recipient’s copy.

## Refreshing the map

The builder reads [G2](../../data/atlas.json) and [P2](../../data/services.json), verifies the relevant checksums and matches the [partner exercises](../../PARTNER-DEMOS.md) and [Journey Costs](../../JOURNEY-COSTS.md). It never writes to those packages. When an edition changes, review the affected stories, location joins and test expectations before changing the version checks. Local layers are compressed per settlement and loaded on demand, separate from the address search index. Route and story coordinates use UTM zone 44S metres. The national chart is simplified at small scale for display only.

Aerial is illustrative relief, roof colour and terrain texture. It supplies no imagery observations or land use survey. Street approaches are the modelled walks from the address package. The K1 ferry exercise has its own travel model. Nela’s checkpoints establish agency events, with no derived route between them. The viewer performs no live product queries.

[Apache 2.0](../../LICENSE) · [Azgaar notice](../../licenses/Azgaar-MIT.txt) · [Leaflet licence](../../licenses/Leaflet-BSD-2-Clause.txt)

## Check alignment before publishing

Use [the selected geography](../../REFERENCE.md) with [the selected population and services](../../RECONCILED.md). Keep the original 2026.5 service stories for historical playback. A confirmed match checks data provenance only. It cannot certify that two viewers or their travel models agree.

When checking an upstream update, supply a complete GitHub tree. This read-only comparison can run without fetching a working tree or switching branches.

```sh
gh api 'repos/dpgcollaborative/solmara-atlas/git/trees/main?recursive=1' | node maps/explore/published.mjs
```

On macOS, if using a QGIS bundle with command-line GDAL, set `QGIS_ROOT` to the installed application's Contents folder, then prefix the build and test commands with `PATH="$QGIS_ROOT/MacOS:$PATH" PROJ_DATA="$QGIS_ROOT/Resources/qgis/proj"` when those are the bundle's binary and projection folders.
