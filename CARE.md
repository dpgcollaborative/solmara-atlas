# Who can reach a hospital, and where might capacity run out?

Solmara is fictional. This study uses [national edition 2026.6](NATIONAL.md) and its population of 1,318,200 on 1 January 2026. The hour is a comparison threshold with no clinical meaning. The exercise considers inpatient workload. It cannot tell us which patients will get care.

In rainy weather, **531,007 residents** can reach a named hospital within an hour from home when vehicles are available. The five hospitals have enough capacity in reachable locations for **449,145 resident equivalents** under the assumptions below. Another 81,862 are within reach but outside this workload allowance. Carrowen still has room for 3,090, too far from the remaining demand.

| Hospitals | Travel | Graph centres ≤60 min | AccessMod centres ≤60 min | AccessMod homes ≤60 min | Shortest trips first | Maximum feasible |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Five named | Dry drive | 909,564 | 901,176 | 814,877 | 452,235 | 452,235 |
| Five named | Rainy drive | 727,433 | 645,580 | 531,007 | 449,145 | 449,145 |
| Five named | Dry walk | 422,125 | 422,858 | 322,173 | 322,173 | 322,173 |
| Five named | Rainy walk | 410,275 | 411,701 | 258,198 | 258,198 | 258,198 |
| Five plus nine hypothetical | Dry drive | 1,132,439 | 1,135,254 | 1,093,051 | 682,185 | 682,185 |
| Five plus nine hypothetical | Rainy drive | 985,636 | 982,561 | 852,044 | 630,529 | 679,095 |
| Five plus nine hypothetical | Dry walk | 550,590 | 552,608 | 450,568 | 444,560 | 444,560 |
| Five plus nine hypothetical | Rainy walk | 513,417 | 515,998 | 358,395 | 356,764 | 356,764 |

**Eastmere changes the national comparison.** Its 79,200 residents count together when a journey starts at the centre. The rainy drive to Navaro takes 58.14 minutes on the graph and 60.80 on the grid. Across all 403 connected centres the median absolute difference is 4.46 minutes. With a 65-minute threshold the national totals reverse order, with 778,394 residents on the graph and 782,968 on the grid. From homes in Eastmere only 5,573 fall within 60 minutes on the grid. All eight land-only cases leave 18,594 island residents without a route. All residential points have a usable sample.

**Allocation matters when hospitals overlap.** In the rainy 14-site drive scenario, sending residents with several options to a different hospital within the hour could accommodate up to 48,566 more resident equivalents. Even at that upper bound, 172,949 within reach remain outside capacity. The five-site rainy drive estimate also depends on the workload. It rises to 479,041 at 85 annual admissions per thousand and falls to 347,869 at 130.

## Read the results

Use one layout and one scenario at a time. The five **named** hospitals have mapped addresses. The **max_60** layout keeps those five and adds the [nine hypothetical sites](PLANNING.md) selected for coverage. A candidate sits at its settlement centre, which can favour it over a real address. No hospital, dwelling or place moved.

| File | One row per layout and scenario and… | How to use it |
| --- | --- | --- |
| [Places](data/studies/care/places.csv) | `place_id` | Join to `places`. Compare graph and AccessMod minutes to the nearest hospital **from the centre**. A blank time has a status. The remaining counts start **at homes**. |
| [Hospitals](data/studies/care/hospitals.csv) | `site_id` | Load longitude and latitude as EPSG:4326. Join named sites to `services.id` and hypotheses to `hospital_candidates.id`. Compare nearest demand with assumed capacity and allocated residents. |
| [Catchments](data/studies/care/catchments.csv) | `place_id`, `site_id` | Sum `nearest_residents` for the unconstrained catchment or `nearest_within_hour` for the one-hour catchment, including people beyond capacity. Sum `served` for the allocation after allowing alternative hospitals. All-zero pairs are absent. |
| [Summary](data/studies/care/summary.json) | Whole study | Input file fingerprints, engine and parameters, figures by scenario, and sensitivity to annual admission rates. |

