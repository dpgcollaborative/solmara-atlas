# Which office, health centre or school?

These planning exercises use Solmara's 415 settlements on G2 and the P2 population at 1 January 2026. All three keep the published locations, catchments and school inventories intact. Start with `assignment/summary.json` in the baseline options package. It records both source seals and the national totals. The CSVs let you check who gains and which constraint changed.

## Civil registration

**Check who can accept the case before using journey time to choose a counter.** In rain, 73 settlements with 2,112 estimated births have a nearest permanent counter outside their district. Compare three hypothetical rules for 23,728 annual births.

| Assumed eligible counters | Within 60 minutes | Beyond 60 minutes | No eligible counter | Births routed to Mero Quay |
|---|---:|---:|---:|---:|
| All 22, nearest by travel time | 17,303 | 6,425 | 0 | 1,048 |
| Home district only | 17,115 | 6,198 | 415 | 1,117 |
| Home district plus a Ketterin exception | 17,115 | 6,613 | 0 | 1,532 |

Ketterin (XS-0101) has no permanent counter. In the last row, its 13 settlements may use PS-003 in Mero Quay. This gives every origin a destination in ordinary rain, with 415 extra cases for that office compared with the home rule. Check staffing, transfer of records and responsibility for follow-up before considering that exception. With 15 minutes added at centres lacking a mapped entrance, the corresponding hour counts are 16,816, 16,667 and 16,667.

* `acceptance.csv` separates the home district, office district, assumed permission, partner exception and availability of illustrative hours. Legal effective dates are blank. None of these rules establishes authority to accept a filing.
* `offices.csv` selects the fastest reachable eligible counter from each settlement stop. A backup must be in a different settlement. `unmatched` means the rule allows no office. `unreachable` means an office qualifies but the route fails. `counter_load.csv` puts all estimated births from each reachable origin at its first choice. These counts omit outreach, repeat visits, queues and staffing limits. Hours do not constrain the search.
* `official` uses published G2 stops. `plus15` reranks after the proxy allowance. Dry and rainy runs use the mixed network. `no_ferry` uses rainy costs and removes both ferries. That strands 408 estimated births under each rule.
* `seats.csv` measures travel to the administrative seat itself. It makes no assumption about services there. With both ferries suspended, 18,594 residents lose their district-seat connection and none lose their commune-seat connection. All 18,594 already took over an hour to reach the district seat. Counting only short trips hides this loss.

## First contact at Salvet Quay

In rain, published first-contact assignments place 80,648 residents more than an hour from their assigned stop. For 5,822 residents in three places, a different facility of the same kind in the home commune fits inside an hour even with 15 extra minutes at alternative centre proxies. `health.csv` records this screen for every allocation, including common services. The screen does not reserve space. The reported assigned trip stays fixed while screening alternatives.

**Test an equal exchange just for antenatal care, immunisation and outpatient visits.** The two centres have different referral destinations and only HF-009 lists stabilisation. Keep clinical review and continuity exceptions separate.

| Residence | HF-058 Lantern Street before → after | HF-009 Salvet Quay before → after |
|---|---:|---:|
| Sereta | 2,390 → 0 | 0 → 2,390 |
| Salvet Quay, two centres only | 6,071 → 8,461 | 6,776 → 4,386 |
| Total assigned | 8,461 → 8,461 | 6,776 → 6,776 |

`exchange.csv` holds the four cells. Other allocations stay fixed. Equal assigned populations may still generate different workloads. `exchange_stops.csv` shows the rainy trip from Sereta falling from 65.88 to 52.81 minutes. For the reverse movement from Salvet Quay it falls from 18.26 to zero regional minutes. HF-058 uses the town centre as a proxy. The journey from there to the actual facility is unknown.

`exchange_doors.csv` starts instead at inhabited G2 entrances with matching P2 resident weights. All 2,390 Sereta residents would be faster in rain. The number inside an hour rises from 72 to 1,191. Adding 15 minutes at HF-058 on either side of the comparison changes the starting count to zero.

Salvet Quay has 27,000 residents. Even with that allowance, 16,189 would be faster at HF-058 in rain. The published totals identify no individual assignments. The overlap between the faster group and the 6,776 assigned to HF-009 could be anywhere from zero to 6,776. The bounds are the sum of both counts less the population, floored at zero, and the smaller count.

`exchange_example.csv` gives one **hypothetical** allocation consistent with the totals. Within each place, rank whole occupied entrances by their smaller rainy saving across the two proxy assumptions, rounded to six decimals, then by door ID. Take positive savings only and skip an entrance if its residents would exceed the remaining target. Both sides reach exactly 2,390. Reuse those same groups in dry weather. With the allowance, every selected Salvet Quay resident then loses about 2.83 minutes. Check the last leg and actual catchments before treating a rainy advantage as a year-round gain.

## Primary school layout

Each layout keeps all named offerings and the same district quotas, totalling 620 offerings. Demand stays at 138,815. Integer maximum flow assigns up to each settlement's demand to reachable seats, sharing each destination's capacity across competing origins. The model uses regional walks, excludes ferries and counts travel inside one settlement as zero. It omits school gates, classroom differences, staffing and household preferences.

For rainy walks of at most 60 minutes, allowing district crossings, the preferred layout switches twice.

| Seats per offering | More pupils accommodated |
|---|---|
| 179 to 200 | District-load placement (`planned`) |
| 201 to 249 | National-load placement (`national_load`) |
| 250 to 269 | District-load placement |

At 224 seats, national capacity exceeds projected demand by 65. Yet the national-load layout fits 124,002 pupils and the district-load layout fits 121,632. Even the better layout leaves 14,813 outside the rule.

`school_fit.csv` covers every integer size from 179 to 269, both seasons, 30, 45 and 60 minute limits, with or without district crossings. Positive differences favour national-load placement. `school_ranges.csv` groups consecutive wins or ties. `school_regret.csv` gives the largest number of pupils each layout forgoes relative to the better layout at the same size, for each set of travel rules.

Across all 1,092 comparisons, choosing national-load limits the worst shortfall to 2,308, against 2,370 for district-load. That 62-pupil margin depends on the objective. For rainy trips capped at 45 minutes the district layout has the lower worst shortfall, 1,936 against 2,221. Set the journey limit first. These comparisons maximise total fit and give no guarantee of district equity or actual admission.

## Reproduce

Use the Atlas GIS Python environment with GDAL, NumPy and SciPy. Provide an unsealed output folder without an existing `assignment` directory.

```sh
python -B scripts/baseline_assignment.py data OUTPUT_FOLDER
python -B tests/baseline_assignment.py
```

The builder verifies the P2 and G2 manifests and each consumed input. It checks all 36 published primary fit controls before reporting the sweep. The tests also compare every unrestricted counter destination and time with the P2 routes.
