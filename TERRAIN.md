# Simulation terrain

Use the 100 m model to compare slopes, trace a valley to the coast or intersect catchments with service areas. Use the 25 m tiles for close views of Marindi and Orvan. These are synthetic terrain scenarios constrained by the [400 m Atlas geography](data/geography/catalog.json). Finer spacing adds modelled detail between existing samples. It supplies no new observations or evidence of real-world accuracy.

## Build and check

Run from the Atlas checkout in a Python environment with GDAL including its NumPy bindings, matching PROJ data, NumPy and SciPy. The build was checked with Python 3.12, GDAL 3.13.3, NumPy 2.5.4 and SciPy 1.18.1. Choose a separate output directory. Rebuilding replaces the eight named GeoTIFFs, `terrain.json` and `basin_crosswalk.csv` there.

```sh
python -B scripts/national_terrain.py OUT_DIRECTORY
python -B tests/national_terrain.py OUT_DIRECTORY
```

The check reads the written rasters and independently reconstructs downstream steps, upstream area balances and both kinds of basin overlap. It checks every shared height, settlement, river reach, bridge and footbridge, plus both lake outlets and both local tiles. Run the tests without a directory for just the small routing examples.

## Read the grids

All rasters use WGS 84 longitude and latitude (EPSG:4326), north up, with −9999 for ocean. Distances use the Atlas convention of 109.45 km per degree of longitude and 110.61 km per degree of latitude. National grids have 1,441 rows and columns. Cell (4r, 4c) shares its centre with parent cell (r, c). The national surface contains 762,649 active samples, or 7,626.49 nominal km² including lakes. For precise boundary overlays use the vector shore.

| File | Meaning |
| --- | --- |
| `elevation_100m.tif` | Metres above fictional mean sea level, including lake surfaces. |
| `slope_100m.tif` | Degrees from central differences at nominal 100 m spacing. Ocean neighbours contribute zero metres. Open lake cells have zero slope. |
| `water_100m.tif` | 0 dry, 1 channel centreline, 2 lake. A channel crossing a sample does not imply a 100 m wide river. Use the vector geometry for local intersections. |
| `flow_direction_100m.tif` | Single downstream neighbour, 1 east, 2 southeast, 3 south, 4 southwest, 5 west, 6 northwest, 7 north, 8 northeast. |
| `contributing_area_100m.tif` | Upstream area in nominal km², including 0.01 for the current cell. |
| `outlet_100m.tif` | First receiving ocean sample for each active cell. Its zero-based index is row × 1,441 + column. There are 6,985 exits including direct coastal runoff. |
| `marindi_25m.tif`, `orvan_25m.tif` | Elevation in metres, 481 × 481 samples over a 12 km span around the 100 m samples nearest market MK-001 and settlement ST-0904 respectively. Each tile retains the national heights at all common centres. |

Follow the saved receivers on the original grid. Reprojection and resampling change the cells and invalidate addresses. Each dry cell and stream descends. Lake flow can be level, with one exit per lake. The local tiles have open boundaries and no internal dry pits. Checks follow each national channel across its 25 m substeps, including the descent from the last open-water sample at the Lake Indara outlet. Use the national grid for contributing area and outlets because runoff also arrives from outside these tiles.

## Join catchments across scales

Use `basin_crosswalk.csv`. Join the integer `outlet_100m` to the fine outlet raster and `basin_id` to `basin_outlets.basin_id` in the [physical GeoPackage](data/geography/solmara.gpkg). The combination identifies one row. The 14,098 rows form a many-to-many relationship. A fine outlet number has a different meaning from the numeric part of a 400 m basin ID.

- `count` counts all active 100 m centres in the overlap, including rivers and lakes. Multiply by 0.01 for nominal km². Each centre uses the nearest parent cell, rounding exact ties east or south. Keep blank parent IDs when summing areas. The nearest parent is offshore for 4,357 fine samples. For 451 fine outlets every sample has a blank parent.
- `shared_dry_count` compares drainage at exactly coincident dry centres. It excludes fine channels, lakes at either scale and ocean. Multiply by 0.16 for a nominal comparison area on the parent lattice. Do not add these counts to `count`.

