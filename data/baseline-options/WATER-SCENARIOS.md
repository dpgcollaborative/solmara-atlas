# Could water reach the homes above the outlet?

All 176 settlement outlets in the adjusted ordinary-day network (Atlas source guide, `WATER.md`) reach the model's 15 m pressure target. Yet **204,460 residents live on modelled ground above the full tank assigned to their settlement**. Even the highest tank sharing the source falls below the ground of 42,708 residents. These figures flag where to investigate local distribution. They cannot establish how many households lack water.

The comparison uses G2 with A4 buildings. It covers 201,462 occupied doors, 261,597 households and 1,082,851 residents. The 227 local-source places and 12 rain-storage places fall outside the piped model. No connections have been inferred for them.

## Two gravity bounds

A full tank has 8 m of water above its base. Subtract the full surface elevation from the building's ground elevation. A positive gap means gravity alone cannot lift water to that ground from that tank. Zero would leave no head for flow. A negative gap leaves some height before losses. The comparison assumes full storage and ignores friction, drawdown, floor heights, valves and local pumping.

| Screen | Assigned zone | Highest tank at the same source |
| --- | ---: | ---: |
| Places with any residents above the surface | 21 | 11 |
| Households above | 53,458 | 11,125 |
| Residents above | 204,460 | 42,708 |
| Residents more than 10 m above | 159,312 | 33,098 |
| Residents with less than 10 m of ideal head | 291,514 | 57,198 |
| Residents with less than 15 m of ideal head | 367,822 | 71,142 |

The rows overlap. The second column of figures allows any tank under the same source ID, ignoring whether the pipes connect the zones or the tank can meet their demand. Both columns use the same occupied buildings. Neither the 10 m nor the 15 m screen measures pressure at a home.

For example, Navaro (`ST-0649`) has an outlet minimum of 15.80 m. The low zone's full surface is at 21.6 m above the model datum. Buildings housing 113,618 people sit higher. Even at 93.3 m, the shared source's highest full surface leaves 27,682 people above it. Survey elevations and trace any uphill branches, boosters and local storage before estimating household access.

A4 gives each door the 100 m terrain cell at its **building centre**, rounded to 0.1 m. Using the unrounded cell instead changes the two above-surface counts to 204,817 and 42,742. This tests rounding on the same grid. It cannot resolve terrain within a cell or establish actual door heights. All occupied doors in scope have heights. Missing heights would be reported separately and excluded from the corresponding threshold counts.

## Would the tanks fit?

The 98 equivalent cylinders use the study's storage volumes and depth. Their radii are the square root of volume divided by 8π. Distances use metres in EPSG:32744. Subtracting the radius from centre-to-building distance gives clearance. Negative values indicate overlap. The 20 m preparation margin is a modelling choice.

Against 276,936 A4 structures, **15 tank footprints overlap 27 buildings**. Of these buildings, 24 house 107 residents. Three tank centres lie on building footprints. A total of 27 tank sites have less than 15 m clearance and 28 have less than 20 m. These are geometric conflicts in a fictional layout. No one has been relocated.

The optional layout keeps 64 sites and offers 33 alternatives about 200 to 2,402 m from their original points. Those include 27 of the 28 sites with insufficient building margin, covering every direct building overlap. Six further moves address mapped farm or road constraints. **Orivale (`ST-0107`) remains unresolved.** Its nearest building clears the cylinder by 5.21 m, but a lane and ten door walks intersect it. No eligible grid centre was found there.

The search preserves source, zone, tank base, storage capacity and static water levels. It processes zones in ID order, reserving all original and selected cells and their immediate neighbours. It takes the closest eligible replacement to the original centre. The search tests the following conditions.

- The site lies within 6 km of the source seat. A three-by-three neighbourhood must be dry, the central slope at most 8 degrees and the stand at most 12 m. Capacity over 1,000 m³ limits support to 2 m.
- The footprint plus 20 m must fit on mapped land clear of A4 structures, lots, lanes and walks and the G2 parcels, buildings, farm plots, service points, regional links, water reaches and lakes.
- The straight feeder transect to the seat samples at intervals of about 25 m or less. Valid ground must stay at least 1 m below the base, on land or in channel cells. Four candidate transects touch channel cells.

Grid elevations cannot establish foundation stability, usable rights of way, flood risk or land availability. The transects are terrain checks only. Changed feeder lengths could alter losses, pump duty and outlet pressures. No new hydraulic run was made. Moving the tanks at fixed grades cannot resolve the height gaps.

## Reuse the comparison

The [water folder](water/) contains seven files.

| File | How to use it |
| --- | --- |
| `summary.json` | Read scope, thresholds, unknowns, tank actions and the parent manifest. |
| `doors.csv.gz` | Join `door_id` and `building_id` to A4. Compare signed `zone_gap_m` and `source_gap_m` at registered `ground_m`. Use `grid_m` for the rounding check. |
| `places.csv` | Look up a settlement by `place_id`. Compare its original outlet minimum with the resident counts and two surface elevations. |
| `sources.csv` | Use `source_id` to aggregate settlements once. Columns ending in `_homes` count households, `_above_grid` uses unrounded terrain and `_under_10m_head` or `_under_15m_head` count residents below the specified ideal head. |
| `tanks.csv` | Join on `zone_id`. Review current layer conflicts at the cylinder and at the margin in `current_intrusions` and `current_constraints`. Candidate fields are blank for retained and unresolved sites. |
| `clearance.csv` | Inspect each original A4 building within the 20 m margin. Filter `overlap=1` for footprint conflicts. |
| `sites.geojson` | Display WGS 84 point alternatives by `version` and `action`. Compare matching zones. Avoid counting current and candidate storage twice. |

Use the QGIS Python environment (Atlas source guide, `NATIONAL.md`) from the Atlas root. Set `QGIS_PYTHON` to its Python launcher and `OUT` to a staging directory with no existing `water` subdirectory.

```sh
"$QGIS_PYTHON" -B tests/baseline_water.py
"$QGIS_PYTHON" -B scripts/baseline_water.py data "$OUT"
```

The build verifies G2 inputs against the sealed manifest and matches the national slope and water grids to the G2 study's input hashes. The comparison leaves G2 and A4 unchanged.
