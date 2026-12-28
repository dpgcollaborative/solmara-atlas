# Solmara national geography · 2026.6

**This edition supplies the reference geography and service network.** Solmara is a fictional country. The same 1 January 2026 population, administrative units, named places and river register underlie every map. A new edition changes the representation of the country. It does not imply a new census or a field survey.

[Inspect the terrain in 3D](data/national/Relief.html) · [Explore service access](data/national/Access.html) · [Close a crossing](examples/Crossings.html) · [Open the QGIS project](data/national/Solmara.qgz) · [Read the catalogue](data/national/catalog.json) · [Review the measurements](data/national/analysis.json)

## Start with a question

| Question | Where to start |
| --- | --- |
| Where does runoff from a hillside go? | In [Relief](RELIEF.md) select a place, then tap the valley. Trace its [100 m flow directions](TERRAIN.md) to the coast. Join [named rivers](RIVERS.md) by source ID. |
| Can a patient reach hospital if the ferry stops? | In the access map select Pyr Village, then suspend the Pyr ferry. For a route to a specific hospital use the [directions tool](TRANSPORT.md). |
| How much does a village centre hide? | Select Eastmere and compare rainy travel within an hour. Inspect the [residential approach paths](FIRST-MILE.md) and [population weights](HOMES.md). |
| Which crossing warrants a closer look? | In [When a crossing closes](examples/Crossings.html), switch from South Cape to Havna and compare the three [hospital layouts](PLANNING.md). |
| Can the office operate during a power failure? | In QGIS select **Supply corridors**. Follow `utility_routes` in sequence. Check each office's power and fallback in `facility_supply`. |

Extract the folder first. All three HTML files are self-contained and work offline. For QGIS keep **all of** `data/national` together. The project has 13 themes and five bookmarks, including Marindi market and the Orvan highlands. Work on a copy if editing. The [GeoPackage](data/national/national.gpkg) can also be opened independently with a spatial reader or queried as SQLite.

## Keep the geography consistent

The administrative register is `solmara-context-2026.4` with 4 provinces, 12 districts, 66 communes and 415 named places. Edition 2026.5 supplies the 21 physical and reference layers, including the 99 river names. Edition 2026.6 retains those layers and adds 26 datasets. It also retains the seven original grids alongside the finer ones. The original Atlas stories and trip tables can be reproduced with their earlier network. Choose the [extended graph](TRANSPORT.md) for new journeys.

