# Rain, drainage and crossings in Solmara

**At the same 130 mm mean rainfall, the slower-infiltration case produces 468 million m³ of direct runoff. The faster-infiltration case produces 278 million m³.** At seven crossings the computed water level exceeds the assumed bank height even under the most generous section in both cases. These seven become candidates for an inspection exercise in the [route map](data/current/Simulations.html). No bridge is recorded as damaged.

Open the [national database](data/current/solmara.gpkg) and filter `storm_crossings` by `scenario`. The two causeways lack a stream section and stay outside this screen. The country, the events and the channels are synthetic.

## Events and their interpretation

| Event ID | Mean rain in 24 h | Soil analogue | Direct runoff | Fraction of rain | Crossings above the assumed bank, lower / central / upper |
| --- | ---: | --- | ---: | ---: | ---: |
| `rainy` | 50 mm | B | 23.8 million m³ | 6.2% | 0 / 2 / 8 |
| `cyclone` | 130 mm | C | 467.6 million m³ | 47.2% | 16 / 94 / 140 |
| `drained` | 130 mm | B | 278.0 million m³ | 28.0% | 7 / 50 / 122 |

The totals count each contributing grid cell once, including the lake surface. A cell has a nominal area of one hectare. The [run audit](data/studies/runoff/audit.json) also evaluates the rain and excess on WGS 84 ellipsoidal cell areas to measure the effect of working on a geographic grid. The working grid covers 7,626.49 nominal km². The same cell footprints span 7,632.38 km² on the ellipsoid. Shoreline discretization and the exclusion of fractional cells explain why neither equals the administrative polygon area. The severe event gives 467.94 million m³ with ellipsoidal cell weights, about 0.07% more. The totals are event volumes. They do not measure river discharge or water depth at a property.

