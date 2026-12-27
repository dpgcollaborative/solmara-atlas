# Rivers through settled valleys

How much of Solmara's drainage pattern depends on asking water to pass around villages? The comparison keeps all 415 named places fixed and runs the river model twice. It then checks the two networks against the same G2 roads, paths and A4 homes.

**Keep the current geography for journeys.** The alternative shows where river lines, homes and crossings would need joint revision. It gives no flood depths, probabilities, building damage, road closures or population at risk.

## Two runs at two scales

The `current` run protects points near village centres when filling depressions and choosing downhill neighbours. The `terrain` run omits only that list at the water stage. Both start with identical relief, settlement benches, coastal support and coordinates. Both retain the authored valley guides, named headwaters, lake outlines, windward rainfall pattern and protection for narrow extensions of the coast. Channel incision, spillways, final heights and catchments can respond to the change.

Each run supplies its own rivers, lake levels and flow directions to the 100 m terrain model (Atlas source guide, `TERRAIN.md`). This repeats the seeded refinement, fitting of channels and banks, scour, valley grading, routing and upstream counts. Both runs keep the national model's restraint on raising banks at settlement samples. The original exporter adds vertices at bridge points. Those matter when rasterising a bend. We retain each such point only where the new line still passes through it. The control restores 133 vertices and the alternative retains 79. These are inputs from the older physical map, distinct from the 171 G2 river crossings tested below.

| Settlement-centre check | 400 m grid | 100 m grid |
| --- | ---: | ---: |
| On a channel in the current run | 0 | 0 |
| On a channel in the alternative | 42 | 7 |
| Draining to a different sea cell | 63 | 81 |
| Sea cell shifts more than 1 nominal km | 21 | 20 |

The current parent grid gives 409 centres only their own cell's 0.16 km² of contributing area. That count falls to 169 in the alternative. At Lurva the parent result rises from 0.16 to 728.16 km², yet its nearest **100 m** sample falls from 0.94 to 0.06 km². The new river line passes about 104 m from the fixed point. A large upstream area in the coarse cell can describe the river beside a village while the finer centre sample drains a different slope.

Lake Indara's model level changes from 8.097 to 7.000 m. Lake Brenna remains at 8.890 m. Of 762,649 active fine samples, 21,261 change immediate receiver and 172,548 change receiving sea cell. Many downstream paths share a single changed link. Even a shift to an adjacent coastal sample changes the outlet ID.

## Where the geometry needs review

The vector comparison uses UTM zone 44S. It counts intersections with river centrelines, including seasonal reaches, and excludes links through open lakes. The two causeways and ferry lines are outside the river crossing comparison.

* All 171 G2 bridges and footbridges sit within 1 m of a current river. In the alternative 58 lie farther than 1 m from the nearest river, including 36 farther than 100 m.
* The alternative has 88 distinct intersections of a river and fixed transport line farther than 1 m from a registered crossing. There are 15 on main roads, 33 on local roads and 40 on trails. The control has none. Contacts are deduplicated at centimetre precision. The metre threshold is a matching tolerance. An intersection alone says nothing about road level or whether a new structure is required.
* Across all 276,936 A4 building outlines, the control intersects none. Alternative lines touch or cross 642 in 53 settlements. Of those, 627 have occupied doors accounting for 3,424 residents. This counts conflicts between fictional map layers.
* Of 251,817 occupied entrances, 4,136 in 60 places share a 100 m cell with an alternative channel, compared with zero in the control. Using the building centroid instead gives 4,140. A channel crossing a cell does not occupy its whole width. These counts overlap the vector checks and must never be added to them.

The model also checks upstream area at dry-coded fine samples. The heading gives the **minimum** contributing area. Each row counts residents attached to the sampled buildings. Thresholds are nested and illustrative.

| Sample | 5 km² | 10 km² | 20 km² |
| --- | ---: | ---: | ---: |
| Current building centroid | 8,239 | 1,024 | 0 |
| Alternative building centroid | 7,235 | 1,364 | 0 |
| Current entrance | 8,195 | 1,007 | 0 |
| Alternative entrance | 7,351 | 1,416 | 0 |

## Separate farm-track comparison

Only 35 of the 50,036 occupied entrances in the 168 smallholder, irrigated farming and remote highland settlements are more than 50 m from another occupied entrance. This straight-line measure uses the nearest neighbour anywhere in G2. It describes the compact settlement layout, with no inference about farm tenure.

To test a more dispersed layout, add a one-way track of 500 m or 1 km at an assumed 2 km/h before each existing rainy P2 mixed-mode trip. In the rural smallholder group, 82,870 of 208,064 residents initially have a trip within 60 minutes. The count falls to 58,897 with 15 extra minutes and 35,103 with 30. This applies the same delay to everyone in a group. It leaves homes, crossings, onward routes and the 14 hospitals at 13 stops fixed, including eight proxy stops. It introduces no additional pickup or terminal delay. It is independent of the alternative river model and measures neither the prevalence of dispersed homes nor care availability.

## Inspect or reproduce

Use the Atlas environment with Node and QGIS Python, including GDAL, SciPy, NumPy, Shapely and pyproj. From the Atlas root, choose a fresh unsealed output directory.

```sh
python -B scripts/baseline_drainage.py OUT_DIRECTORY
python -B tests/baseline_drainage.py OUT_DIRECTORY
```

Running the test without the directory builds a temporary pair. The builder checks the G2, P2 and national input manifests and the files it uses. It requires exact cell agreement with the archived current elevation, flow direction, upstream area and outlet at both scales, plus the 100 m water codes. It checks drainage cycles, downhill grades off lakes, unchanged masks and shared fine and parent heights. All outputs live under `OUT_DIRECTORY/drainage/`.

| File | How to use it |
| --- | --- |
| `changes.geojson` | Select `layer` equal to `current` or `terrain` for WGS84 river lines. Point layers are `place`, `crossing` and `unmatched`. Use the case with each reach ID because geometry can change between the same endpoints. |
| `places.csv` | Join by `place_id`. `current_m` and `terrain_m` are distances to the nearest river line. `shift_400_m` and `shift_100_m` measure outlet displacement on each nominal grid. Outlet numbers are zero-based row times grid width plus column, using widths 361 and 1,441. |
| `crossings.csv`, `contacts.csv` | Check nearest-line distances for each G2 crossing ID and locate unmatched contacts by edge ID and coordinates. The original reach ID belongs to G2. |
| `roofs.csv`, `overlap.csv` | Join intersected outlines by A4 building ID. Compare occupied samples by channel presence and upstream area, including counts entering and leaving each screen. |
| `tracks.csv`, `summary.json` | Read the independent track delays by zone, paired controls, counts and input editions. |
