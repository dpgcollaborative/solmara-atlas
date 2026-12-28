# When does the journey to hospital change?

In Solmara, **Orivale is the first place to check if the question is how much hospital workload the network can support**. Eastmere matters most if the question is how many people live within an hour of any hospital. Both findings depend on assumptions about getting a vehicle and completing the last part of the trip.

These fictional exercises use the same 1,318,200 residents, G2 roads and P2 hospital register. The rainy-day calculation starts at occupied entrances. The storm calculation starts at public settlement stops and suspends the ferries. Read the two separately.

## Rainy days with ferries operating

The [ordinary rainy comparison](CAPACITY-RECONCILED.md) assumes a vehicle is available on every road where driving is possible. Five hospitals have dedicated stops. Travel to the other nine ends at eight settlement stops. Navaro Harbour Hospital and Navaro Mother and Child Hospital share a stop and retain separate bed counts.

| Added time to get a vehicle | Added time at a settlement proxy | Residents within 60 minutes | Maximum annual resident equivalents |
| ---: | ---: | ---: | ---: |
| 0 min | 0 min | 845,416 | 454,790 |
| 5 min | 0 min | 792,487 | 454,790 |
| 0 min | 15 min | 773,729 | 454,790 |
| 15 min | 0 min | 693,711 | 454,790 |
| 15 min | 15 min | 611,039 | 444,691 |

For each of 251,817 occupied entrances, keep the local walk and try both directions along the public edge. For each hospital compare the fastest mixed trip plus one pickup delay with the fastest trip using walking and optional passenger ferries. Keep the existing ferry waits. Add the final delay only at a proxy. Reconsider all available destinations before counting anyone. This allows someone to walk instead of waiting for a vehicle, and charges at most one pickup even after a transfer.

The two 15-minute delays together put **234,377 fewer residents** within an hour. The workload limit falls by **10,099 resident equivalents**. To distinguish these effects, the exercise uses the 890 registered hospital beds and the [same illustrative workload assumptions](CAPACITY-RECONCILED.md) of 511 annual resident equivalents per bed. An integer maximum flow assigns residents to any reachable hospital within 60 minutes, up to each site's allowance. These figures cannot predict individual use, staffing, clinical need or the effect of an intervention. The hour is a comparison threshold.

### Which endpoint matters?

Keep the 15-minute pickup and remove the final 15 minutes at one proxy at a time. Leave all other proxy delays in place. Each row starts from the same two-delay case. The gains overlap.

| Settlement stop | Hospital IDs | Additional residents within an hour | Additional resident equivalents allocated |
| --- | --- | ---: | ---: |
| Orivale | HF-143 | 13,159 | 10,099 |
| Eastmere | HF-187 | 20,309 | 0 |
| Vestrel | HF-240 | 18,524 | 0 |
| Salvet Quay | HF-056 | 11,389 | 0 |
| Vellano | HF-188 | 9,593 | 0 |
| Lydessa | HF-124 | 4,699 | 0 |
| Navaro | HF-213 and HF-214 | 4,010 | 0 |
| Varen | HF-073 | 2,986 | 0 |

Orivale's 45 beds correspond to an allowance of 22,995. With both delays only 12,896 residents can reach that hospital within an hour. Removing its final delay raises that pool to 26,055. Eastmere already has 66,067 possible residents for its 35,770 allowance. Measuring actual entrances and local journeys would help establish whether the assumed delays are plausible.

## Storms with both ferries suspended

The [C3 storm scenarios](CLIMATE.md) test 24-hour rainfall totals of 130 mm and increases of 7%, 14% and 28%. An inspection pause closes a crossing node and all movements through it. The combined rule pauses a crossing when the low stage exceeds bank height on both soils. The expanded rule uses soil C alone. The tests vary the minimum channel slope between 0.0009, 0.000975, 0.001 and 0.0011. All other section and runoff inputs stay fixed. These are inspection decisions in a simulation. There is no estimate of damage probability.

At the **Island Road bridge near Brenna** (`TC-TN-9080301_-42919699`), the +14% case on soil B has a modelled low stage about 1.995 m against a 2.010 m bank. The modelled decision changes near a slope of 0.000977. Lowering the floor from 0.001 to 0.000975 pauses this one additional crossing under the combined rule. These decimals describe a calculation and do not imply survey accuracy.

| Rain, inspection rule and slope floor | Residents without a route to the five dedicated stops | Without a route to any of 14 hospitals | Without a route if Eastmere Hospital is unavailable |
| --- | ---: | ---: | ---: |
| 130 mm, combined, 0.001 | 22,598 | 22,598 | 22,598 |
| +14%, combined, 0.001 | 89,064 | 89,064 | 89,064 |
| +14%, combined, 0.000975 | 226,925 | 89,064 | 89,064 |
| +28%, expanded, 0.001 | 614,907 | 260,509 | 377,859 |

**Brenna changes which hospitals Eastmere can reach.** In the +14% combined case, pausing the bridge leaves 26 settlements and 137,861 residents in a connected area with none of the five dedicated hospital stops. The full register includes both Eastmere and Vellano in that area. The Eastmere settlement stop is its own hospital proxy, so zero regional minutes leaves the local approach unresolved. If Eastmere Hospital is unavailable, the trip to the Vellano proxy takes about 56 minutes. In the +28% expanded case, that alternative disappears and losing Eastmere leaves another 117,350 people without a hospital route.

This table counts any route, regardless of duration or workload. All included hospitals are assumed operational. The calculation does not test the journey from each dwelling or apply the ordinary rainy-day delays.

## Explore or reproduce

Open the [summary](data/baseline-options/hospital/summary.json) for the exact parent digests, roster IDs and assumptions. Use `scenario` as the join key across tables within each exercise. `five` keeps the five dedicated service stops, `all` uses all 14 registered hospitals, and `no_eastmere` removes only HF-187. No site moves.

- [Rainy access](data/baseline-options/hospital/access.csv) and [settlements](data/baseline-options/hospital/access_places.csv) contain 13 cases and their counts at all 415 places. [Endpoint comparisons](data/baseline-options/hospital/proxies.csv) report gains against both delays. [Choices](data/baseline-options/hospital/choices.csv) groups eligible residents by the set of hospitals they can reach. Each resident counts once per case.
- [Storm scenarios](data/baseline-options/hospital/storms.csv) lists 96 combinations. [Settlement trips](data/baseline-options/hospital/storm_places.csv) has blank minutes where there is no route. Join [connected areas](data/baseline-options/hospital/components.csv) by scenario and component. Each area uses its first settlement ID in sorted order. [Thresholds](data/baseline-options/hospital/thresholds.csv) has 1,368 crossing and soil records. Flag suffixes give the slope floor in millionths. A flag of one means the low stage exceeds the bank.

From the atlas root, use the [QGIS Python environment](NATIONAL.md) with NumPy and SciPy. Set `OUT` to an unsealed folder without a `hospital/` child. The builder writes only that child. The test can also run without an argument to build in temporary storage. It checks the original C3 journeys, P2 reach controls, connected areas and the maximum allocation against all subsets of the available hospitals.

```sh
uv run --no-project "$QGIS_PYTHON" -B scripts/baseline_hospital.py "$OUT"
uv run --no-project "$QGIS_PYTHON" -B tests/baseline_hospital.py "$OUT"
```
