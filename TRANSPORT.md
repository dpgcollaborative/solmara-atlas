# Travel from every named place

On Pyr, a family in Calen can walk to the village, take the ferry and continue to Carrowen District Hospital. In the rainy season the model allows about 12 h 09 min for that trip, including 65 minutes to board. Cancel the ferry and the family has no modelled route to the hospital.

Use the national GeoPackage with [the route tool](scripts/national_transport.py). These examples use Python with GDAL's `osgeo` bindings. Replace `national.gpkg` with the path to your copy.

```sh
python -B scripts/national_transport.py national.gpkg LC-030310-01 HF-004 --season rainy
python -B scripts/national_transport.py national.gpkg LC-030310-01 HF-004 --season rainy --close FR-02
python -B scripts/national_transport.py national.gpkg ST-0904 HF-004 --mode walk
python -B scripts/national_transport.py national.gpkg ST-0542 HF-001 --baseline
```

Look up origin and destination IDs in `net_stops`. The 498 stops include 415 gazetteer locations, 70 facilities, nine homes and four ports. A place and its local facility can have different coordinates. The result gives elapsed minutes, metres, waiting time and ordered steps. Each step includes an initial compass heading or boarding instruction, a movement mode and longitude-latitude coordinates in travel order. Names and headings describe the fictional map. They carry no information about signage, turn restrictions or real-world safety.

| Mode | Allowed movement |
| --- | --- |
| `walk` | Walk on open roads, trails and approaches. No sailings. |
| `drive` | Take a vehicle where available and walk other permitted land legs. No sailings. |
| `mixed` | As for drive, with optional passenger ferry crossings. The default. |

All modes use `dry` by default. Choose `rainy` for the slower speeds, longer ferry waits and walking fallback on the seasonal road. Vehicles are assumed available wherever a road is open, including after a walk or ferry. Transfers, queues, schedules, rest stops and overnight stays have no additional cost. Each sailing adds its wait once. A long itinerary can exceed a day.

Repeat `--close` to block multiple crossing, edge or ferry IDs for one query. Closing a crossing blocks its node and all movements through it. Closing an edge removes both directions. Unknown IDs raise an error. A valid query that cannot connect the stops returns `unreachable` with null times. The package stays unchanged.

## Compare with the earlier journeys

The [2026.5 facility estimates](data/country/facility-travel.csv) use the settlement or home as the start and the facility address as the destination. Use `--baseline` to exclude new paths and reproduce that graph. Use `walk` for the former `foot` mode. Round the total minutes and metres only at the end, with a one-minute minimum for any nonzero journey.

| Earlier result | With modelled paths enabled | Comparisons |
| --- | --- | ---: |
| Reachable | Same rounded time, distance and wait | 18,918 |
| Unreachable | Still unreachable | 1,234 |
| Off-network | Now reachable | 818 |
| Off-network | Still no route in the selected mode | 30 |

The last two groups involve Edor, Corga or Edor's visiting office. The new footpaths are assumptions. Edor retains its short local walk to the visiting office in both graphs. The original [regional comparisons](data/context/travel-times.csv) end at settlement centres and use their own mode rules. For example, Orvan to the Carrowen hospital address takes about 344 minutes on foot in the dry season. Orvan to Carrowen Harbour's settlement anchor takes 358 minutes in the regional scenario.

## Find the nearest service

With `scripts` on the Python import path, read the GeoPackage once and run a single search from a set of destinations.

```python
from national_transport import Router

router = Router("national.gpkg")
times = router.targets(["HF-001", "HF-004"], mode="mixed", season="rainy")
minutes, metres, wait, site = times["LC-030310-01"]
trip = router.route("LC-030310-01", site, mode="mixed", season="rainy")
```

Only reachable stops appear in `times`. The bidirectional graph minimises time, then distance, waiting time and destination ID. Use `closed=("FR-02",)` in either call for a disruption. Use `Router("national.gpkg", baseline=True)` for the earlier network.

## Inspect the geometry and costs

All four layers use WGS 84 and text `id` keys. Distances use the same local metric grid as the other Atlas journeys.