Of 45,329 common dry centres, 5,688 fall outside their parent basin's largest overlapping fine outlet. This represents 910.08 nominal km² of split assignments. Neighbouring sea cells can divide a single estuary, so this measure includes changes in shoreline discretisation as well as shifts in divides. Of the 1,629 parent basins with common dry samples, 1,017 split between at least two fine receivers.

| Parent | Common dry centres | Fine exits represented | Largest fine overlap | Nominal km² outside largest |
| --- | ---: | ---: | ---: | ---: |
| BAS-42714 | 182 | 5 | 70 at 676293 | 17.92 |
| BAS-77550 | 206 | 7 | 95 at 1234678 | 17.76 |
| BAS-12521 | 585 | 8 | 476 at 198405 | 17.44 |

For example, the next 54 centres of BAS-42714 drain to 676292, one sea sample west of 676293. Keep both when aggregating a service area that includes both mouths. Assigning the whole parent to the largest overlap would discard this distinction.

## How the model works

1. Subdivide the parent surface with a cubic spline. Add two scales of seeded, spatially correlated variation weighted by local relief. Remove the component already resolvable on the coarse lattice. This leaves gentle plains and greater variation along steep ridges. The national seed is 202605 and the local seeds are 502 and 904.
2. Sample the island and lake polygons at the new centres. Retain all 47,642 coincident active parent heights exactly, including the three summits at 2,470, 3,000 and 2,410 m. The 54 extra vertices supporting the older coastal mesh lie offshore and drop out.
3. Trace the 332 ordered river reaches on the new grid. Fit descending profiles between fixed heights using the original triangular surface with a small linear grade to resolve ties. The first ocean cell can move up to 300 nominal metres from the parent mouth. All 133 bridge and footbridge centres fall on routed channel samples. The nine parent lake links describe connectivity through open water. Here a tree across each flat surface converges on its spillway.
4. Following the [USGS distinction between flattening water and enforcing drainage](https://www.usgs.gov/ngp-standards-and-specifications/lidar-base-specification-appendix-2-hydro-flattening-reference), retain the lake levels, raise low dry banks and route underneath bridges. Two samples at Lake Indara's western edge form a narrow bank between the lake and a lower parent point. This raster generalisation leaves the vector lake untouched.
5. Apply a variant of [Priority-Flood](https://doi.org/10.1016/j.cageo.2013.04.024) seeded at the coast, channels and lakes. Open a short notch along the parent drainage direction where a new saddle would force a known height upwards. Route dry terrain along the steepest permitted downslope edge, avoiding diagonal shortcuts across channels. The first accumulation pass shapes small gullies using slope and contributing area. Remove the coarse component of that adjustment. Fit the channel floor and lateral banks together, using the next downstream height as a conservative reference. Where a straight notch would undercut a bank, search for a short alternative descent. Recompute all receivers and catchments. The largest remaining difference where a lateral bank lies below the next channel cell is 1.68 m. This is a relief design rule without calibrated erosion rates, rainfall or discharge.

## Settlement checks and limits

All 415 gazetteer locations keep their coordinates and round to dry samples. The median absolute difference between the nearest 100 m sample and the interpolated Atlas place height is 0.44 m. The 95th percentile is 4.34 m and the largest difference is 18.06 m at Kalem. This compares two sampling methods on fictional terrain.

Four coastal locations needed one additional land sample apiece. Drenyr changes from 1.90 to 2.25 m, Salvet Quay from 2.70 to 2.45 m, Belmaro from 1.50 to 1.81 m and Davesa from 1.40 to 1.58 m under this comparison. The settlement records, boundaries and service scenarios stay unchanged.

The model does not resolve channel sections, bank structures, individual roof sites, road grades, flood depths or radio propagation. Use the [river register](RIVERS.md) for names and seasonal classes, and the original transport network for crossing permissions.