From the 16,326 [weighted residential points](HOMES.md), each resident counts once. **Served** and **unmet** together give `homes_within_hour`. Unmet means unallocated under the shortest-first rule. A different assignment can sometimes serve more people. The other categories are `beyond_hour` for a longer trip, `unreachable` for no land route and `unknown` for no usable cell within 150 m. Someone assigned a second-choice hospital can appear in the nearest catchment of one site and the served count of another. Never add those counts together.

## How travel works

[AccessMod](https://www.who.int/tools/accessmod-geographic-access-to-health-care) supplies the [version 5.9.1 travel module](https://github.com/unige-geohealth/accessmod/tree/5.9.1/docker/alpine_base/modules/r.walk.accessmod). The headless run uses `r.walk.accessmod -st` for speed by transport mode and travel **towards** the hospital. Each of 14 sites has its own travel surface in each of four scenarios. That allows a second choice when the nearest hospital fills. The capacity allocation below is an Atlas calculation. This study does not run the AccessMod graphical interface or its geographic coverage workflow.

- **Travel modes.** Combine `dry` or `rainy` with `walk` or `drive`. Drive allows walking and assumes a vehicle wherever permitted. Both calculations exclude ferries. A single sea-cell speed would omit boarding waits and might let people join mid-crossing. Use the [national router](TRANSPORT.md) for ferry travel.
- **Alignment.** Use the exact 100 m projected grid of `visibility.tif` in UTM 44S. Interpolate elevation bilinearly and use nearest-neighbour land cover and water classes. Sample each origin and hospital at the nearest traversable cell centre within 150 m. The resolution hides short approaches. Two addresses in one cell have a zero-minute trip.
- **Barriers.** Exclude ocean and lakes. Block cells within 75 m of mapped channels in both seasons. That width spans a diagonal step and does not measure stream width. Mapped routes, including bridges, paths and causeways, take precedence. Set exposed shoreline route cells without terrain to sea level. Roads can otherwise disappear beside a river. At this scale adjacent routes can also connect unintentionally, and crossings can be wider than their mapped locations.
- **Speeds.** Derive road, trail and approach speeds from the corresponding network cost, retaining seasonal restrictions. Restore the added paths to 3 km/h dry and 2 km/h rainy before applying the [AccessMod walking slope adjustment](https://github.com/unige-geohealth/accessmod/blob/5.9.1/docker/alpine_base/modules/r.walk.accessmod/accessmod/c/timeCostManager.h). This avoids charging for relief twice. Use the fastest permitted route class in overlapping cells. Vehicles use their assigned speed irrespective of slope.
- **Walking off the network.** In dry and rainy weather respectively, assume 3 and 2 km/h in settlements, 2 and 1.5 on crops, 2.5 and 1.5 on open vegetation, 1.5 and 1 in woods, 1 and 0.75 on bare rock. Use open vegetation where the coarser cover lacks a usable land class. These choices allow shortcuts, including across private fields. Buildings, walls, fences, rights of way, queues, transport costs and the availability of assistance need separate checks.

**Check crossings before using a route.** Giving roads and paths precedence can open unintended river crossings away from bridges. In a separate SciPy sensitivity check, 88 of the 458 undirected grid steps intersecting a mapped channel lay more than 200 m from any mapped crossing. Distance here is the minimum from the straight line between adjacent cell centres to a crossing point. Removing those 88 steps in both directions lowered rainy drive coverage from homes to the five named sites by 8,203 residents, from 531,007 to 522,804. This diagnostic leaves the AccessMod tables unchanged.

## How much workload might the hospitals support?

The [comparisons with other islands](SIMULATIONS.md#why-these-islands) explain how Fiji and Timor-Leste informed Solmara's network of hospitals, centres and posts. Only hospitals enter this calculation. No observed staffing or inpatient inventory exists for Solmara.

[Fiji's 2017 Health Status Report, p. 21](https://www.health.gov.fj/wp-content/uploads/2020/01/Health-Status-Report-2017.pdf#page=21) lists 481 beds at CWM, 182 at Labasa, 75 at Nadi and 50 at Ba Mission. As an illustrative range, allow **480 beds in Navaro, 180 in Marindi, 75 each in Carrowen, Mero Quay and Velcor, and 50 per hypothetical site**. These are assumptions about usable beds, without a staff model. Specialties, occupancy and referral roles vary between hospitals.

Fiji reports 76,169 admissions in its divisional total and a 4.6-day average stay, or about 86 admissions per thousand using the [2017 census](https://www.statsfiji.gov.fj/statistics/social-statistics/population-and-demographic-indicators/). [Mauritius's 2022 public hospital figures](https://health.govmu.org/health/wp-content/uploads/2024/02/Government-Health-Services-Statistics-Report-2022.pdf#page=155) give 166,213 admissions, 70.3% occupancy and 5.7 days per stay. That is about 137 admissions per thousand using the [provisional mid-year population of the main island](https://statsmauritius.govmu.org/Documents/Statistics/ESI/2022/EI1671/Pop_Vital_MidYr22_290822.pdf#page=2). The countries, years, reporting scopes and access to care differ. Observed use cannot measure unmet need in Solmara.

Use **100 annual admissions per thousand residents, five days per stay and 70% occupancy**. One bed then supports 365 × 0.70 ÷ 5 ÷ 0.10 = 511 resident equivalents. The sensitivity runs use 85 and 130 admissions per thousand and round each site's capacity down. The rates span a plausible workload range. They are neither forecasts nor clinical standards.

Offer every eligible home-to-hospital trip in ascending order of unrounded travel time, up to 60 minutes inclusive. Break ties by residential point ID and then hospital ID. Allocate the lesser of the home's remaining resident weight and the hospital's remaining capacity. A home can split across sites. The shortest trips take priority even when that disadvantages remote communities. This rule does not optimise equity or total coverage. The results describe annual resident equivalents, without simulating admissions, concurrent emergencies, clinical triage or referrals.

The CSVs use that shortest-first rule. In the summary, `maximum_served` groups homes with identical sets of reachable sites, then solves an integer maximum flow from those groups to hospitals. Each group can allocate at most its population. Each site can accept at most its capacity. `allocation_gap` is the maximum less the shortest-first count. The upper bound allows longer trips within the hour and ignores patient preferences.

## Reproduce the study

Use Python with GDAL, NumPy, Shapely, pyproj and SciPy as in [the national build](NATIONAL.md#rebuild). The build uses Docker with the [official AccessMod distribution](https://accessmod.atlassian.net/wiki/spaces/EN/pages/4326104). The image is pinned by digest in [the script](scripts/care_access.py). Use a new directory and an existing writable scratch parent. The analysis runs offline once the image is present. It mounts only the temporary working folder.

```sh
python -B scripts/care_access.py NEW_DIRECTORY --scratch WORKSPACE
python -B tests/care_access.py NEW_DIRECTORY
```

The published run used the unmodified [AccessMod 5.9.1 module sources](https://github.com/unige-geohealth/accessmod/tree/5.9.1/docker/alpine_base/modules/r.walk.accessmod) compiled with GCC 14.2 against GRASS GIS 8.4.1 on Debian 13 ARM64. The preparation used Python 3.12, GDAL 3.13, NumPy 2.5.4, SciPy 1.18.1, Shapely 2.2 and pyproj 3.8. The image option accepts an alternative GRASS runtime with the same module on its path. Binary digests can differ between builds.

Run `python -B tests/care_access.py` to check the published files without Docker. The [headless runner](scripts/care_access.grass.py) first checks a 10 m climb over 100 m, a zero-cost destination and an impassable barrier. The tests independently reconstruct eight-neighbour travel times using NumPy and SciPy, check route continuity on the grid, compare the graph with published national tables, and reconcile catchments, hospital limits and resident totals. They check maximum flows by enumerating cuts across all subsets of the hospital sites.
