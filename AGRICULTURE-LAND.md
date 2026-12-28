# Which land can the Marindi pilot use?

Look up `MV-0169` in the [field inventory](data/agriculture/land/fields.csv). The polygon covers 0.58 ha. Galel's centre lies 344 m from the sample point, yet the nearest mapped road is 2.15 km from the field edge. A grower could use a path missing from the map. A registry would still need to ask who cultivates the field, how they reach it and whether they can irrigate it.

The **1 January 2026** map contains **844 illustrative cropland polygons** in Marindi district, all in three communes. The pilot can draw examples from **707 candidates covering 2,995.22 ha**. The map has no national sample design. A blank elsewhere in Solmara means the map provides no field inventory there.

| Commune | Mapped hectares within its boundary | Candidate fields | Candidate hectares |
| --- | ---: | ---: | ---: |
| Talmera · XS-020203 | 1,358.97 | 243 | 1,069.78 |
| Marindi · XS-020205 | 1,460.24 | 308 | 1,260.54 |
| Odrena · XS-020207 | 837.53 | 156 | 664.90 |
| **District · XS-0202** | **3,656.74** | **707** | **2,995.22** |

## Reading the evidence

- Join the [map](data/agriculture/land/fields.geojson) to the inventory by `field_id`. It matches `farm_plots.area_id`, `parcels.id` and the country farmland feature's `area_id`. They represent the same land. Count it once. G2 supplies the polygons and A4 supplies current addresses. No agricultural operator, title, right to use land, seasonal crop or cultivated area follows from the geometry.
- `area_ha` measures the full polygon in WGS 84 / UTM zone 44S (EPSG:32744), divided by 10,000. The [commune breakdown](data/agriculture/land/parts.csv) contains 912 positive-area intersections. Sum these for administrative totals. In the inventory, `commune_code` names the largest piece and `commune_share_pct` gives its share. For example, 91.42% of `MV-0140` falls in Talmera. Assigning its whole 2.82 ha there would overstate Talmera's area.
- `easting_m` and `northing_m` identify a point inside that largest piece. `longitude` and `latitude` express the same point in WGS 84 degrees. `place_id`, `place_name` and `zone` describe the nearest G2 settlement centre **in that commune**. This proxy lets users inspect nearby conditions. It cannot establish the grower's residence or an irrigation scheme.
- `place_distance_m` is the straight-line distance from the point to that centre. `road_m` and `river_m` are minimum distances from the full polygon to G2 road and river centrelines. Roads include causeways and exclude trails and ferries. `trail_ids` lists intersecting G2 network edge IDs separated by a vertical bar.
- The nominal 100 m cell containing the point supplies `elevation_m` above simulated mean sea level. `grade_pct` estimates local percent rise from opposite neighbours in both axes. C3's **1995–2014** reference cells give mean annual rain (`rain_mm`), May through October rain (`dry_mm`, included in the annual total) and mean annual air temperature (`temp_c`, °C). These synthetic samples cannot resolve field drainage, soil, microclimate or 2026 weather. Some fields are smaller than one cell.
- `display` controls visibility at miniature scale. The 62 hidden fields remain in the inventory. Map colours distinguish neighbours. They have no crop meaning.

## Why 137 fields are held for review

A row has `candidate=1` when `flags` is empty. The screen selects straightforward examples for simulation. It cannot determine agricultural suitability, entitlement or whether a field is in use.

| Flag | Fields | Reason |
| --- | ---: | --- |
| `trail` | 78 | A G2 trail intersects the field. Check the actual route and shared access. |
| `cross_commune` | 68 | Positive area lies in two communes. Keep both pieces for review. |
| `terrain` | 2 | The valley drawing rule used grades up to 12% and elevation below 300 m. Finer G2 samples put MV-0823 and MV-0824 above 12%. |
| `authored` | 1 | NAGDI-PARCEL-000006 preserves a pre-existing riverside example of about 4 ha. Its drawn outline illustrates the recorded centre and size. |

Twelve fields have both `trail` and `cross_commune`, including `MV-0140`. Flags can overlap. The [summary](data/agriculture/land/summary.json) also reports zero conflicts with the land outline, lakes, illustrated river margins, road centrelines, country built-up areas, G2 buildings and other lots, A4 structures, lots, lanes and walks, and H3 homes and shelter exercises. The river check adds a 25 m verge to the map's illustrated half-width of 31 m plus eight times the square root of the upstream area in km², capped at 135 m before the verge. This is a drawing convention. It establishes neither a legal setback nor safety from flooding.

## Keeping the country stories intact

The [two household examples](data/agriculture/land/examples.csv) deliberately leave `field_id` blank.

- **Osnor.** Orra and Aurin Salvane's household `HH-0000002` lives at door `D-0325-08725`. Their bean and seasonal vegetable business `B-002` has premises `PR-002` at `D-0325-08728`. The 270 m² farm base is a premises lot. The country story identifies the hillside crop plot only in words. Neither door supplies that field boundary.
- **Pyr Village.** Household `HH-0000003` has a kitchen garden and rainwater tank. Its home address supplies no evidence of commercial farming, garden size or a crop polygon.

Orvan's separate garden exercise uses `EX-A`, `EX-B` and `EX-C` to distinguish cultivated, fallow and missing seasonal records. Those identifiers have no spatial join to the Marindi fields.
