# P2 population and service planning

**Use the same area and edition for both sides of a coverage rate.** In Navaro commune (`XS-040204`), 19,329 of 19,884 children under five have a registered birth in the [published figures](data/country/registration-coverage.csv). That gives **97.2%**. Pairing the same registrations with [P1](POPULATION.md) would give 101% because P1 allocated 19,143 children under five to this commune. Navaro city and Navaro district have different boundaries and counts.

P2 represents the same 1,318,200 fictional residents on 1 January 2026. It retains all 313,233 household identifiers, 251,817 occupied doors, 415 settlement totals and 24 named residents in their [G2 homes](REFERENCE.md). The baseline excludes subsequent births. The national distribution still has 425,397 children under 18 and 91,283 people aged 65 or above. The [area comparison](data/reconciled/population/discrepancies.csv) shows how the local allocation changed.

## Choosing a table

| Question | File in the [P2 directory](data/reconciled/population/) | How to count |
| --- | --- | --- |
| What did the country publish? | [Area counts](data/reconciled/population/area_age_sex.csv) | Choose one `admLevel`. Each `areaCode` has 17 bands for each of the two published sex categories. |
| How many people of a particular age live here? | [Single ages](data/reconciled/population/ages.csv) and [settlements](data/reconciled/population/places.csv) | Join on `place_id`. Age 100 includes older residents. The local single-year and sex splits are simulated. |
| What share of children have registered births? | [Areas and services](data/reconciled/population/area_services.csv) | Filter one `level`. Divide `under5_registered` by `age0_4`. For births registered within one year use `registered_by_one` over `births`. These measure different cohorts. |
| Where does the story household live? | [People and homes](data/reconciled/population/people.sqlite) | Join `members.household_id` to `households.household_id`, then `door_id` to `doors`. Only `story_id` joins an authored person. |
| How many school places could be needed? | [Demand by settlement](data/reconciled/population/schools/places.csv) and [school scenarios](data/reconciled/population/schools/summary.json) | Age groups are potential demand. The scenarios compare placements and assumed places per school. |
| What changes if a ferry visit is cancelled? | [Visits](data/reconciled/population/operations/calendar.csv) and [national comparisons](data/reconciled/population/operations/totals.csv) | Select one plan, reach and cancellation pair. A circuit can cover several communities. |

## Allocating ages

1. Check the G2 and P1 input digests, then match every household, dwelling, door and building. Reserve the household slots and completed ages of the [named residents](data/country/people.csv).
2. In each [published age band](data/country/population-by-age.csv), subtract the reserved residents from the local band counts and national single-year counts. Allocate each remaining single year across communes in proportion to their remaining capacity, rounding by largest remainder. Start with the smallest cohorts. Ties follow age or commune code order.
3. Apply the [P1 household model](scripts/population_ages.py) separately inside each commune, using the edition, seed 2026 and commune code. A household with children includes an adult at least 16 years older than its oldest child. This assumption omits some possible household arrangements. The anonymous member numbers remain slots in one allocation. Comparing the same slot across editions cannot reveal a person's history.
4. For each commune and age band, split settlement counts by single year using the published sex proportions. A seeded starting remainder carries the rounding difference to the next cell. Only aggregate tables contain these splits. Neither vaccination, birth registration, eligibility nor an individual's sex can be inferred from the household table.
5. Sum back from settlements. All 2,822 area, band and sex counts match the published table. All 101 national single-year counts match P1. Check each area against [the 2026 annual row](data/country/population-by-year.csv) and its under-five denominator. Of 1,411 area and age-band totals across four overlapping levels, 1,369 differ from P1. The differences describe a reallocation on the same date.

## What changes for planning

The same national participation assumptions give 138,815 potential primary pupils and 113,779 secondary pupils. The [district quotas](data/country/districts.csv) remain 620 primary and 242 secondary offerings. Nine named schools supply ten offerings, including primary and lower secondary at Pyr Island School. Other placements are hypothetical. A settlement with an offering has unknown local travel time. The [regional comparison](data/reconciled/population/schools/access.csv) uses walking times between settlement centres and excludes ferry legs.

In rain, the district layout places a primary option in the home settlement of 133,186 potential pupils, compared with 127,167 under the national load assumption. Under the 60-minute regional limit and baseline capacities, the district layout fits 121,632 pupils and the national layout fits 124,002. Raising capacities by 20% changes the figures to 129,919 and 127,611. Fit counts possible matches to capacity. The [school methods](POPULATION-SCHOOLS.md) describe the shared model and give P1 results separately.

The visiting plans take their case counts from [P2 civil registration](data/reconciled/population/registration/queue.csv). If 50% of the missed births can be reached and the February and November ferry visits are cancelled, the quarterly model completes 312 additional registrations by age one. Rebooking raises that to 329 across all circuits. The separate [programme amounts](data/reconciled/population/operations/payments.csv) hold caseloads constant. They assign no household a benefit.

## Verify a built edition

Run from the Atlas root. The first suite checks all population keys and margins. The second checks the service calculations, all school alternatives and the 128 visiting comparisons.

```sh
mise exec -- uv run --no-project python -B tests/reconcile_population.py data/country data/reconciled/population
mise exec -- uv run --no-project python -B tests/reconcile_population_services.py data/reconciled/population
```

For a new stage, [the population builder](scripts/reconcile_population.py) takes four paths in order, for country tables, G2, P1 and an empty output directory. It copies the P1 door table to preserve the geographic joins. The complete edition updates the hospital routes separately. Use the full edition with its access summary for travel queries. Run [civil registration](scripts/reconcile_civil.py) before [school and visiting plans](scripts/reconcile_population_services.py) on the same four paths. Neither service stage rewrites the core population tables.
