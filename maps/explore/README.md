# Solmara Maps

[Open the country](../../index.html) · [Choose a demo](../../index.html#demos) · [Follow Halvi](../../index.html#halvi/1) · [Follow Nela](../../index.html#nela/1)

## Present offline

Open `index.html` in a recent browser with JavaScript and gzip support through DecompressionStream. The opening map reads only the overview. It loads street geometry by settlement and the address index on demand. Keep the folder together. The 3D views require WebGL 2.

Use **Demos** to move between guided stories, workshops, maps and the archive. The back button returns from a companion page. Bookmarks such as `index.html?view=marindi#map` retain the original interactive service map and language. Open [the story page](../../stories.html) directly for its original downloads.

To take all the presentation views to another computer, run the following command at the checkout root with Python 3.11 or later. Pick a new output file. This works from a compact checkout and omits the specialist studies.

```sh
python3 -B scripts/package_demos.py --output ../Solmara-Demos.zip
```

Extract the entire archive and open its `index.html`. The two guided stories, country, addresses, workshops, maps and older downloads run without a server. Background readings and external references may need internet access or the research data.

## Restore the research files

The [data manifest](../../data/atlas-pack.json) records the relative path, size and SHA-256 digest of each large input. Use the matching **Solmara-Atlas-Data.zip** with a trusted checkout. Leave the ZIP outside the checkout. Allow at least 8 GB of free space on a filesystem that supports hard links. From the checkout root, run the following commands.

```sh
python3 -B scripts/atlas_data_pack.py restore --manifest data/atlas-pack.json --archive ../Solmara-Atlas-Data.zip
python3 -B scripts/atlas_data_pack.py check --manifest data/atlas-pack.json
python3 -B scripts/reference_release.py current
python3 -B scripts/reconcile_release.py current
```

The installer stages missing files and checks every archive entry before it installs them. Matching files stay in place. If it reports a conflict, keep the current file and compare the editions in separate folders. The data manifest covers the additional research files. The checkout includes the Marindi scene, the G2 checksum list and the earlier district with its two version files. These let the street tests compare both editions. The archive verifies the same four inputs during a restore. The presence of a checksum list alone does not mean every research file is installed.

With a compact checkout, run the following checks before sharing a new demo. The full map build and the complete geography checks require the restored data.

```sh
python3 -B -m unittest discover -s tests -p 'test_*.py'
node --test tests/*.js tests/test_river_names.mjs world/*.test.mjs maps/explore/{core,entry,thematic}.test.mjs
```

## Build the map

Use Node 24, GDAL with matching PROJ data (`ogr2ogr`, `gdalwarp` and `gdal_translate` on PATH), the restored research files, the partner exercises and Journey Costs. Run from the checkout root. Choose unused output paths.

```sh
node --test maps/explore/*.test.mjs
node maps/explore/build.mjs --site ../map-output
node maps/explore/build.mjs ../Solmara-Maps.html
```

The first build writes the homepage, an offline copy of the coverage map and the complete set of map tiles. Install `index.html`, `maps/coverage.html` and `maps/tiles/` together in a fresh copy of the checkout. The build directory alone lacks the companion pages. Add `--full` after the directory name to expose the **Studies** menu on a computer that has the research files. Use the ordinary build for a web host or a compact checkout.

The second build makes a single HTML file with the same map data and two stories, suitable for a presentation without the companion applications.

Use Playwright with its Chromium channel for the browser checks. Set `SOLMARA_PLAYWRIGHT` to an installed Playwright ES module path if needed. Run these after installing the generated files. Use `full` in place of `site` for a research installation.

```sh
node tests/maps_entry.mjs
node tests/maps_layers.mjs index.html
node tests/maps_demos.mjs index.html site
node tests/maps_companions.mjs index.html site
node maps/explore/offline.mjs index.html
node maps/explore/offline.mjs ../Solmara-Maps.html
```

The same `maps_demos.mjs` and `maps_companions.mjs` tests accept the extracted ZIP’s homepage with `site`, or the single file with `portable`. Supply a screenshot directory as the last argument to `maps_demos.mjs`, `maps_layers.mjs` or `offline.mjs`.

## Run a demonstration

- Start with Halvi. Compare dry and rainy days. Look at the 13:45 check-in, then the cash required before collection. The final choice compares a single successful collection with a return trip a week later.
- Switch to Nela. Pause on 16 March and ask which organisation has evidence of receipt. Advance to 24 March and vary the authorised civil response. Neither the notification nor any check awards a grant.
- Open [Age 65+](../../index.html#explore/1?layer=older). Compare **Share** and **People**, then select Marindi district, Marindi commune and Marindi town in turn. Use the layer menu to compare the same place with hospital access. Use the globe for a national comparison.
- Open [Hospital access](../../index.html#explore/1?layer=access). Compare dry and rainy journeys, then add 15 minutes at settlement proxies. Follow **Show travel times on roads and trails** or zoom into a commune. Search for **4 Orchard Lane, Marindi** for a journey that includes the walk to the network.
- Select a service layer. Each number counts directory entries in a district, commune or settlement. A double ring groups nearby locations. At street scale, select a location to see which entries share it. A listing may represent a proposal, a scenario or a visiting service.

Arrow keys step through a story. Use the target to recover the view after panning. A saved URL fragment selects the story, step, layer, selected feature and scenario choices. Raw file URLs refer to the current machine. When sharing the offline file, append the fragment to the recipient’s copy.

## Reading the colours

Districts and communes use their own population totals. The Age 65+ key spans 5.5% to 8% at every scale. The end colours include lower and higher values. Read the actual share and counts on the label or in the list. A small settlement can have a high share with few people aged 65 or older. In **People**, circle area follows the count, with a size key for the current zoom.

The age layer marks occupied blocks with the **settlement** share. Starting at 150 metres, the builder divides blocks with entrances from multiple settlements until each block has one settlement. These are display footprints. They provide no information on the ages of individuals or households.

The hospital layer maps the share of residents who can reach a stop within 60 minutes. At close range the colours switch to travel time bands. Every threshold includes its upper limit. Time on a road or trail uses the faster direction along its length. Ferry journeys count in the model and the dashed sailing lines stay neutral. A coloured home includes the initial walk. Pale buildings have no resident time. The 14 hospitals use 13 stops, including eight settlement proxies. The optional delay applies only to those proxies and can change which destination is fastest. Reaching a stop does not establish admission or treatment.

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
