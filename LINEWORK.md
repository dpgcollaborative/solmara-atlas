# Drawing Solmara · 2026.7 with the A2 address register

Open the [offline map](data/cartography/Linework.html#pyr), choose **Swipe** and move the divider with the mouse, a finger or the arrow keys. The two sides use the same scale, terrain shading and place coordinates. In **Layers**, turn on **Trace the original shore** or pick a place from the gazetteer. Both HTML files work from disk.

| Place to inspect | What to look for |
| --- | --- |
| [Pyr](data/cartography/Linework.html#pyr) | Follow the trail from the landing across the island. Compare the long, low southern bays to the more broken northern shore. |
| [Nor](data/cartography/Linework.html#nor) | Follow the unchanged ferry course to Salvet Quay. Trace the old western headland. |
| [Marindi](data/cartography/Linework.html#marindi) | Switch on administrative boundaries. The shared boundary follows Lake Indara's bank. Zoom in to distinguish roads, paths and sample buildings. |
| [Eastmere](data/cartography/Linework.html#valley) | Start at the mouth of the Ildga and follow the bridges inland. Compare [interrupted journeys](data/cartography/Simulations.html#routes/expanded). |
| [Orvan](data/cartography/Linework.html#orvan) | Read the trail gradients from the contour spacing. Steep ground has closely spaced contours. |
| [All three islands](data/cartography/Linework.html#country) | Find the three high points and compare the coastal lowlands, ridges and inland drainage. |

## Which geometry to use

Use the chart for maps, printed figures and place-based stories. Use the national database in `data/current/solmara.gpkg` for membership, area, length, network access, flow and travel times. The 3D terrain and the simulation grids retain their original masks. This drawing leaves the national edition intact. The small bays and bends are illustrative, and the light bands around the islands have no depth or flood meaning.

The [companion simulation viewer](data/cartography/Simulations.html) replaces the drawn outlines, lake banks, river lines and road lines. The original ferry tracks, 415 place records, scenarios, local tiles, raster values and results are unchanged. Offshore raster edges are clipped to the drawing. A pale fringe can occur where a new headland reaches beyond the last model cell. Enlarging the map cannot reveal new ground measurements.

For GIS work, extract the package and open [Chart.qgz](data/cartography/Chart.qgz) alongside [chart.gpkg](data/cartography/chart.gpkg). Use the five project bookmarks. Boundaries start hidden. All eight layers use WGS 84 / UTM zone 44S, EPSG:32744, in metres. Coordinates in the map footer locate the centre of the view.

| Drawing layer | Features | Join to 2026.7 |
| --- | ---: | --- |
| islands | 3 | `id` to `islands.name`. Interior rings exactly match the lakes. |
| lakes | 2 | `id` to `lakes.name` |
| rivers | 332 | `id` to `water_reaches.reach_id`. The nine links through lakes are kept in the flow model. The drawings mask outlet extensions at the shore. |
| roads | 1,272 | `id` to `net_edges.id`. Includes footpaths, local approaches, causeways and ferries. Check the original seasonal mode flags before assuming vehicle access. |
| places | 415 | `id` to `places.place_id` |
| crossings | 173 | `id` to `net_crossings.id` |
| boundaries | 128 | `level` is the highest shared level, 1 for province, 2 for district, 3 for commune. Use all levels through the desired level. The arc identifiers are local to the drawing. |
| contours | 192 | `height_m` gives the level above model sea level. The line identifiers are local to the drawing. |

## From a reference polygon to a coastline

The source shapes come from the Azgaar fixture's Weytes, Nor and Pyr. Solmara supplies the geography, terrain and scale. [Mauritius's coastal observatory](https://ode.govmu.org/czo-geomorphology) describes both smooth exposed basalt and indented bays. [BRGM's field guide to Réunion](https://www.brgm.fr/sites/default/files/documents/2025-12/kit-pedagogique-reunion-fiches-littoral.pdf#page=1) distinguishes rocky shores and sediment delivered by rivers. These comparisons motivated separate treatment of rocky points, calmer embayments and river mouths. They supply no Solmara coordinates, erosion rates or measured coastline types.

Each ring is sampled by distance, keeping every original corner available for constraint points. Relief 550 m from the shore and the shape of the surrounding coast control the mix of broad curves and fine detail. A fixed seed per ring makes the drawing repeatable. Movement tapers to zero near protected features. An area adjustment uses the remaining free stretches. The two lake outlines use quieter curves.

| Ring | Original vertices | Drawn vertices | 95th percentile shift | Largest sampled shift |
| --- | ---: | ---: | ---: | ---: |
| Solmara | 931 | 69,749 | 66.68 m | 162.72 m |
| Nor | 22 | 1,666 | 72.22 m | 122.23 m |
| Pyr | 59 | 4,283 | 70.00 m | 132.18 m |
| Lake Indara | 9 | 692 | 44.60 m | 67.32 m |
| Lake Brenna | 16 | 1,165 | 74.54 m | 112.04 m |

The percentile measures drawn vertices against the reference ring. The maximum also samples the reverse direction at intervals of at most 16 m. Each ring's area changed by less than 0.1 m² in the working projection. A more detailed trace changes perimeter. Neither sampling density nor area agreement implies survey accuracy.

## Quality checks

[Inspect the three corrections](data/cartography/changes/Changes.html) or [compare the affected IDs](data/cartography/changes/changes.csv). The CSV records changes in land coverage, a road or trail crossing a building interior and a commune line crossing a lot interior. Of 448 affected lots, 444 were at the shore and four at commune lines. The entrance records carry resident counts. Count them once, even when the same home also has a lot or roof correction.

The first drawing protected the original sample of buildings. Comparing it with the more detailed A2 register found 228 entrances serving 1,176 residents outside the drawn land, 398 buildings at least partly outside it, and 97 additional contacts between buildings and roads or trails. These were drawing errors. The revised lines retain the registered locations. All A2 buildings and doors now lie on land. No new road or river contacts with buildings remain.

- **Water and land.** Check which features touch or lie within land before and after refining the shore. The checks include 16,770 buildings, 17,614 parcels, 16,772 entrances, 32,633 walking paths, ferry approaches and the utility networks. Check existing river and route contacts at the water's edge. Constrain the drawing within 350 m of shore using the full address register, including yards, landmarks, walks, gates and lanes. Lane ends clipped to exactly the same shore may differ in the last decimal places. Any change in their land status with even a micrometre of line outside fails the check.
- **Boundaries.** Rejoin 61 coastal ends and use 10.188 km of the lake banks as shared lines. One original coastal join required a 13.85 m correction in the drawing. Limiting the adjustment to 40 m along its approach keeps the inland segment clear of a yard at Alva. Polygonising recovers all 4 provinces, 12 districts and 66 communes. Each of 33,616 place, community, facility, entrance and residential records retains its original assignment at every level. An independent check compares complete polygons and door points against reconstructed boundaries at each level for all 252,261 lots, 276,936 structures and 252,263 doors.
- **Transport and rivers.** Round bends only inside clear areas. Protect crossings, buildings, end points and shore approaches. Use transverse slopes and valley confinement to limit lateral bends. Maximum offsets are 65 m for streams, 18 m for roads and 25 m for trails. The test compares the geometry of all 2,442 network contacts and six existing building contacts. Those six are all at Marindi Market Hall, MK-001. Regional lines converge there. For directions around the 26 × 36 m hall, use the local Marindi plan.
- **Relief.** Interpolate the national 100 m model, draw at 100 m intervals from 100 to 2,900 m, emphasise 500 m steps and omit 16 very small loops. All retained lines close without crossing. At 482,790 test points the largest departure from interpolated height is 2.96 m or less. This measures drawing fidelity to the synthetic surface.
- **Study results.** Check every embedded field outside the four drawing groups for equality with the verified 2026.7 viewer. Check rendered outlets at Lake Indara and the sea in a relocated QGIS project.

[The audit](data/cartography/audit.json) records the source fingerprints, database digest, offsets and feature counts. Archive the digest with a particular copy. Container creation metadata may differ between builds.

## Rebuild from the atlas checkout

Use a Python environment with PyQGIS, GDAL and its GeoPackage validator, PROJ data, pyproj, NumPy, SciPy, Shapely 2.1 or later and Pillow with WebP. The chart was checked in QGIS 4.4. Supply a new output directory. Keep the unpacked A2 register at `data/addresses/addresses.gpkg` beside the national data. If only the archive is present, run `xz -dk data/addresses/addresses.gpkg.xz` once. The first step verifies the national release and refuses an existing destination.

```sh
python -B scripts/map_linework.py OUTPUT
python -B scripts/map_view.py OUTPUT
python -B scripts/map_project.py OUTPUT
python -B tests/map_shores.py
python -B tests/map_network.py
python -B tests/map_contours.py
python -B tests/map_interior.py
python -B tests/map_faces.py OUTPUT
python -B tests/map_linework.py OUTPUT
python -B tests/map_project.py OUTPUT --views PREVIEWS
mise exec -- node tests/map_linework.mjs OUTPUT/Linework.html
mise exec -- node tests/studies.mjs OUTPUT/Simulations.html
```

To compare an earlier drawing with this one, run `python -B scripts/map_changes.py EARLIER OUTPUT NEW_COMPARISON` with both chart directories, including their audit files. Use the same A2 register on both sides. Each pair of maps shows the same bounds and buildings. The six pre-existing contacts at the market are unchanged, so they have no change record.

The browser tests use Playwright Chromium. Set `SOLMARA_PLAYWRIGHT` to an installed Playwright module if needed. The standalone map package contains the finished charts. Rebuilds require the source checkout and the verified parent data.

Solmara is fictional. [Atlas licence](LICENSE) · [Azgaar notice](licenses/Azgaar-MIT.txt)
