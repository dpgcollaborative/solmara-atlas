# Decisions under imperfect conditions

[Run six group exercises](data/baseline-options/index.html#demo) · [Explore the national map](data/baseline-options/index.html#storm) · [Read the tables](data/baseline-options/index.html#files)

**2026.8-Q1** runs alternatives on Solmara's 1 January 2026 geography **G2** and population and service directory **P2**. All places, agencies, people and outcomes are fictional. Each exercise keeps its own time horizon and population. No new location, budget, obligation or operating status takes effect in the national baseline.

## Run a short session

Have participants predict the result before selecting **Show the comparison**. Ask who still lacks a service, what they could do next and which fact an agency would need to check. The original issue, a response that helps and a remaining barrier are all useful results.

| Start with | Try | What to watch for |
| --- | --- | --- |
| [A visit before closing](data/baseline-options/index.html#walk) | Tuesday at 11:45, then the wheelchair profile | The stop detour misses a visit. Walking directly to the door works for one profile. Merel still blocks the other. |
| [Rain and referrals](data/baseline-options/index.html#risk) | Extend till hours, then reserve a second stop | Local shortages constrain the gain from staff. A shared outage can prevent both attempts. |
| [Classroom allocation](data/baseline-options/index.html#school) | Rain, one hour, 200 then 224 then 250 seats per offering | The preferred layout switches twice. Even when total seats exceed demand, the journey can rule out a place. |
| [A counter outside the district](data/baseline-options/index.html#register) | Compare a hypothetical partner office with rebooking an outreach visit | An office can accept more filings without shortening the journey. An earlier completion may have happened by age one anyway. |
| [Water above the outlet](data/baseline-options/index.html#water) | Compare assigned tanks with the highest tank on the same source | Homes can lie above both levels. A proposed tank location does not establish a feasible supply pipe. |
| [A bridge under inspection](data/baseline-options/index.html#storm) | Use +14%, both soils, slope 0.001 then 0.000975. Switch from five receiving stops to all 14. | An extra 137,861 residents lose the five-stop connection. With the larger roster, the increase is zero. Site operation matters. |

## Keep the evidence separate

**A route contradiction.** The original R1 national walk can reuse a length of road that the local M2 graph rules out. The [comparison table](data/baseline-options/routes/journeys.csv) preserves all 64 original cases. It reports three rows per case, including unchanged outcomes, and adds a separate 11:45 departure. Exclude `variant=test` for direct comparison with the emergency exercise. Use `option=best` for the reviewed timing, `stop` to require the usual stop and `original` for reproduction. A blank arrival cannot be priced. Of 24 original timed outward journeys, six conflicted with the walking evidence. Two now have detours, four have no through wheelchair trip. Regional accessibility remains unverified on all 20 timed results.

The comparison indexes [source alignments](data/baseline-options/routes/alignments.csv) across all 415 settlements. It matches the direction of each regional walk, checks projected local endpoints to 2 mm on the same alignment, applies the active layout, weather, closures and profile, and reruns the timetable with replacement walking sections. Rides retain their scheduled tracks. The local solver favours the least restrictive path before comparing travel times. The faster of the stop and direct options wins. An unsupported through walk is withheld when a single local repair would skip another settlement's exclusion. The model does not design a new connecting road.

At Fioreta the width fails the wheelchair test. Farther along that trail, 46 links through Merel exceed the grade limit. In Eastmere, four storm exclusions interrupt Island Road. In the 11:45 walking test, the original 15:26:19 arrival is invalid. The stop detour reaches the centre at 15:31:15 including the final walk, 75 seconds too late for a full visit. The direct approach reaches the entrance at 15:25:17. Returns test transport 30 minutes after arrival regardless of opening hours. Do not infer a visit, accessibility certification or a revised K1 price.

The [walk traces](data/baseline-options/routes/walks.json) use EPSG:32744 metres. The browser shows a detail of each revised alignment. `scripts/baseline_access.cjs` exposes `make(absoluteDataDirectory).compare(input)` for the reviewed R1 door-to-entrance inputs. This is a check on timed journeys. It does not discover a trip where R1 had no initial itinerary or certify other combinations.

**A snapshot boundary.** Use [the population study](data/baseline-options/index.html#people) to distinguish a January count from an event history. The supplied annual estimates have 118,640 births in 2011 to 2015. The 2026 opening count is 120,238 residents aged 10 to 14. Even with complete survival, a closed population cannot produce that excess of 1,598. [Cohorts](data/baseline-options/population/cohorts.csv) gives the arithmetic for all 83 administrative aggregates. Do not sum overlapping age groups or levels. The residual is unassigned. Earlier estimates remain statistical illustrations.

- Use the edition, opening date, household ID and member number together. The Python helper `baseline_series.enumerate_rows(data, edition)` streams source keys from a verified population. `require_series(token, edition)` rejects foreign snapshot keys. Neither function supplies continuing identities.
- P1 and P2 match on 1,318,200 slot numbers but disagree on 556,236 adult classifications. Those differences are recalibrations. Only the [24 story records](data/baseline-options/population/stories.csv) have an explicit crosswalk.
- [Replay QUAY-01](data/baseline-options/population/replay.json) is a separate eleven-person example. It assigns local person keys at opening. Compare the same effective date, 16 February, as known on 16 and 25 February. The corrected move changes which unit was vacant. A household split, delayed birth record and death follow. `baseline_series.state(opening, events, valid, recorded)` ignores repeated identical observations and rejects conflicting duplicates. It is scoped to these two units. Never carry the [alternative household composition](data/baseline-options/population/alternative.csv) into the replay.
- Different geographic patterns can reproduce every commune control. [Outreach scenarios](OUTREACH-SCENARIOS.md) preserve those controls while testing the distribution of missing registrations. Areas sharing assumptions about livelihoods, household size and access do not independently confirm each other.

**Separate sensitivity studies.** [Hospitals](HOSPITAL-SCENARIOS.md) distinguishes a road pickup, a final approach and workload. [Assignments](ASSIGNMENT-SCENARIOS.md) includes filing rules, a health-centre exchange and school choices. [Water supply](WATER-SCENARIOS.md) tests gravity bounds and possible sites. [Settled valleys](DRAINAGE-SCENARIOS.md) reruns drainage at 400 and 100 metres. Keep G2 for actual journey examples. The alternative linework needs joint inspection of crossings and homes. [Shared risks](STRESS-SCENARIOS.md) covers the payment queue, radio dependency, clinic costs and simultaneous seasonal demand. None of these comparisons establishes real event probabilities.

## Reproduce

From the Atlas source tree, use its QGIS Python environment with GDAL, SciPy, NumPy and Shapely, plus Node through mise. Choose a new output directory. The builder checks the selected editions and parent manifests before generating the studies, maps and checksums. The standalone HTML needs no network. Keep the adjacent files to use the table links.

```sh
mise exec -- uv run --no-project "$QGIS_PYTHON" -B scripts/baseline_options.py build "$OUT"
mise exec -- uv run --no-project "$QGIS_PYTHON" -B scripts/baseline_options.py verify "$OUT"
mise exec -- uv run --no-project "$QGIS_PYTHON" -B tests/baseline_options.py "$OUT"
mise exec -- node --test tests/baseline_access.cjs
mise exec -- node tests/baseline_options.mjs "$OUT/index.html"
```

The browser test uses Playwright or a local Playwright module selected by `SOLMARA_PLAYWRIGHT`. The table bundle includes the catalogue and its source checksums in `options.json`. Its manifest covers its own files. Confirm the manifest digest separately when receiving a copy.
