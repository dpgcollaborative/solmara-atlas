# Hospital travel and workload in Solmara

In the rainy scenario, **845,416 residents can reach a hospital within an hour**. The 14 hospitals have 890 beds in Solmara’s fictional register. At the assumed annual workload, those beds can support the equivalent of **454,790 residents**. A further 390,626 residents live within the hour but fall outside this allowance. The exercise cannot predict who will receive care. The hour is a comparison threshold with no clinical meaning.

## What changes when the last part of a trip is uncertain?

The [G2 network](REFERENCE.md) has a dedicated service stop for five hospitals. The other nine use eight settlement centres as proxies. Navaro Harbour Hospital and Navaro Mother and Child Hospital share the same travel endpoint. Each keeps its own beds. The `official` case uses these stops directly. The `plus15` case adds 15 minutes only to journeys that end at a proxy, then compares all destinations again.

| Season | Extra time at a proxy | Residents within 60 minutes | Allocated equivalents | In reach but unallocated |
| --- | ---: | ---: | ---: | ---: |
| Dry | 0 min | 1,058,380 | 454,790 | 603,590 |
| Dry | 15 min | 1,001,034 | 454,790 | 546,244 |
| Rainy | 0 min | 845,416 | 454,790 | 390,626 |
| Rainy | 15 min | 773,729 | 454,790 | 318,939 |

In rain, the extra time puts **71,687 more people outside the hour**. That explains why the final column shrinks. Capacity stays fixed. Giving shorter trips priority changes the allocation in 24 settlements. Marindi falls from 48,784 to 47,291 resident equivalents, while Varen rises from 12,797 to 14,893. All residents of both settlements remain within reach. The order in which trips compete for capacity changes.

## How the exercise works

The G2 calculation starts at 251,817 occupied A4 entrances, representing all 1,318,200 residents. It combines the local approach with mixed travel on the seasonal network, including ferry waits. It searches separately for each of 13 stops to retain alternatives when the nearest hospital fills. All four national reach results and 1,660 settlement counts match the [P2 directory](data/reconciled/directory/access/national.csv).

The [earlier study](CARE.md) used AccessMod land travel surfaces, a different residential sample, five named sites and a separate hypothetical expansion. This exercise reuses its workload assumptions and allocation methods with the [published hospital roster](data/health/facilities.csv) and [bed counts](data/health/infrastructure.csv). The two studies cannot measure the effect of adding hospitals in isolation.

- Assume 100 annual admissions per thousand residents, five days per stay and 70% occupancy. One bed supports 365 × 0.70 ÷ 5 ÷ 0.10 = 511 resident equivalents. Only hospital beds enter the calculation. Staff, specialities, referrals, queues and simultaneous emergencies are outside its scope.
- Offer trips of at most 60 minutes in ascending order of unrounded time. Break ties by door ID and then hospital ID. Split a door’s resident weight between hospitals if needed. This rule can disadvantage remote settlements.
- Group residents with identical reachable hospitals and solve an integer maximum flow. At the baseline workload this upper bound equals the shortest-first total in all four cases. Other allocations can still change which places receive that allowance.
- At 85 annual admissions per thousand, the shortest-first total reaches 535,041 in three cases and 534,020 in rain with the proxy delay. At 130 it falls to 349,832 throughout. Each hospital’s allowance rounds down separately.

## Reuse and check

Filter each table by `season` and `case` before summing. Join [settlements](data/reconciled/capacity/places.csv) on `place_id` and [hospitals](data/reconciled/capacity/hospitals.csv) on `site_id`. In [national.csv](data/reconciled/capacity/national.csv), `within60` counts residents, `served` records the shortest-first allocation, `unmet` is the remainder within reach, and `maximum_served` is the maximum flow. The [choice groups](data/reconciled/capacity/choices.csv) list the IDs of all hospitals within the hour for each group. The [summary](data/reconciled/capacity/summary.json) records the assumptions.

Use the [QGIS Python environment](NATIONAL.md) with NumPy and SciPy. Set `OUT` to a fresh P2 stage after the population and directory builds. The builder creates only `capacity/` and refuses a sealed stage or existing output. The test can also check a delivered package directly. It verifies the upper bound independently across all 16,384 subsets of the 14 hospitals.

```sh
uv run --no-project "$QGIS_PYTHON" -B scripts/reconcile_capacity.py "$OUT"
uv run --no-project "$QGIS_PYTHON" -B tests/reconcile_capacity.py "$OUT"
```