- **Record the edition with every result.** `model_releases` gives the parent and reference date. `model_layers` gives the natural key, description, fictional steward, origin and content digest. `model_inputs` records 50 source fingerprints. `model_links` describes 101 checked joins. Optional relations can be blank. Checks run at build and verification time. An arbitrary SQL edit can still break a relationship.
- **Join on the published key.** Use `admin_code`, `places.place_id`, `services.id` and `rivers.source_id` for continuing subjects. Preserve text keys exactly. Avoid SQLite row numbers. Edge, crossing and building keys can change with geometry. Cell, basin and contour identifiers depend on the grid or edition. Use the [basin overlap table](TERRAIN.md#join-catchments-across-scales) when changing scale. Keep old results with their original edition and inspect changed keys before reusing a closure.
- **Respect units and coordinate systems.** Read the CRS of each layer. Longitude and latitude use WGS 84. Use WGS 84 / UTM zone 44S (EPSG:32744) for local measurements and the visibility grid. Heights refer to fictional mean sea level. The terrain and routing guides describe nominal grid spacing and distance conventions. Finer samples add simulated detail between fixed observations in the fictional baseline.
- **Choose a denominator.** The 16,326 residential points represent 313,233 households and 1,318,200 residents. They include the nine story households. Never add those households a second time. The 17,614 parcels, 16,770 structures and 16,772 entrances are illustrative. Boundaries imply no title, and one residential weight can represent many households.
- **Separate inventory from scenarios.** The 70 mapped sites cover part of the district totals. `district_supply` reports gaps. A missing address stays missing. `hospital_candidates` and `planning_access` store alternatives outside the five named hospitals. `service_access` repeats population for each of eight service groups and seven scenarios. Filter to one of each before summing. The combined health group includes hospitals. The civil category excludes visiting teams.

For example, compare travel to the five mapped hospitals by district. The full-precision times below include ferry waits. A missing time is a missing route. The corresponding `hospital_access` map fields round to hundredths of a minute, with a matching `_site` for each scenario.

```sql
SELECT district_code,
       SUM(residents) AS population,
       SUM(CASE WHEN minutes <= 60 THEN residents ELSE 0 END) AS within_hour,
       SUM(CASE WHEN minutes IS NULL THEN residents ELSE 0 END) AS no_route
FROM service_access
WHERE category = 'hospital' AND scenario = 'rainy_mixed'
GROUP BY district_code
ORDER BY district_code;
```

## What the simulations show

**Starting point.** The full settlement estimate places 727,433 residents within an hour of a mapped hospital in the rainy season. A screened residential approach could not be estimated for 948 residents. Exclude them from both sides of the comparison. The count then falls from 727,366 at centres to 574,540 from homes. The equivalent dry-season counts are 909,497 and 843,597. The [first-mile study](FIRST-MILE.md) explains the obstacles and sampling limits. An hour is an illustrative threshold with no clinical meaning.

**Roads and ferries.** The 1,272 travel legs cover 1,793.7 km including sailings. They connect 498 named stops in mixed mode. The extension adds 351 inferred walking branches and 38 assumed footbridges. It is complete for those stops under the model assumptions. Local alleys, private rights of way, signs, timetables, fares and individual vehicle availability are outside its scope.

[The closure experiment](scripts/crossing_access.py) removes each of 122 bridges, 49 footbridges, two causeways and two ferry services in turn. It recomputes the fastest route from each place in both seasons under three hospital layouts. NetworkX separately reconstructs each graph and tests the resulting counts.

| Rainy mixed travel | Five mapped sites | Both hypothetical 14-site layouts |
| --- | ---: | ---: |
| Residents losing every hospital route at the Havna crossing on West Coast Road | 182,741 | 0 |
| Residents losing every hospital route at the South Cape road crossing | 39,675 | 39,675 |
| Residents losing every hospital route if Pyr Ferry stops | 10,218 | 10,218 |

The South Cape result affects 20 places in Carrowen and Orivale. It persists across both seasons. That makes the crossing a priority for checking alternative paths. The Havna crossing still delays 39,099 residents under each hypothetical layout. The experiment measures network dependence. It supplies neither a probability of failure nor evidence that a bridge is unsafe.

In [the CSV](examples/crossing-access.csv), filter `season` and `plan` first. Join `asset` to `net_crossings.id` or `net_edges.ferry_id`. The South Cape key is `TC-TN-4579748_45981617` and the Havna key is `TC-TN--22358638_-1866560`. `newly_cut_off` and `delayed` are disjoint. `lost_within_hour` can overlap either. Maximum delay and extra person-hours include only those still connected, assuming one trip per resident. Rows are alternative experiments. Adding rows would count the same people repeatedly.

**Speed and location.** Holding the chosen routes and waits fixed, a 20% decrease or increase in movement speed changes the rainy settlement count within an hour to 556,138 or 825,942. These are sensitivity tests. The `via_anchor` diagnostic adds a straight walk to each centre and can cross water. Use `walk_access` and `walk_paths` for screened hospital journeys. The [hospital study](PLANNING.md) compares 80,640 possible layouts for the nine unlocated facilities. All layouts assume unlimited service capacity.

## Utilities and mobile service

The fictional operators share terrestrial corridors. `utility_sites` locates assumed supply hubs at settlement centres. `utility_links` contains 689 physical corridors. `utility_routes` records 12,157 ordered dependencies keyed by place, service and sequence. A source at its own destination needs no link. `availability` gives the result for each place. The model favours existing roads, charges four times the length for non-motorised paths, and excludes ferries and private approaches. Use physical lengths when reporting distances.

| System | Assumptions and limits |
| --- | --- |
| Electricity | Eastmere, Varen and Navaro feed the modelled grid. Most routes allow up to 2.5 km off motor roads, with exceptions for existing grid records. Remote highlands and outer islands use local supply. There are 232 grid and 183 local places. No voltage, load or restoration model is implied. |
| Water | A commune seat represents supply within 12 km of weighted path cost. The entire profile sampled at intervals of at most 50 m must stay between 180 m below and 100 m above the seat. The scenario assigns 176 piped places, 227 local sources and 12 rain-storage places. This screen omits pressure, demand, water quality and drought. |
| Fibre | Five exchanges serve 75 places. Selection considers grid access, existing fixed links, commune seats, size and the length outside motor roads. The normal off-road budget is 700 m. Towers without this connection use assumed wireless backhaul. |
| Mobile | The authored signal classes remain unchanged. The [GDAL viewshed method](https://gdal.org/en/stable/programs/gdal_viewshed.html) uses a projected 100 m surface, each of 29 mast heights, 1.5 m receivers, a 16 km limit and curvature coefficient 6/7. This measures line of sight alone. The projected grid uses 255 for sea. |

The distinction between 211 places with unknown reception and 67 with no service matters. Among assessed places, 12 have an authored service but no line of sight and nine have a sightline but no service. The [review list](data/national/analysis.json) flags these for follow-up. There are 95 places with one visible mast. An outage at that mast removes one line of sight. Reception may still be possible at another frequency or by diffraction.

For 23 sites, `facility_supply` uses published power and connectivity scenarios. The remaining 47 inherit place assumptions. At the most widely shared electricity link, 102 places with 361,178 residents depend on the assumed route. Among 20 mapped sites there, 15 lose grid power without backup, four have a backup source and one is independent. The calculation assumes one feed and no repairs or switching. An outage shows exposure, with no estimate of duration or actual interruptions to services.

## Check and reuse

From the checkout or extracted folder, the catalogue and impact tools use standard Python. The manifest checks for missing or changed files. It does not authenticate a publisher.

```sh
python -B scripts/national_catalog.py verify data/national
python -B scripts/national_impact.py data/national/national.gpkg rank power --top 5
python -B scripts/national_impact.py data/national/national.gpkg fail power U-NE-35794b9275f62330
python -B scripts/national_impact.py data/national/national.gpkg access hospital rainy_mixed
```

With two editions available, `python -B scripts/national_catalog.py diff OLD.gpkg NEW.gpkg` reports inserted, changed and retired keys per dataset. It compares field and geometry values, excluding storage IDs. Compare raster metadata and file checksums separately. Project timestamps and database layout can differ between equivalent builds.

| Check run for this edition | Result and interpretation |
| --- | --- |
| [GeoPackage standard](https://www.geopackage.org/spec140/) and [GDAL validation](https://gdal.org/en/stable/programs/gdal_driver_gpkg_validate.html) | GDAL's extended checks, SQLite integrity, key uniqueness and relation checks pass. The 30-file manifest covers the national data and its two viewers. The closure map and CSV under `examples` are checked separately against the routing model. |
| GEOS spatial consistency | 109,905 geometries, no empty or invalid features. Commune overlap and gap discrepancy below 1 m² across the national area. All 415 places and all linked residential and address points fall in the expected communes. |
| Terrain and water | 762,649 active samples drain to 6,985 receiving sea cells. Both lakes have one outlet. No cyclic flows. All 47,642 shared land and water heights match. An independent GDAL Horn slope calculation differs by 0.43° at the 95th percentile in the interior. |
| Transport and housing | All 21,000 earlier trip comparisons accounted for. Independent 400 m grade windows reach 24.6% on added paths. All weighted origins are on dry cells. Place and district household totals reconcile. |
| [QGIS routing](https://docs.qgis.org/latest/en/docs/pyqgis_developer_cookbook/network_analysis.html) | QGIS independently reproduces all 23,240 fastest times and reachability states, including 216 missing routes. This checks graph calculations using the same assumed speeds. |
| Alternative calculations | SciPy and NetworkX check the approach paths and disruption results. An independent HiGHS optimisation checks the hospital allocation objectives. Both browser maps are exercised offline at desktop and phone sizes. |

### What to test before a higher-stakes simulation

1. **Travel.** Vary the assumed crossings, household sampling, vehicle access and ferry schedules. Check disagreements on foot against the terrain. Use [WHO AccessMod](https://www.who.int/tools/accessmod-geographic-access-to-health-care) as a second travel-time model when consistent travel speeds, barriers and travel modes are supplied. Add staffing, catchments and capacities before inferring who receives care.
2. **Hydrology.** Compare the single-receiver basins to [GRASS r.watershed](https://grass.osgeo.org/grass-stable/manuals/r.watershed.html) using multiple flow directions on a projected working copy. Group outlets into estuaries first. A flow-accumulation map cannot provide flood depths without rainfall, infiltration and channel geometry.
3. **Utilities.** Test the water routes in [EPANET](https://www.epa.gov/water-research/epanet) once pipe diameters, demands, reservoirs and pump curves exist. Assess radio coverage against [ITU-R P.1812](https://www.itu.int/rec/R-REC-P.1812/en) with frequencies, transmitter parameters, land clutter and receiver assumptions. Prioritise the 21 conflicting mobile records.

These were proposed studies in edition 2026.6. The completed checks above establish internal consistency for a fictional model. They cannot establish field accuracy, legal boundaries, infrastructure safety or service quality.

## Rebuild

Use a QGIS Python environment with matching GDAL and PROJ resources. Tested with Python 3.12, QGIS 4.4, GDAL 3.13, GEOS 3.15, NumPy, Shapely 2.1 or later, SciPy with MILP support, NetworkX and pyproj. Set `PROJ_DATA`, `GDAL_DATA` and the QGIS prefix for the installation. Use `QT_QPA_PLATFORM=offscreen` for headless rendering. Keep Python assertions enabled. Use a new directory for experiments.

```sh
python -B scripts/build_national.py --check
python -B scripts/build_national.py NEW_DIRECTORY --views PREVIEW_DIRECTORY
python -B scripts/national_transport.py data/national/national.gpkg ST-0739 HF-004 --season rainy
python -B scripts/crossing_access.py data/national/national.gpkg --view my-map.html > my-closures.csv
python -B tests/crossing_access.py
python -B tests/package_national.py
python -B scripts/package_national.py NEW_ARCHIVE.zip
```

The build stages all outputs and runs the component and integrated checks. `--check` discards the staged copy. The test for crossing access also compares the included example CSV. Run `node tests/national.mjs`, `node tests/national_relief.mjs` and `node tests/crossings.mjs` with Playwright and its Chromium browser installed. Set `SOLMARA_PLAYWRIGHT` to an installed Playwright module if needed. Set `SOLMARA_VIEWS` to an existing directory to save screenshots.

Without a directory the build writes to `data/national` and refuses to replace an existing snapshot. To refresh that managed folder, first close GIS applications, verify and retain the prior package. Then run `python -B scripts/build_national.py --update`. The update checks database sidecars, copies changed products to a staging folder and replaces individual files with the manifest last. It cannot replace the whole directory in one transaction. If interrupted, do not mix the files. Build to a fresh directory or restore a complete verified copy. Regenerate the closure CSV and map if inputs change.

The [source island fixture](https://github.com/Azgaar/Fantasy-Map-Generator/blob/3b2435b730cc2b8aba381cf331e845b0067b3251/tests/fixtures/1.112.1.map) supplies the original Weytes, Nor and Pyr shapes. The setting, geography, people and scenarios are synthetic. Cite *Solmara Atlas, DPG Collaborative, national edition 2026.6, baseline 1 January 2026*. See [Apache 2.0](LICENSE), [Azgaar's MIT notice](licenses/Azgaar-MIT.txt) and the [Three.js licence](miniature/vendor/three/LICENSE).