[Mauritius Meteorological Services](https://metservice.intnet.mu/torrential-rain/torrential-rain-warning-system.php) uses 100 mm in its torrential rain warning criteria alongside conditions for continued rain. That helps set the scale of a wetter exercise. The [Réunion climate description](https://meteofrance.re/fr/climat/pluviometrie-et-temperatures-la-reunion) supports greater rainfall on windward slopes than in the lee. Solmara has no gauge record from which to estimate a return period. The event names, durations and intensities are scenario choices. Neither storm surge nor a cyclone track is simulated.

**Local rainfall.** Smooth elevation over a 2 km standard deviation, treating sea as zero. Increase rainfall with elevation and with uphill exposure to assumed southeasterly winds. The elevation term saturates gradually, the directional term is bounded, and the final pattern is normalized to the national mean on active cells. This is a reproducible spatial hypothesis. It cannot resolve convective storm cells. The two severe cases share the exact same rainfall field.

**Initial loss.** Use the [Mauritius Land Drainage Master Plan, table 27](https://lda.govmu.org/lda/wp-content/uploads/2025/08/MD235%20AdaptAction-Mauritius-LDMP%20%28D5.1%29Vol1.pdf#page=227) as an analogue for initial abstraction, in millimetres. Each scenario applies a soil group to the whole country to isolate a sensitivity. There is no mapped soil survey.

| Cover code | Meaning | B | C | Evidence |
| --- | --- | ---: | ---: | --- |
| 1 | Lake | 0 | 0 | Assumed open water |
| 2 | Built up | 4 | 4 | Mauritius built-up category |
| 3 | Crops | 14 | 9 | Agriculture |
| 4 | Open vegetation | 32 | 18 | Scrub |
| 5 | Woodland | 42 | 22 | Forest |
| 6 | Bare rock | 6 | 4 | Assumed low storage in exposed rock |

The 400 m land-cover reference is sampled at 100 m. Extend the nearest dry class into newly resolved shore cells. Apply mapped farms and then built-up polygons, then the 100 m lake mask. This preserves towns within coarse vegetation cells. Equal loss values explain why town-centre runoff can stay the same between the two 130 mm events even where upstream runoff changes substantially.

For rainfall `P` and initial loss `Ia`, excess is zero up to the loss threshold and `(P - Ia)² / (P + 4 Ia)` above it. This uses the [USACE SCS event equation](https://www.hec.usace.army.mil/confluence/hmsdocs/hmstrm/canopy-surface-infiltration-and-runoff-volume/infiltration/scs-curve-number-loss-model) with `Ia = 0.2 S`. The atlas applies the equation per cell. It does not import Mauritian design coefficients or assign an engineered drainage standard to Solmara.

## Routing at two scales

1. **National water accounting.** The 100 m [receiver grid](TERRAIN.md) sends each active cell to one downstream neighbour in strictly increasing order of contributing area. Incoming flow and local excess move once, ending at ocean cells. The sum of receiving cells must reproduce total direct runoff to one part per million. Lakes pass through event water immediately. Storage, delayed release, baseflow and groundwater return are absent.
2. **Independent watershed comparison.** [GRASS r.watershed](https://grass.osgeo.org/grass84/manuals/r.watershed.html) works on the 100 m EPSG:32744 grid shared with the visibility and health studies. Compare a single receiver, multiple receivers at convergence 5, and multiple receivers after a 2 m trial incision along channel cells. A positive floor preserves low coastal reaches. Repeat the last run weighted by the severe event excess. No incision reaches the canonical DEM.
3. **Coastal accounting.** Stopping at the last dry cell missed water at the edge of the computational mask. Extend support by exactly one receiving cell below sea level. Give these cells zero area and zero rainfall weight. Count water only once, at terminal exits on this strip. Each method accounts for all 763,067 projected land and lake cells. The weighted run receives and releases 467,807,557 m³. Its 0.038% difference from the original grid arises during resampling. The distributed rasters exclude the artificial receiving strip.
4. **Outlet groups.** Assign each coastal exit to at most one mapped primary river mouth, its nearest within 700 m. [Estuaries](data/studies/runoff/estuaries.csv) compare local groups at 13 mouths. Smaller streams can share a buffer. Most coastal exits are outside these groups. The [five-radius check](data/studies/runoff/mouth_sensitivity.csv) repeats the assignment at 300, 700, 800, 1,500 and 2,000 m. Do not sum across radii.

At 700 m, the spread across routing methods exceeds 10% of the national value at **Belan and Ulman**. At Belan, changing grid alignment redirects part of the catchment about 1.6 km northeast. A second effect is the buffer boundary. The incised model places one exit 715 m from the mapped mouth, so increasing the radius from 700 to 800 m changes the grouped area from 24.61 to 37.64 km². At Ulman, all four results approach 64 km² by 1.5 km, but those groups include neighbouring streams. At Marindi, a secondary outlet moves from 671 to 702 m. Widening the buffer everywhere could hide a real change in direction. Keep the registered course and receiver grid as the geographic reference.

## How to read the two local models

The 25 m terrain around Marindi and Orvan receives one sixth of the day's **direct runoff** in a 30-minute sensitivity pulse. The input in mm/h is the full event excess divided by three. No additional infiltration is subtracted. Roughness is 0.035 along channels, 0.04 in built areas and exposed rock, 0.11 in crops, 0.16 on open vegetation and 0.35 in forest. These are exploratory values. The effective rainfall and roughness still come from a coarser grid.

**Where does surface flow concentrate?** [GRASS r.sim.water](https://grass.osgeo.org/grass84/manuals/r.sim.water.html) uses 1.5 million walkers, one worker and seed 137. A second severe run uses seed 871. Summing the raw depth response over the tile would imply 2.09 to 7.28 times as much stored water as the pulse supplied. [Harmon et al., section 2.2.1](https://gmd.copernicus.org/articles/12/2837/2019/#section2.2.1) describe the steady flow equation. GRASS 8.4.1 [accumulates walker weights](https://github.com/OSGeo/grass/blob/8.4.1/raster/r.sim/simlib/hydro.c#L307-L342) and [transforms the result](https://github.com/OSGeo/grass/blob/8.4.1/raster/r.sim/simlib/output.c#L215-L225). This does not track transient water in storage. The atlas publishes **within-tile percentile ranks** in `*_simwe_pct.tif`. No rescaling to force a water balance is performed. The two severe runs agree on the highest 1% of cells with Jaccard indices of 0.969 at Marindi and 0.945 at Orvan. These are intersection divided by union. They test numerical repeatability within the method.

**How much of the pulse remains?** The [conservative surface calculation](SURFACE.md) tracks water in storage and water leaving the tile. The `*_depth.tif` grids in metres come from that calculation. Compare the severe run with the smaller time step in `*_refined_depth.tif`. The [audit](data/studies/runoff/audit.json) records input, outflow and storage separately, as well as overlap between the two methods.

The tiles have open edges, no incoming upstream hydrographs, no tides, no sewers and no representation of kerbs, walls, doors or culverts. Zero means dry in the simulation. NoData lies outside the calculation. For the channel with the largest upstream area in each tile, trace the 100 m national receivers upstream from the cell centre. At Orvan (zero-based row 897, column 1,159), 30.3% of the severe runoff reaching that point originates beyond the tile. At Marindi (row 628, column 225), the share is 1.8%. The local models omit that inflow. Avoid property or floodplain decisions from these grids.

## What a crossing flag means

At each bridge or footbridge use the nearest routed channel pixel. Use a short longitudinal sample along the largest contributing branch and downstream reach, keeping the local slope between 0.001 and 0.04. A [Manning calculation](https://www.hec.usace.army.mil/confluence/rasdocs/ras1dtechref/latest/stable-channel-design-functions/uniform-flow-computations) gives a normal stage in a trapezoid with unit side slopes. Roughness is 0.045 below a 1.5% grade and 0.060 on steeper reaches.

For upstream area `A` in km², assume a bed width of `2.2 (1 + A)^0.45` metres and a bank height of `0.6 + 0.38 A^0.24` metres. The three discharges multiply the daily mean direct runoff by 1, 3 and 6. The corresponding widths are 125%, 100% and 75% of the nominal bed width. The assumed section sizes and peak multipliers are deliberately variable. They are uncalibrated. A peak cannot be recovered from a daily volume alone.

| Flag | First test above the bank | Meaning for the map |
| --- | --- | --- |
| `all` | Low discharge, wide bed | Exceeds the assumed bank in every section test |
| `central` | Middle case | Depends on the peak or section |
| `upper` | Higher discharge, narrow bed | Only the high case exceeds the bank |
| `none` | No test | No exceedance in these cases |

A 10% decrease in assumed channel roughness changes the two inspection sets from 7 and 16 crossings to 3 and 12. Increasing roughness by 10% gives 8 and 20. Raising the minimum slope from 0.001 to 0.002 gives 4 and 11. One crossing in the seven clears the threshold by only about 2 mm. Compare the resulting hospital journeys in `inspection_sensitivity`. In the expanded exercise with both ferries paused, 226,848 residents have no hospital route under the starting assumptions. The rougher case gives 354,862.

In the audit and summary, the four flags are mutually exclusive. In the first table, the exceedance counts are cumulative across tests. The severe case has 16 `all`, 78 `central`, 46 `upper` and 31 `none`. Flags compare values before rounding. Six decimals on stages preserve the comparison at close margins, with no claim of measurement precision. Bridge deck heights, scour, obstructions, flow under pressure and structural condition are unknown. The [operational exercise](SIMULATIONS.md#reopening-links) pauses selected routes without asserting a failure.

## Run and inspect

Use the [QGIS Python environment](NATIONAL.md#rebuild) with NumPy, SciPy, GDAL and pyproj, plus GRASS GIS 8.4 with the standard modules. Keep the two [host](scripts/storm_runoff.py) and [GRASS](scripts/grass_runoff.py) scripts together. Work in a fresh directory.

```sh
python -B scripts/storm_runoff.py NEW_DIRECTORY --grass grass
python -B tests/storm_runoff.py NEW_DIRECTORY
```

The other supported invocation is `--grass container:NAME --work-root PATH`, where the named local GRASS container has that working folder at `/analysis`. Only intermediate grids and the GRASS script need to cross that mount. Use the same version and seed settings for comparison.

Inspect [place values](data/studies/runoff/places.csv), [channel sections](data/studies/runoff/crossings.csv), the [test suite](tests/storm_runoff.py) and [map themes](STUDY-MAPS.md). File units, reference systems and checksums are in the [current catalogue](data/current/catalog.json).
