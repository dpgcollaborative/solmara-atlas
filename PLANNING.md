# Where might the other nine hospitals be?

Solmara's [district inventory](data/country/districts.csv) counts 14 hospitals. Five have [named locations](data/country/services.csv). The other nine have district counts only. **Both allocations below are hypothetical.** The exercise asks how much the missing locations could change a map of access. It leaves the five existing addresses, service directory and national GeoPackage unchanged.

## Compare two choices

Each row uses the same population of 1,318,200 across 415 place centres. The times are resident-weighted, one-way minutes to the nearest hospital. These trips allow walking, vehicles and passenger ferries, including waits.

| Hospital locations | Dry mean | Rainy mean | Within 60 min, dry | Within 60 min, rainy |
|---|---:|---:|---:|---:|
| Five named only | 57.14 | 112.68 | 909,564 | 727,433 |
| Minimise mean time across both seasons | 33.66 | 53.00 | 1,129,513 | 979,428 |
| Maximise coverage within an hour across both seasons | 34.56 | 54.12 | 1,137,119 | 985,636 |

The coverage plan brings a net 7,606 more residents within an hour in dry weather and 6,208 more in rainy weather compared with the minimum-time plan. The mean trip takes about a minute longer. In the rains, **11,595 gain and 5,387 lose** one-hour access when switching between those plans. Osnor falls from 72 to 55 minutes, while Kerur rises from 44 to just over 60. The calculation uses unrounded minutes.

Neither plan improves the rainy trip from Orvan or Pyr Village. Without ferries, 18,594 residents in 12 places have no route under any allocation. Nor Village illustrates the distinction. A hypothetical hospital at Salvet Quay cuts the dry trip from 96 to 50 minutes, but that trip depends on a sailing.

## Which centres change?

Each scenario fills the same seven district gaps. Districts with no gap keep their existing count. Residents can cross district boundaries for care.

| District | Named / total | Eligible centres | Minimum time additions | One-hour coverage additions |
|---|---:|---:|---|---|
| Salvet | 0 / 1 | 4 | Salvet Quay | Salvet Quay |
| Marindi | 1 / 2 | 7 | Davesa | Davesa |
| Lydessa | 0 / 1 | 2 | Lydessa | Lydessa |
| Orivale | 0 / 1 | 4 | Orivale | Sarga |
| Eastmere | 0 / 2 | 6 | Eastmere, Vellano | Vellano, Olvessa |
| Navaro | 1 / 3 | 4 | Torreval, Esmera | Esmera, Pelara |
| Vestrel | 0 / 1 | 4 | Vestrel | Tesaro |

These results depend on four choices.

1. Keep all named hospitals. Consider at most one hospital per additional settlement. Require a main or local road at the centre with vehicle access in both seasons, plus grid power and piped water in the supply model. These conditions narrow the search to 31 centres. They say nothing about spare utility capacity or suitable land.
2. Start every resident at their place centre and give dry and rainy travel equal weight. Use the [national mixed mode](TRANSPORT.md), including slower rainy travel and walking on footpaths. Vehicles are available wherever the model allows them. Existing sites use their addresses. A hypothetical hospital is exactly at its centre, giving residents there a zero-minute trip. This favours hypothetical sites and omits the journey from [home](HOMES.md).
3. Compare every feasible national combination, 80,640 in this edition. For each place and season, take the shortest time to any open site. The first plan minimises the sum of those minutes weighted by population. The second maximises the population within 60 minutes inclusive, summed across the two seasons. Each objective breaks ties in the other, followed by district and settlement ID order. A person counted in both seasons is still one resident.
4. Treat an hour as a comparison threshold. The model assumes every hospital can serve every arrival. It does not estimate demand, staffing, clinical capability, queues, transport affordability, construction costs or emergency response. The five-site baseline measures the effect of using only the mapped directory. The differences cannot establish benefits from building new hospitals.

## Inspect and reproduce

Use a working directory containing a copy of `national.gpkg`. From the repository root, run with QGIS Python, GDAL, NumPy, NetworkX, pyproj and SciPy with `milp` support. The first command writes or refreshes only the two planning files there.

```sh
python -B scripts/national_planning.py DIRECTORY
python -B tests/national_planning.py DIRECTORY
```

Open `planning.geojson` in a GIS. It contains all eligible centres in WGS 84. Filter on the Boolean `min_time` or `max_60` field to see the nine choices for a plan. Join `place_id` to `places.place_id`. Each point is labelled hypothetical. No point represents a surveyed hospital entrance.

In `planning.json`, `districts` reconciles all 12 districts and lists the eligible and chosen IDs. Read `summary` for national totals or `places` for individual results. For example, `places["ST-0325"]["max_60"]["rainy_mixed"]` gives Osnor's minutes and destination. Compare `named`, `min_time` and `max_60` for the same run. Named destinations join to `services.id`, hypothetical ones to `places.place_id`. Both join to `net_stops.id` for route queries.

The `dry_drive` and `rainy_drive` runs hold sites fixed and remove ferries while still allowing walking. Null minutes and destination mean no route. The mean excludes those residents, who appear separately in `unreachable`. A lower mean after removing ferries can therefore reflect missing trips.

The tests reconcile counts and coordinates, reproduce named journeys from `service_access` and check every reported trip. An independent calculation uses NetworkX shortest paths and SciPy mixed-integer optimisation to verify both national objective values.
