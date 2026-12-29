# Solmara Maps

[Open the public map](https://dpgcollaborative.github.io/solmara-atlas/) · [Open the offline Atlas](../../index.html) · [Choose a demo](../../index.html#demos) · [Inside Navaro](../../index.html#navaro/1) · [Pyr Island](../../index.html#pyr/1) · [Fenyr](../../index.html#fenyr/1) · [Follow Halvi](../../index.html#halvi/1) · [Follow Nela](../../index.html#nela/1)

## Public website

[Solmara Maps](https://dpgcollaborative.github.io/solmara-atlas/) uses the same viewer and settlement data as the offline Atlas. It includes the three base maps, ten layers, address search and seven local guides. The information panel links to the [QGIS download](https://dpgcollaborative.github.io/solmara-atlas/data/solmara-qgis.zip). Case histories, workshop pages and the exercise directory stay in the repository. The public view uses geographic stops on Market footway and Old Falcon Avenue in Navaro.

[GitHub Pages](../../.github/workflows/maps.yml) builds Maps and [QGIS](../../QGIS-MAPS.md) together. Pull requests run the build and rendering checks. Only `main` publishes the generated folder, including its verified ZIP. Keep the publishing source set to **GitHub Actions**. Serving the checkout directly would expose all of the offline pages. To preview the same build with Node 24, use a fresh directory.

```sh
node --test maps/explore/public.test.mjs
node maps/explore/public.mjs ../solmara-public
```

Open `../solmara-public/index.html`. With Playwright and Chromium installed, run `node tests/maps_public.mjs ../solmara-public/index.html`. The same check accepts the deployed URL. For a preview with the download button, pass a fresh QGIS archive as the second argument to `public.mjs` after the output directory. Without an archive, the preview omits the button. The public build reads the committed files in `maps/tiles/`, `maps/climate/` and `maps/history/` and needs no research archive.

The opening map uses 300 m elevation samples, simplified linework and the occupied blocks of each town. Zooming in adds the 100 m ground model, full paths and the visible districts’ street plans. The travel network loads with the hospital travel-time view. A missing street tile leaves the coarser map visible. Use **Retry street details** to request it again.

The public site saves the map and visited data in browsers that allow site storage and service workers. After a first successful visit, try reloading a saved link offline. Unvisited areas may lack detail. Browser storage limits, private browsing and clearing site data can remove saved maps. Open **About and sources** to clear saved data. The QGIS archive is a separate download.

At district scale the public map shows a town plan. At street scale it loads the road network and visible 600 m squares for large towns. Small settlements still use one file each. The full register remains available for doorway and layout comparisons. Fields and forests reuse raster tiles drawn in the browser as you pan. Run `node tests/maps_optional.mjs ../solmara-public/index.html` to exercise delayed street loads, recovery and climate controls.

## Through time

Choose **Through time**, then select a series. Tap a bar, use the slider or arrow keys, or press **Play**. Switching series selects the nearest available year. **Copy map link** includes the series, selection and date. The available dates depend on the source.

- [Population in 2007](../../index.html#explore/1?layer=history&at=2007) shows the 1 January estimates through 2026. Zoom from districts to communes. Colour represents people per square kilometre on current boundaries. The model applies a common growth trend, so regional differences in growth should not be inferred.
- [Navaro in 1979](../../index.html#explore/1?layer=history&topic=urban&at=1979&pick=ST-0649) is one of five settlement snapshots for 1949, 1979, 1999, 2014 and 2026. Circles show main sites, including non-residential ones. Zoom in for locations based on present-day plans. Orange marks additions since the previous snapshot. Purple marks inferred sites where a current structure had yet to be built. Roads and terrain show the current geography.
- [Health facilities in 1990](../../index.html#explore/1?layer=history&topic=infrastructure&at=1990) uses opening years from 1965 to 2025 for the 261 permanent sites in the January 2026 directory. Closed sites are absent. Locations and categories are current.
- **Climate history** opens the existing monthly and annual climate explorer at the closest available year.

With the research files restored, run `uv run --no-project python scripts/maps_history.py --check` for the national series and `uv run --no-project python scripts/maps_history_sites.py --check` for all 12 district files. Omit `--check` to rebuild from the same editions. The public build uses the resulting compact files.

## Climate & environment

Open [January 1981](../../index.html#explore/1?layer=climate&year=1981&month=1). Choose rainfall or temperature, move the year slider through 2024 and select a month or the whole year. Compare with the 1991–2020 normals. The C3 history provides modelled estimates at settlement centres. Region colours average the centres in each area. National figures use a land average.

For future conditions, compare four pathways for 2040–2059 and 2080–2099 against 1995–2014. The coastal exposure and storm tests are separate scenarios without calendar dates. Do not interpret the results as observed losses.

The viewer requests each dataset when selected. History and normals share one download. To verify the four files against a restored research package with GDAL on the path, run `uv run --no-project python scripts/maps_climate.py --check`. Omit `--check` to regenerate them.

## Present offline

Open `index.html` in a recent browser with JavaScript and gzip support through DecompressionStream. The opening map reads only the overview. It loads street geometry by settlement and the address index on demand. Keep the folder together. The 3D views require WebGL 2.

Use **Demos** to move between guided stories, workshops, maps and the archive. The back button returns from a companion page. Bookmarks such as `index.html?view=marindi#map` retain the original interactive service map and language. Open [the story page](../../stories.html) directly for its original downloads.

To take all the presentation views to another computer, run the following command at the checkout root with Python 3.11 or later. Pick a new output file. This works from a compact checkout and omits the specialist studies.

```sh
python3 -B scripts/package_demos.py --output ../Solmara-Demos.zip
```

Extract the entire archive and open its `index.html`. The seven place guides, two guided stories, country, addresses, workshops, maps and older downloads run without a server. Background readings and external references may need internet access or the research data.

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

Use Node 24, GDAL with matching PROJ data (`ogr2ogr`, `gdalwarp` and `gdal_translate` on PATH), the restored research files, the partner exercises, national pedestrian mobility (M2) and Journey Costs. Run from the checkout root. Choose unused output paths.

```sh
node --test maps/explore/*.test.mjs
node maps/explore/build.mjs --site ../map-output
node maps/explore/build.mjs ../Solmara-Maps.html
```

The first build writes the homepage, an offline copy of the coverage map and the complete set of map tiles. Install `index.html`, `maps/coverage.html`, `maps/tiles/`, `maps/history/` and `maps/climate/` together in a fresh copy of the checkout. The build directory alone lacks the companion pages. Add `--full` after the directory name to expose the **Studies** menu on a computer that has the research files. Use the ordinary build for a compact offline checkout. The public website uses the separate command above.

The second build makes a single HTML file with the same map data, seven place guides and two stories, suitable for a presentation without the companion applications.

Use Playwright with its Chromium channel for the browser checks. Set `SOLMARA_PLAYWRIGHT` to an installed Playwright ES module path if needed. Run these after installing the generated files. Use `full` in place of `site` for a research installation.

```sh
node tests/maps_entry.mjs
node tests/maps_landscape.mjs ../solmara-public/index.html
node tests/maps_cache.mjs ../solmara-public
node tests/maps_startup.mjs ../solmara-public
node tests/maps_progressive.mjs ../solmara-public/index.html
node tests/maps_timeline.mjs ../solmara-public/index.html
node tests/maps_timeline.mjs index.html
node tests/maps_layers.mjs index.html
node tests/maps_navaro.mjs index.html
node tests/maps_navaro.mjs ../Solmara-Maps.html
node tests/maps_urban.mjs index.html
node tests/maps_urban.mjs ../Solmara-Maps.html
node tests/maps_villages.mjs index.html
node tests/maps_villages.mjs ../Solmara-Maps.html
node tests/maps_settlements.mjs index.html --all
node tests/maps_settlements.mjs ../Solmara-Maps.html
node tests/maps_demos.mjs index.html site
node tests/maps_companions.mjs index.html site
node maps/explore/offline.mjs index.html
node maps/explore/offline.mjs ../Solmara-Maps.html
```

The optional `--all` flag on `maps_settlements.mjs` opens the street view for all 415 places offline. Its second argument can be a screenshot directory.

The same `maps_demos.mjs` and `maps_companions.mjs` tests accept the extracted ZIP’s homepage with `site`, or the single file with `portable`. Supply a screenshot directory as the last argument to `maps_demos.mjs`, `maps_layers.mjs`, `maps_navaro.mjs` or `offline.mjs`.

## Run a demonstration

- Start with Halvi. Compare dry and rainy days. Look at the 13:45 check-in, then the cash required before collection. The final choice compares a single successful collection with a return trip a week later.
- Switch to Nela. Pause on 16 March and ask which organisation has evidence of receipt. Advance to 24 March and vary the authorised civil response. Neither the notification nor any check awards a grant.
- Open [Age 65+](../../index.html#explore/1?layer=older). Compare **Share** and **People**, then select Marindi district, Marindi commune and Marindi town in turn. Use the layer menu to compare the same place with hospital access. Use the globe for a national comparison.
- Open [Hospital access](../../index.html#explore/1?layer=access). Compare dry and rainy journeys, then add 15 minutes at settlement proxies. Follow **Show travel times on roads and trails** or zoom into a commune. Search for **4 Orchard Lane, Marindi** for a journey that includes the walk to the network.
- Select a service layer. Each number counts directory entries in a district, commune or settlement. A double ring groups nearby locations. At street scale, select a location to see which entries share it. A listing may represent a proposal, a scenario or a visiting service.

Arrow keys step through a story. Use the target to recover the view after panning. A saved URL fragment selects the story, step, layer, selected feature and scenario choices. Raw file URLs refer to the current machine. When sharing the offline file, append the fragment to the recipient’s copy.

## Reading the landscape

In **Explore**, pan inland from Navaro and change between **Map**, **Terrain** and **Aerial**. Try the heights west of the capital, then compare the valley fields north of Marindi with the coast around Odrena. Three summit symbols give elevations from the geography model. Terrain adds 100 m contours. An illustrated aerial view uses the same land, roads and settlements.

The 100 m ground model supplies the light and slope. River banks taper at street scale to fit the original bridge openings. National land cover at 400 m supplies broad areas of woodland, cultivated and open land, and exposed rock. The drawing breaks up the forest tint around inhabited blocks. The 782 visible plots in the Marindi pilot retain their outlines. Additional strips on gentle open or cultivated ground are visual context only. They yield to water, buildings, streets and mapped plots. They provide no information about ownership, crop type or yield. [Fiji’s Ba River valley](https://science.nasa.gov/earth/earth-observatory/mangroves-and-coral-reefs-viti-levu-fiji-42060/) and [Jamaica’s contrast between open country and forest](https://science.nasa.gov/earth/earth-observatory/jamaica-150517/) informed the drawing.

At district scale, Places shows a compact drawing of each town from the same street design as the close view. Roof centres and streets use a 6 m grid. The drawing stays visible until detailed outlines arrive. Use the close view for a specific building or entrance. Analysis layers and the register retain their own geography.

## From a country to a doorstep

| Start here | What to try |
| --- | --- |
| [Eastmere](../../index.html#eastmere/1) | Find the cranes at the quay. Compare two addresses in New Gardens, then see where the paths to the ID centre and civil registration office meet Island Road. |
| [Marindi](../../index.html#marindi/1) | Select the south door and the east wall ATM. The market has one roof and two different approaches. Compare that with [4 Orchard Lane](../../index.html#marindi/2) and the [district hospital](../../index.html#marindi/3). |
| [Odrena](../../index.html#odrena/1) | Trace water from a pond to the flooded beds. Find the irrigation store set back from the coast road, then compare a numbered address and a house name. |
| [Orvan](../../index.html#orvan/1) | Look for the bends in the terraces. Compare the entrances of the two Nutmeg houses before following the trail downhill. |

Use **Explore** and select a settlement. **Zoom to streets** opens the local street design. In the capital, use **Inside Navaro**. Compare **Raised roofs** with **Street plan**. Try [Falem](../../index.html#explore/1?view=streets&pick=LC-010101-01) outside the guided examples. Choose a roof with a registered entrance, then **See the full path**. Select the end of the path for a closer view or use the target to see the whole walk again. The length follows the displayed route. Where the entrance or path differs, switch to **Show registered position** or **Show registered approach** for the A4 walk. A path alone says nothing about an accessible crossing, walking speed or service availability.

The build joins the [national settlement patterns](../../data/growth/national/settlements.csv) by place ID. The 412 settlements outside the three earlier guides use the same local drawing rules, with colours, street edges and planting drawn from eleven settings. Each of the 415 address tiles retains its original coordinates and travel bands alongside the [street design](streets.md#from-a-city-centre-to-open-country). Trees and yards are generated from the local plan. The four guides add landmarks, vehicles and people for illustration. The [quay and market](quays.md) and [farm landscapes](fields.md) have separate design notes. These layers do not change the service directory, farm studies or travel models.

The verandas and shopfronts draw on [Singapore’s shophouses](https://www.ura.gov.sg/conservation/conservation-resources/understanding-the-shophouse/) and [houses on Réunion](https://www.reunion.fr/decouvrez/le-patrimoine-reunionnais/la-reunion-rurale-urbaine-et-son-architecture/). The street planting draws on [UN-Habitat’s guidance on shade](https://unhabitat.org/sites/default/files/2020/06/streets-for-walking-and-cycling.pdf#page=18).

## Two kinds of distance

Start on [Pyr Island](../../index.html#pyr/1). Select one of the eight settlements, then follow the 5.4 km walk from Pyr Village to the ferry. Switch to rain and open [Pyr Landing](../../index.html#pyr/2?view=landing) to compare the walk with Halvi’s check-in deadline. The assumed K1 sailing and the average wait in the G2 trip to the mainland office answer different questions. Back in the village, find the two visiting teams, open a registered door and compare a local visit with travelling to the mainland.

In [Fenyr](../../index.html#fenyr/1), follow the 240 m school trail and compare it with the 13.1 km walk to the assumed B04 stop. Drag the profile to trace either route. The short trail uses the 2 m terrain grid. Both long walks use the 100 m grid. The bus example covers walking time only. Neither the route nor the elevation profile establishes step-free access. School-age residents and potential pupils are separate estimates. Neither measures attendance.

The guides share the Atlas geography and service records. The nursing station in Fenyr has a point but no registered entrance. Trees, gardens and the ferry illustration are scenery. The story choices draw on [WHO’s account of island outreach in Fiji](https://www.who.int/westernpacific/newsroom/feature-stories/item/going-the-extra-mile-to-deliver-vaccines-in-fiji) and [UNICEF’s account of mountain schools in Timor-Leste](https://www.unicef.org/timorleste/stories/shifting-education-paradigms-mountains).

## Inside Navaro

Start with [the capital](../../index.html#navaro/1). Switch from **City** to **Commune** to **District**. All three are called Navaro. The city has 247,200 residents. Five more settlements bring the commune to 262,200. The district has 307,800. The registration share uses resident children under five. The city count is a [P2 estimate](../../CIVIL-RECONCILED.md) within its commune. These figures cannot tell you how many people used a particular counter.

Try [Old Olive Road](../../index.html#navaro/1?block=olive&layout=compare). Drag the handle across the street plan or use the arrow keys while the handle has focus. Compare the same entrance in both layouts. The guide and Explore’s Places layer open the same street design. The analysis layers, Delmira’s walk and the shelter exercise use the registered positions. [Read about the reference cities and how to rebuild the proposal](streets.md).

Select a neighbourhood on the map or step through the guide.

- In [Port centre](../../index.html#navaro/2), select **50 Old Myrtle Grove**. One door serves 25 flats. Switch between raised roofs and the street plan, then select a nearby building.
- In the [civic quarter](../../index.html#navaro/3), find the right counter for a birth, an ID or a benefits enquiry. Select an entrance to see its service record.
- [Play Delmira’s walk](../../index.html#navaro/4) from 2 Market footway to the bank. The dry-weather M2 model follows 206 links over 1.23 km, about 16 minutes 40 seconds. Playback follows distance. The journey is illustrative.
- From the [referral hospital](../../index.html#navaro/5), open the rainy-day access layer. The regional hour threshold comes from a different model than the walk.
- In [North east](../../index.html#navaro/6), compare the four stages of the H3 housing exercise. In [South west](../../index.html#navaro/7), compare storeys with the number of flats.
- In the [western hills](../../index.html#navaro/8), try to deliver something to **7 Customs Lane**. Two doors share that alternative name. Ask which current street the sender meant.

For another address, search for **4 Finch Road, Navaro** and choose **See this block**. A city bookmark records the A4 door ID. The guide uses the selected base map and supports the same direct links on the single-file edition.

Neighbourhood colours follow registered addresses. Only the commune and district views draw administrative outlines. The detailed city tile carries the A4 and H3 records and a separate proposal for streets, gardens and the positions of buildings. Façade heights, windows, colours and trees illustrate the street. The browser draws raised buildings on the map without a 3D engine. The H3 exercise is separate from the resident totals.

## Reading the colours

Districts and communes use their own population totals. The Age 65+ key spans 5.5% to 8% at every scale. The end colours include lower and higher values. Read the actual share and counts on the label or in the list. A small settlement can have a high share with few people aged 65 or older. In **People**, circle area follows the count, with a size key for the current zoom.

The age layer marks occupied blocks with the **settlement** share. Starting at 150 metres, the builder divides blocks with entrances from multiple settlements until each block has one settlement. These are display footprints. They provide no information on the ages of individuals or households.

The hospital layer maps the share of residents who can reach a stop within 60 minutes. At close range the colours switch to travel time bands. Every threshold includes its upper limit. Time on a road or trail uses the faster direction along its length. Ferry journeys count in the model and the dashed sailing lines stay neutral. A coloured home includes the initial walk. Pale buildings have no resident time. The 14 hospitals use 13 stops, including eight settlement proxies. The optional delay applies only to those proxies and can change which destination is fastest. Reaching a stop does not establish admission or treatment.

## Refreshing the map

The builder reads [G2](../../data/atlas.json) and [P2](../../data/services.json), verifies the relevant checksums and matches the [partner exercises](../../PARTNER-DEMOS.md) and [Journey Costs](../../JOURNEY-COSTS.md). It never writes to those packages. When an edition changes, review the affected stories, location joins and test expectations before changing the version checks. Local layers are compressed per settlement and loaded on demand, separate from the address search index. Route and story coordinates use UTM zone 44S metres. The national chart is simplified at small scale for display only.

Aerial is illustrative relief, roof colour and terrain texture. It supplies no imagery observations or land use survey. The register shows the modelled walks from the address package. The street design illustrates alternative approaches. The K1 ferry exercise has its own travel model. Nela’s checkpoints establish agency events, with no derived route between them. The viewer performs no live product queries.

[Apache 2.0](../../LICENSE) · [Azgaar notice](../../licenses/Azgaar-MIT.txt) · [Leaflet licence](../../licenses/Leaflet-BSD-2-Clause.txt)

## Check alignment before publishing

Use [the selected geography](../../REFERENCE.md) with [the selected population and services](../../RECONCILED.md). Keep the original 2026.5 service stories for historical playback. A confirmed match checks data provenance only. It cannot certify that two viewers or their travel models agree.

To check the 29 original inputs to P2, compare the preserved files with the Git tree of the published 2026.5 baseline. This read-only check requires the restored research files. The current Atlas intentionally updates [four tables](../../RECONCILED.md#what-changed-from-the-published-atlas). Comparing with the moving `main` branch instead will report those differences.

```sh
gh api 'repos/dpgcollaborative/solmara-atlas/git/trees/e9eb97770435f9eb7b28723b692ee70e7402056a?recursive=1' | node maps/explore/published.mjs
```

On macOS, if using a QGIS bundle with command-line GDAL, set `QGIS_ROOT` to the installed application's Contents folder, then prefix the build and test commands with `PATH="$QGIS_ROOT/MacOS:$PATH" PROJ_DATA="$QGIS_ROOT/Resources/qgis/proj"` when those are the bundle's binary and projection folders.
