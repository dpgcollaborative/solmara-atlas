# Registration and health in Solmara

Open [Services.qgz](data/reconciled/Services.qgz) in QGIS with [Services.gpkg](data/reconciled/Services.gpkg) beside it. Copy the pair together to work offline. The maps combine the **2026.8-P2** population with the **2026.8-G2** geography. Solmara and all its records are fictional.

In the Layers panel, choose a map theme. The print layouts have the same names. Use the **Archipelago**, **Navaro**, **Orvan**, **Marindi** and **Pyr Village** bookmarks to change scale. Turn on map tips for the counts behind a colour or the travel assumptions for a site.

| Theme | Commune shading | National count |
| --- | --- | ---: |
| Under five | Children under five whose births are unregistered on 1 January 2026 | 10,468 of 116,312 |
| By age one | Estimated births still unregistered at the first birthday | 2,326 of 23,728 |
| Hospital in rain | Residents more than one hour from hospital in the rains | 472,784 of 1,318,200 |
| Primary care | Residents assigned to a centre or station outside their home settlement | 165,643 of 1,318,200 |

**Try Navaro commune** (`XS-040204`). In the first theme, 19,329 of 19,884 children under five have a registered birth. The map shades the remaining 555 children as a share of all under-fives. In the second theme, 3,809 of 3,927 annual births are registered by age one. Some children may be registered later. Use the [civil registration guide](CIVIL-RECONCILED.md) to compare the two measures. Settlement figures divide the published commune counts among places and are estimates.

## Where travel ends

The dots mark 22 permanent civil counters and 261 health sites across the four themes. The [placement ledger](data/source/services/placements.csv) records 19 health points moved within their original settlements to fit the revised built-up areas. The dots can overlap at national scale. Zoom in for names and inspect the register to count sites.

Of the 283 permanent sites, 26 have mapped entrances. For the other 257, travel estimates end at 187 distinct settlement stops. Switch on **Travel proxies** to see the stops as diamonds. Match a site to its stop by `stop_id`. Several sites can share a stop. Its location says nothing about the walk from there to a particular building.

The rainy hospital model starts at occupied home entrances. It uses mixed travel to 14 hospitals, with five mapped service stops and eight settlement stops for the remaining nine hospitals. Waiting for care is excluded. Primary care uses the [planning assignments](data/health/catchments.csv) to 102 health centres and 145 nursing stations. These counts do not measure patient visits or indicate which site is quickest to reach.

## Reuse the data

The GeoPackage stores geographic coordinates in EPSG:4326. QGIS displays the map in EPSG:32744 for distances in metres. Each geography layer covers the entire population. Sum just one layer at a time.

| Layer | Key | Interpretation |
| --- | --- | --- |
| `places` | `place_id` | 415 settlement points with P2 estimates |
| `communes`, `districts`, `provinces` | `commune_code`, `district_code`, `province_code` | 66, 12 and 4 areas respectively, aggregated by code |
| `sites` | `site_id` | Permanent placements. `position` describes the travel endpoint. `offset_m` is the distance to the stop in a straight line. |
| `proxies` | `stop_id` | Distinct settlement stops with the number of sites and their IDs |
| `assignments` | `place_id` and `site_id` | 471 origin and destination pairs with assigned residents. This table has no route geometry. |

Compute shares from the sums of the corresponding columns. The four maps use `under5_unregistered / age0_4`, `missed_by_one / births`, `rainy_over60 / residents` and `assigned_elsewhere / residents`. For registration coverage use `under5_registered` and `registered_by_one` with the same respective denominators. Keep both sides of each ratio in P2.

## Build and test

Use the [QGIS Python environment](NATIONAL.md) with matching GDAL and PROJ resources. Set `OUT` to an unsealed staging directory containing the completed P2 `population/` and `directory/` exports, including hospital access. The builder refuses to replace either file. Run from the atlas root.

```sh
QT_QPA_PLATFORM=offscreen uv run --no-project "$QGIS_PYTHON" -B scripts/reconcile_project.py "$OUT"
QT_QPA_PLATFORM=offscreen uv run --no-project "$QGIS_PYTHON" -B tests/reconcile_project.py "$OUT"
```

The test checks geography, controls, site and assignment counts, copies just the two files to a new directory and renders each theme and layout. Add `--views "$VIEWS"` to the test command to save four print previews in a separate directory.