| Layer | Contents and joins |
| --- | --- |
| `net_stops` | Named origins and destinations. Join `node_id` to `net_nodes.id`. Multiple stops can share one node. |
| `net_nodes` | 1,217 points. Degree counts incident legs before closures. |
| `net_edges` | 1,272 lines between `from_node` and `to_node`. All are bidirectional. `length_m` gives distance. Use the matching cost field such as `rainy_mixed_min`. A null cost forbids travel. Costs already include `rainy_wait_min` or `dry_wait_min`. The corresponding `*_vehicle` flag identifies vehicle legs in drive and mixed modes. |
| `net_crossings` | 173 crossings linked by `node_id`. These include 132 regional crossings, three street crossings and 38 assumed footbridges. `reach_id` links to the water network except at causeways. Season describes the stream. The footbridges remain open unless closed in a scenario. |

Use stop IDs for long-lived scenarios. Node IDs encode coordinates. Existing crossing and ferry IDs come from the source geography. The `NE-` and `NP-` edge keys include a fingerprint of ordered geometry and source identity. New `NX-` crossing keys include the location and stream reach. These keys survive row reordering. Moving, reversing or splitting an alignment can change them. Verify saved closures against the intended location and ID after changing editions. Keep the edition with any saved itinerary, since costs can change even on an unchanged leg.

The one-based `source_index` points into [network.json](data/country/network.json) for that edition only. The optional `source_edge` links regional segments to `transport_edges.edge_id`. Splits preserve the original length and costs in proportion to each part. New paths have `modelled=1` and neither source reference. Their `name` gives the ID of the place the branch serves. The entire country is fictional, including the supplied network.

Use the vector reaches to locate crossings. All 38 added footbridges intersect their stream lines. On the [100 m water grid](TERRAIN.md), 31 fall directly in a channel cell. The other seven fall next to a channel, within 95 m of its nearest cell centre. The raster traces a single downstream neighbour per cell.

## How the walking paths were estimated

The build adds 351 branches totalling about 1,025 km. It keeps all supplied addresses and locations fixed. A 200 m search mesh samples the 400 m elevation model along 16 directions. It favours gentler slopes and penalises crossing channels, especially perennial streams. Water beyond the coastline and in lakes is excluded. Paths join at the first public connection or already connected branch, avoiding new through-routes between existing roads. A local search goes around mapped roofs. Paths may cross farm fields under the assumption that a narrow walking track is available. The settlement point at Rudyr lies within two metres of an existing roof, so the path uses a smaller clearance there.

For these added paths only, the dry and rainy walking speeds are 3 and 2 km/h. Each metre of absolute vertical change adds 0.05 minutes in either direction, a symmetric allowance for hilly terrain. `relief_m` estimates cumulative vertical change and `max_grade_pct` reports the steepest sampled grade on each added leg. The build rejects values above 25% on this terrain model. Coarse elevation samples can hide short steep slopes, steps or gullies. No barrier-free access or bridge engineering assessment is implied. Existing roads use the supplied effective speeds even on steep sections.

An independent check against the national 100 m elevation grid measured net elevation change over 400 m along each continuous alignment, advancing 100 m at a time. The steepest 400 m stretch measured 24.6% on the new paths, 20.4% on existing trails, 15.6% on local roads and 13.2% on main roads. This check excludes alignments shorter than 400 m. A driver or walker can encounter a steeper pitch within a stretch.

## Rebuild and check

From the repository root, use QGIS Python with GDAL, NumPy, Shapely 2 and SciPy. Set matching GDAL and PROJ data paths for the installation. Use a fresh output directory.

```sh
python -B scripts/national_transport.py OUTPUT_DIRECTORY
python -B tests/national_transport.py OUTPUT_DIRECTORY
```

The build produces `transport.gpkg` and a small `transport.json` layer inventory. The standalone package accepts the same route commands as `national.gpkg`. The checks cover connectivity in both seasons, the 21,000 historical comparisons, source geometry and costs, junctions, streams, roofs, directions and closures.
