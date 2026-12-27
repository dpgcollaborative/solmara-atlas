# Homes, parcels and addresses

Use `residential_points` in the national GeoPackage to estimate how many people live near a service or in an affected area. Sum `residents` or `households`. **A sample weight describes a neighbourhood. It does not say how many people live under one roof.** The 1 January 2026 scenario has 1,318,200 residents and 313,233 households in 415 places. All counts reconcile to the [gazetteer](data/administrative/solmara-gazetteer.csv) and [districts](data/country/districts.csv).

For example, this query counts the residents represented more than a kilometre in a straight line from their own settlement centre. Run it in the national package.

```sql
SELECT district_code,
       SUM(residents) AS population,
       SUM(CASE WHEN anchor_m > 1000 THEN residents ELSE 0 END) AS beyond_1km
FROM residential_points
GROUP BY district_code
ORDER BY district_code;
```

In this build, the resident-weighted median distance is 521 m and the 95th percentile is 3.15 km. This helps estimate how much a trip starting at the settlement centre could miss. A river, a cliff or a nearer entrance can change the walk. The 16,326 origins carry integer weights ranging from one to 113 households. Zooming in cannot recover individual positions from those weights. Be particularly cautious with small hazard polygons or a hamlet represented by a single point.

## Follow an address

These layers use WGS 84 / UTM zone 44S (EPSG:32744). Join by text keys. The service and travel layers retain the original meeting points. An illustrated door can be up to 58 m away from the point used to estimate travel.

| Layer | Rows | Join and interpretation |
|---|---:|---|
| `parcels` | 17,614 | One modelled lot per building plus 844 valley fields. The fields repeat `farm_plots.area_id` as `id`, including `NAGDI-PARCEL-000006`. Count a field in one layer only. No land title or household ownership is implied. |
| `buildings` | 16,770 | `parcel_id` joins to the lot. `area_m2` measures the footprint. `source` distinguishes the original roof polygons, the market, sample buildings and infill for stories and services. |
| `addresses` | 16,772 | `building_id` joins each access point to its footprint. The 70 mapped sites retain their `site_id`. Use `id` to select a single entrance. |
| `premises_links` | 17 | `id` matches [premises](data/country/premises.csv). Keep `unit` when joining `address_id`. Several operations can share a building. |
| `household_links` | 9 | `id` matches [households](data/country/households.csv). Follow `address_id` to the entrance and `origin_id` to the residential point. |
| `residential_points` | 16,326 | `place_id`, `commune_code` and `district_code` identify the population control totals. `address_id` leads to a representative building. The nine `story` points are included once each. |
| `market_perimeter` | 1 | Detail for drawing the market square. Keep this line out of journey calculations. |

For Marindi, filter `addresses` to `site_id = 'MK-001'`. The four premises at 1 Market Square share the south entrance. Elvessa's business uses Stall 12. The household lives elsewhere. At the same building, `AT-002` is the ATM Mira visits in event `E-020`. Its separate `atm` access point faces the original travel stop from the east wall and remains accessible after closing.

Carrowen Harbour Primary (`SC-006`) has two access points for one service site. Use `access_point = 'main'` for classes or `'shelter'` for families arriving during a cyclone alert. The separate entrance is in the [service directory](data/country/services.csv). Its position halfway around the perimeter from the school door is illustrative. Count distinct site IDs for services and join premises by `address_id` to avoid counting both entrances.

An address with `basis = 'premises'` uses the authored wording. Premises without a site get an illustrative location only. The farm base near the Osnor household has no link to a registered field. At 6 Orchard Lane, the authored home and `PR-007` share a door. Number 4 for the neighbouring family is a model assumption (`basis = 'modelled'`). Neither the house geometry nor the declaration scenario changes any register.

Elsewhere, `basis = 'sector'` gives a local locator such as “3 Sector 02-04, Marindi”. Sectors run south and east in 250 m steps from the northwest corner of the settlement bounds. Keep the place key, number and sector together. There is no invented street or postcode. The separation of number, street, locality and unit follows the [UPU explanation of address components](https://www.upu.int/en/Postal-Solutions/Programmes-Services/Addressing-Solutions?cid=130&csid=20). Solmara has no certified postal template. Use `id` for joins within a release. Generated IDs use the place and rounded building centre, so a moved building can have a new key.

## How the sample is built

The [European Commission's population grid](https://ghsl.jrc.ec.europa.eu/documents/GHSL_data_access.pdf#page=9) illustrates distributing administrative population counts using the built environment. Solmara uses its own fictional residential polygons. The 7,032 existing roof polygons include housing in just 14 places, so weighting every roof equally across the country would concentrate the population in the most detailed drawings.

1. Keep the exact roof polygons, assign nearby compatible buildings to mapped sites and story households, and fit additional buildings where needed. Keep the original [field polygons](data/country/farmland.geojson). The narrow yard in Rudyr leaves the fixed locality point and its footpath clear.
2. Sample gaps using staggered rows aligned to the settlement footprint. Target roughly one candidate for every 25 households, with closer sampling in small hamlets. Urban lots are generally 17 × 21 m and rural lots 26 × 30 m. Avoid parks, roads, walking approaches, modelled tracks, water and the scaled riverbanks. New lots and weighted origins must also have dry terrain within the 25% grade limit, about 14°, on the 100 m model. This coarse screen cannot establish foundation safety. Seventeen existing housing footprints remain visible without weights where their representative point falls outside eligible space.
3. Reserve the nine households and their 24 residents. Within each place, split the remaining eligible land by nearest sample point using Voronoi polygons. Round only the calculation points to a millimetre for stable geometry. The resulting `weight_m2` measures represented land area. The story points have zero area weight and their authored counts.
4. Allocate the remaining households by area using largest remainders with a floor of one per sample, then allocate residents in proportion to households. No weight crosses a settlement boundary. The model assumes uniform density on eligible residential land within a place. It has no building heights, occupancy survey or inventory of every dwelling.

All parcels are disjoint and stay on land, clear of mapped channels and lakes. The regional lines converge at the market. At building scale the Marindi tour takes traffic around the 26 × 36 m hall. This is the one documented overlap with generalised roads. Nine modelled footpath links cross 78 illustrative farm strips. These are assumed field tracks. They avoid the registered parcel and every building lot.

## Reproduce

Use the [national build environment](NATIONAL.md#rebuild) with Shapely 2.1 or later and GEOS 3.12 or later for ordered Voronoi cells. The national build supplies the matching terrain and transport products. For an independent check, use a fresh directory.

```sh
python3 -B scripts/national_homes.py output --terrain grids --transport transport.gpkg
python3 -B tests/national_homes.py output --terrain grids --transport transport.gpkg
```

The build produces `homes.gpkg` and `homes.json`. Both commands also work without the two options for a comparison against the parent Atlas alone. That comparison omits the fine terrain and added tracks, so the counts above apply only when both screens in `homes.json` are true.
