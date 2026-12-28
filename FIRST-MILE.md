# How far is a hospital from home?

In Eastmere town, the rainy-season trip from the centre to the nearest mapped hospital takes 58.1 minutes. Giving every resident that journey puts all 79,200 people within an hour. Starting instead at representative homes puts about 8,200 within an hour. The hospital stays the same. With less than two minutes to spare, even a short walk matters.

This is a sensitivity test on a fictional map. The one-hour threshold illustrates the effect of changing the starting point. It has no clinical meaning. The model estimates time to the hospital entrance and says nothing about admission, staffing or care.

## Compare the same residents

The [housing model](HOMES.md) represents 1,318,200 people at 16,326 origins. Both sides use the same five hospitals and the same [mixed transport rules](TRANSPORT.md). The first starts at one of 415 settlement centres. The second starts at a residential entrance, walks to a public route and continues from there. A home can be closer to a useful road than its settlement centre.

| Residents within 60 minutes | Dry | Rainy |
|---|---:|---:|
| From the settlement centre | 909,497 | 727,366 |
| From home | 843,597 | 574,540 |
| Within the hour only from the centre | 72,546 | 164,969 |
| Within the hour only from home | 6,646 | 12,143 |
| Unknown, excluded from both estimates | 706 | 948 |

The net difference is about 66,000 people in the dry season and 153,000 in the rainy season. A different hospital is fastest for only 499 and 305 residents respectively. The resident-weighted median walk to join the network is about 443 m in each season. The 95th percentile is 1.53 km dry and 1.57 km rainy. These distances exclude any further walking on mapped trails.

The nine story households are already in the sample. Their original home stops offer a third comparison. For example, the rainy trip for Elvessa Corgan's household (`HH-0000001`) takes about 2.3 minutes from Marindi's centre, 4.1 minutes from the authored meeting point and 4.4 minutes from the illustrated entrance. An entrance and a meeting point can differ. The authored journeys stay unchanged.

## Inspect or reproduce the calculation

Use Python with GDAL, NumPy, SciPy, Shapely 2.1 or later, pyproj and NetworkX. Put `national.gpkg` and the matching [elevation_100m.tif](TERRAIN.md) in the same directory. Run from the Atlas checkout. The first command replaces `walk.csv` and `walk.json` in that directory. It leaves the network and elevation grid untouched.

```sh
python -B scripts/national_walk.py DIRECTORY
python -B tests/national_walk.py DIRECTORY
```

In `walk.csv`, filter to one `season` before summing weights. Join `id` to `residential_points.id` and `place_id` to `places.place_id`. Load `walk_wkt` as a line in WGS 84 / UTM zone 44S (EPSG:32744). It shows the inferred walk up to the point of entry. Millimetre rounding preserves geometry for checks and implies no survey precision.

- `anchor_min` and `anchor_hospital` give the settlement comparison. `minutes` and `hospital` give the residential result, including `walk_min`. Only linked households have a `story_id`, `story_min` and `story_hospital`.
- `edge_id` joins to `net_edges.id`. Measure `fraction` along the projected line from its first point. Travel toward `via_node`. Charge that fraction of the seasonal mixed cost for the first endpoint or its complement for the second. Continue along the network from that node.
- `status = estimated` means a screened route was found. `no-link` means the mesh has no acceptable connection. `walk-limit` means the fastest candidate would require over 3 km of inferred walking. A slower alternative with a shorter walk may exist. Both unknown statuses leave residential journey fields blank. Neither establishes isolation.

In `walk.json`, each season has a national summary and district summaries keyed by `district_code`. Within each 30, 60 or 120 minute threshold, `anchor_min` and `minutes` are **resident counts** for the corresponding CSV time fields. `lost` and `gained` count people crossing the threshold in each direction. `slower_15` and `faster_15` count changes of at least 15 minutes. `unknown_by_status` counts people, whereas `unknown_origins` counts sample points.

## How the walk is inferred

1. Start 40 cm outside the illustrated door to avoid treating the home as a shortcut. Build a Delaunay mesh around all building corners, doors and a 75 m grid extending seven cells in each direction from the nearest grid point to each home. This leaves room to go around obstacles. At Brenholm Quay, a narrower search missed 31 origins across the Belan that can reach Island Road on their own bank.
2. Keep legs up to 120 m on the vector islands, outside lakes, with 25 cm clearance from buildings and stream lines in both seasons. Sample each leg in five intervals on the 100 m elevation grid. Near shore, normalise the bilinear interpolation over available samples only if they carry at least half the weight. Reject missing heights and any interval steeper than 25%.
3. Project mesh vertices onto nearby public edges and screen each connecting leg the same way. Exclude ferries, causeways, private approaches and the Edor visiting office path as entry points. Require walking and mixed travel permission for that season. Use both directions of each eligible edge, including the cost of the partial leg.
4. Minimise total time over these candidates with a reverse shortest-path search from the five hospitals. Charge 3 km/h dry or 2 km/h rainy on the inferred walk, plus 0.05 minutes per metre of absolute vertical change (`relief_m`). The onward journey retains network permissions, crossing locations and ferry waits. It assumes vehicles are available wherever the graph permits driving.

The calculation assumes people can cross open yards, fields and roads. It cannot resolve walls, rights of way, flood depths, steps, local gradients below the terrain resolution or vehicle availability. An inferred path is one possible connection through the model. The mesh spacing, clearance, walking limit and speed assumptions can change the results. Use the paired counts to locate sensitive areas before refining the local data.
