# Solmara on foot · National study

[Open the offline map](data/mobility-national/index.html) · [Open the QGIS project](data/mobility-national/Mobility.qgz) · [Explore country research](MOBILITY-SOURCES.md) · [Read national results](data/mobility-national/national.csv)

**2026.8-M2** tests pedestrian access in 415 fictional settlements on the sealed 2026.8-G2 geography. It keeps all 252,263 registered doors, 313,233 households and 1,318,200 residents. Each exercise asks how a journey changes under one local proposal. Use this for demonstrations, simulation and deciding what to inspect. It cannot certify accessibility, predict demand, establish eligibility or dispatch people.

## Start with a journey

Keep the extracted folder together and open `index.html` in a recent browser. No server is needed. **Search 415 places** accepts names, administrative areas and settlement IDs. Search a door by address or ID, or select a roof. **Use example** restores the local exercise. The bookmark in the address bar remembers your choices.

| Place | What to try | What to notice |
|---|---|---|
| [Mogor](data/mobility-national/index.html#LC-040106-11/D-040106-11-100198/0/walk/storm/1/0) | Switch from Today to Proposal during a storm. Locate the work and reverse the trip. | A supported hillside path reopens the route for five residents in the walking exercise. Another 31 still have unresolved journeys. |
| [Alvindi](data/mobility-national/index.html#LC-040303-01/D-040303-01-04743/0/chair/dry/0/0) | Choose **See steps** and locate the flight. Change to walking and compare both directions. | The S1 approach has 24 exterior risers, a 0.9 m middle landing and two end landings. Surfacing the shared approach leaves the private stairs in place. |
| [Orvan](data/mobility-national/index.html#ST-0904/D-0904-100702/0/chair/dry/1/0) | At Lower Lemon House compare **From gate** with the whole trip. | The wheelchair route from the gate needs help. The number of steps at the house remains unknown even with a shorter route around the garden steps. |
| [Voran](data/mobility-national/index.html#LC-040106-10/D-040106-10-100142/0/walk/storm/1/0) | Compare the two alignments and inspect the elevation profile. | The baseline has a detour. The proposal saves over five minutes for this example without changing anyone’s access category. |
| [Marindi](data/mobility-national/index.html#ST-0516/D-0516-10584/0/chair/dry/1/0) | Travel from 4 Orchard Lane to the market. Try door D-0516-10966 next. | The first exercise changes the market threshold. The second keeps the width of a bridge approach unresolved. |

**Find barrier** identifies a limiting link on the displayed trace. **Inspect links** gives the matching GIS identifiers. A blocked route shows a diagnostic alignment without a journey time. A gap has no alignment. The step section uses equal horizontal and vertical scales. Its picker can show stairs elsewhere in the settlement, so check the source ID and the on-trace label. Indoor stairs, ferry boarding, seats, crowding, service hours, waiting and the availability of help are outside the model.

## Compare like with like

The common destination is each settlement’s **G2 stop**, a network point that need not have a bus service. All 409 new maps open with this destination. Their second target is a registered site, a path node within 30 m of a landmark, or a local junction or path point. The six pilots retain their named projects and local targets. Always use the stop tables for national comparisons.

The same hypothetical profile is applied to every door, weighted by its resident count. Each national row counts everyone once. Never add rows across scenarios or add national origin weights. The totals do not estimate disability prevalence, actual trips, household needs or programme demand.

| Dry manual wheelchair scenario to the G2 stop | Unassisted | Needs help | Unknown | Blocked |
|---|---:|---:|---:|---:|
| Today, starting at each door | 391,563 | 636,681 | 113,370 | 176,586 |
| Today, starting at each gate | 505,823 | 702,650 | 65 | 109,662 |
| Local proposals, starting at each door | 414,121 | 617,052 | 113,618 | 173,409 |

Starting at the gate assumes someone has already managed the private approach. Under this assumption 180,229 more residents have a modelled route with or without help. This is a sensitivity test. It combines assumed steps, missing information, width, crossfall, grade and surface constraints. It cannot attribute the difference solely to steps. In Orvan the same assumption changes the count from zero resolved door journeys to 1,013 assisted gate journeys out of 1,020. The first field priority there would be to check the entrances.

The router prefers an unassisted journey (`accessible`), then one needing additional help (`assistance`), then an uncertain one (`unknown`). Within each category it minimises travel time. Unknown times are optimistic. A `blocked` journey has no time. A change from blocked to unknown does not count as restored access. Direction affects effort and time. The access thresholds are symmetric.

## What was modelled

- **G2 geometry.** Door, building, gate and walk identities come from A4. The first private run ends at the gate. Shared tails, local lanes and walkable regional links form the continuing network. The local window expands where a route must leave and return via a regional junction. Shared tails are assumed open. Ferry links and retired private spurs are excluded. The ten Market Square first contacts use the effective walks. Watercourse checks use the mapped crossing point within 5 cm. Deck edges and bank widths remain uncertain. Eighteen Marindi entrances and four shared links in Marindi, Osnor and Alvero carry unknown widths near bridges. The model preserves 89 missing G2 gate grades.
- **Terrain.** The [415 local grids](data/mobility-national/terrain/terrain.json) have 2 m spacing. They interpolate coarser synthetic ground. The six pilot grids are retained. The other grids add small lane crowns, drains and path wear, blended away at buildings, water and edges. The 26 S1 sites use their modelled surfaces and 3D approaches directly. Beyond the detailed patches the route samples the parent terrain. Where height is missing, horizontal distance is available and the gradient is unknown.
- **Exterior stairs.** The study draws 13,698 flights with 66,328 risers. Twelve S1 flights retain 97 exterior risers. Three pilot and nine additional shared-path flights are design cases. A high gradient alone cannot confirm stairs. The other 13,674 flights test a deliberately strong raised-entry assumption. The same test applies to housing and mixed-use H3 stone and pier bases in all 415 places, subject to explicit S1 and project geometry. It treats a height allowance of 0.35 m for stone or 0.75 m for piers as a possible floor offset. This is not a measured floor level.
- **Space at the door.** A direct raised flight requires known width and grade, a 1.56–6 m run, a 0.18–1.65 m rise, risers up to 160 mm, treads at least 280 mm and an end landing of at least 0.5 m at each end. The other 17,049 candidate entries retain unknown steps. Some may have level access, a ramp or a different arrangement. Clear widths are capped against neighbouring structures. Walls, furniture, turning circles and handrails need separate evidence. A deterministic sample of roughly one in thirteen eligible unnumbered gates has unknown width and steps. Neither sample represents a measured rate.
- **Interventions.** The 409 new exercises include 232 surface repairs, 64 drainage projects, 50 pavement clearances, 38 trail improvements and 25 slope-retention projects. Selection uses resident-weighted path use, grade, proximity to the stop and setting. It excludes geometrically near-identical bypasses within 1.5 m. The six named pilot projects remain. These cases test individual changes without modelling a construction budget. Map extents can overlap. Do not treat the projects as one deduplicated national works plan.
- **Conditions.** The [travel rules](data/mobility-national/rules.js) cover walking, rest breaks, manual wheelchairs, crutches, pushchairs, outreach loads, produce and stretcher teams. Rain makes flagged hazards uncertain. Storms close flagged links. A repaired link may still be steep. Ordinary shared paths are assumed continuous unless a stair is specified. Profiles that allow stairs without extra help can pass an unresolved step count on gentle ground, with no delay included for unknown risers. Missing width still limits the result.

The original six-place M1 package remains available separately. M2 recomputes pilot outcomes with the same raised-entry test as everywhere else and updated bridge uncertainty. For example, the old Orvan journey from D-0904-100808 now has an uncertain first segment. Keep edition IDs with exported results. The [country studies](MOBILITY-SOURCES.md) explain the design analogies and their limits.

## Files and joins

| File | Unit and use |
|---|---|
| [settlements.csv](data/mobility-national/settlements.csv) | One row per place. Includes design, population, example and G2 stop coordinates in metres. |
| [doors.csv](data/mobility-national/doors.csv) | One row per registered door with the opening exercise, times in seconds and effective G2 contact length in metres. Match `place_id`, `door_id` and `building_id`. Check profile and weather before comparing. |
| [scenarios.csv](data/mobility-national/scenarios.csv) | 39,840 resident counts by place, local target, profile, weather and layout. Layout `proposal=0` means today and `1` is the proposal. |
| [paired.csv](data/mobility-national/paired.csv) | 19,920 comparisons of the same doors. Newly feasible means unknown or blocked to a resolved category. Changes between resolved tiers are separate. Time gains and losses require the same resolved tier and more than a millisecond difference. |
| [stops.csv](data/mobility-national/stops.csv) and [national.csv](data/mobility-national/national.csv) | 19,920 door-to-stop results and their 48 national sums. Each result uses the same destination definition. |
| [gates.csv](data/mobility-national/gates.csv) | 19,920 matched gate-to-stop results. The final columns count people moving into a resolved category or from assisted to unassisted when the private approach is omitted. |
| [mobility.gpkg](data/mobility-national/mobility.gpkg) | Five spatial layers in EPSG:32744. Use `doors`, `destinations`, `links`, `step_edges` and `landings` with the supplied project, map themes and 843 bookmarks. |

The 2,594,991 link records include both layouts. Filter `phase IN (0,1)` for today or `phase IN (0,2)` for the proposal. Join within the study by place and edge index. Node indices are local to a settlement. Step numbers increase uphill. `ENTRY:` followed by a door ID denotes a hypothetical raised flight running from gate to door. A bare door ID on a flight denotes an S1 approach running from door to gate. Elevations are model metres. The raster mosaic is for display, with overlapping local studies retained as separate files.

## Run a simulation

The package includes the Python engine. Use Python 3.11 or newer with NumPy, SciPy and pyproj. From the extracted directory, try a hillside closure, a return journey and a G2 benchmark.

```sh
python -B simulation/mobility_n_query.py . LC-040106-11 D-040106-11-100198 --profile walk --weather storm
python -B simulation/mobility_n_query.py . ST-0904 D-0904-100702 --proposal --return-trip --geojson
python -B simulation/mobility_n_query.py . LC-040303-01 D-040303-01-04743 --stop
```

Add `--target 1` for the second local destination. The default profile is `chair` in dry weather. GeoJSON uses longitude and latitude. Blocked requests return null geometry and may identify barriers on one diagnostic trace. For batch studies, verify the package once with `mobility_n_data.verify(folder)`, load a place with `mobility_n_data.load(folder, place_id)` and pass the decoded data and `mobility_query.read_rules(folder)` to `mobility_query.route`. Use a Python Path for the folder.

In the Atlas checkout, run `scripts/mobility_n_build.py build NEW_FOLDER --jobs 3` with the QGIS Python environment and its matching PROJ and GDAL data. The build verifies the pinned G2 and M1 inputs and creates a fresh directory. Use `scripts/mobility_n_build.py verify FOLDER` for package integrity and `tests/mobility_n_package.py FOLDER` for G2 joins and simulation checks. The browser and QGIS project work independently of the Python environment.
