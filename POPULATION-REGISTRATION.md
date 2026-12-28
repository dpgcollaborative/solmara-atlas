# How often should the civil registration team visit Pyr?

Open the [population map](data/population/Population.html) or the [registration tables](data/population/registration/). In a copied population package, open `Population.html` beside the `registration/` folder. This is a fictional planning exercise on Solmara's 2026.8-G2 geography.

On Pyr, 44 of 225 births in a typical year would miss registration by the first birthday under the baseline assumptions. Suppose the visiting team could reach half of those families. Four visits with six appointments each would cover all 22. Cancel the February and November visits and only 12 finish on time.

**Try reserving a replacement date first.** Rebook each cancelled island visit in the next free month for that circuit. Even if both ferries lose the same two months, the team can preserve 329 additional timely registrations countrywide with at most 60 attempts. That result held for all 15 pairs of wet-season months in the [calendar test](data/population/operations/totals.csv) at 50% reach. It depends on staff and boats being available on replacement dates. The exercise tests combinations and assigns no probability to them.

**Choose monthly island calls when earlier registration matters or rebooking is impractical.** With February and November cancelled, both strategies complete 41 cases on Pyr and Nor. The average child is 4.15 months old at completion with monthly calls, compared with 5.15 under rebooking. Keep quarterly visits elsewhere. Monthly island calls take 72 attempts across the country.

## What changes with more visits?

The baseline already includes ordinary services. Every visit and appointment below is additional. The figures describe a repeating year after queues stabilise. A team starting with an empty queue will see different results. The model assumes equal capacity per visit, even where reaching a village takes longer.

| Extra outreach | Visits attempted | Visits held | Extra registrations by age one | Still missing at age one |
| --- | ---: | ---: | ---: | ---: |
| None | 0 | 0 | 0 | 2,326 |
| Quarterly | 56 | 56 | 329 | 1,997 |
| Quarterly, disrupted | 56 | 52 | 312 | 2,014 |
| Quarterly, disrupted with rebooking | 60 | 56 | 329 | 1,997 |
| Monthly on the two islands, quarterly elsewhere, disrupted | 72 | 68 | 329 | 1,997 |
| Monthly everywhere | 168 | 168 | 858 | 1,468 |
| Monthly everywhere, disrupted | 168 | 164 | 858 | 1,468 |

Moving from quarterly to monthly everywhere buys 529 more timely registrations for 112 more visits in an uninterrupted year. If teams can reach only a quarter of the missed births, the same expansion adds 281 instead, from 297 to 578. Check the ability to contact families before committing staff. Visits measure workload only. Boat costs, staff availability, missed work and other demands on registrars could change the choice.

For the mixed plan, take rows with a ferry ID from `monthly_disrupted` and rows without one from `quarterly_disrupted` in `queue.csv`. Sum the visits and additional registrations once. The circuits have independent capacity.

## Three different counts

| Measure | Denominator | Recorded or projected | Gap |
| --- | ---: | ---: | ---: |
| Registration by age one for one year's live births | 23,728 | 21,402 | 2,326 |
| Children under five with a registered birth on 1 January 2026 | 116,312 | 105,844 | 10,468 |
| Adults with a national ID card on 1 January 2026 | 892,803 | 767,811 | 124,992 |

The first row follows births through the first birthday. The next two describe residents on one date. Late registrations can change the second count. Never add the gaps or deduct the annual outreach results from the two snapshots. The [UN definition of SDG 16.9.1](https://unstats.un.org/sdgs/metadata/files/Metadata-16-09-01.pdf) concerns children under five registered with a civil authority. The model gives only the combined under-five count. Notification, registration, possession of a birth certificate and holding an ID card are separate events.

The fictional profile sets 18 births per thousand nationally, with zone rates from 15 to 27. Weight each place by residents times its zone rate, then distribute 23,728 births proportionally. Multiply each integer birth count by the zone's first-year registration share. Round the national sum once, half up, then distribute that total by those products.

The profile supplies no local under-five registration rates. Use the zone's first-year shortfall as a proxy weight, multiplied by resident children under five, to divide the independent gap of 10,468. Likewise weight the adult card gap by local adults times the zone share without a card. Integer allocations use largest remainders with ties in place ID order. Local shares can differ from the input rates. For example, the highland zone has a 58% cardholder input. Matching the national stock gives 4,046 of 7,799 adult residents in that zone a card in the exercise, or 51.9%. Read the zone rates as weights. Local estimates are less certain than national counts. These aggregates assign no status, eligibility, or service outcome to a named person.

## How outreach works

[Vanuatu's civil registry](https://crim.gov.vu/faqs) describes assistance at provincial hospitals. [UNICEF's account of its work in Vanuatu](https://www.unicef.org/pacificislands/press-releases/three-vehicles-boost-government-outreach-safe-water-and-birth-registration-services) describes mobile campaigns and provincial data collection. Those examples suggest testing visiting intake alongside routine registration. All numerical assumptions, the review delay and the weather exercise belong to Solmara.

1. Reserve one visiting circuit in each of 12 districts and two separate ferry circuits for Pyr and Nor. The service inventory includes 22 permanent civil offices and 30 ID centres. The mapped sample contains 11 and four respectively. Ketterin has zero permanent civil offices and can receive visiting teams. A visit never adds a branch.
2. Assume the extra service can identify and contact 50% of births that would otherwise miss the first birthday, or 25% in the lower-reach exercise. This is optimistic targeting. Round the total half up and allocate it proportionally to missed births by circuit, breaking ties by district code then ferry ID. The remaining cases are `unreached`.
3. Spread contacts evenly over twelve months by rounding cumulative shares. Each case joins at age three months. A visit offers six intakes, oldest first. Quarterly visits fall in February, May, August and November. Unused slots cannot move between months or circuits. Assume every intake clears review one month later. Cases still waiting after the intake at age ten months leave this exercise as `expired`. They may still register later.
4. Repeat the calendar until January opens with the same waiting and pending cases as the previous January. A December intake completes in January. This avoids an empty queue at the start of the comparison. The first-birthday threshold is a planning measure. No school or benefit deadline enters this calculation.
5. For the disruption exercise, cancel the February and November calls on both ferry circuits, during the November to April rainy season. Compare G2's rainy mixed travel to a mapped civil office with the individual suspension scenarios. Removing FR-02 cuts access for eight places on Pyr with 10,218 residents. Removing FR-01 affects four on Nor with 8,376 residents. Assume the team needs the same ferry. These are missed visits on two dates. No closure probability, full-month suspension, replacement transport or change to routine service is assumed.

## Reading the files

- `places.csv` covers 415 places. Join by `place_id` to the population table one directory above. All registration and card fields are counts.
- `districts.csv` totals the same measures for 12 districts and separates the full service inventory from the mapped subset.
- `policies.csv` gives 12 district rows per alternative. Select one scenario before summing. The two `_low_reach` plans assume every scheduled visit runs.
- `queue.csv` follows each circuit by month and scenario. `waiting` is the end-of-month queue. `intakes` are pending review. `additional_by_one` counts completions. Divide `age_months_sum` by completions when positive to obtain mean age at completion. Never sum month-end queues as people.
- `summary.json` contains national totals, scenarios, ferry exposure and assumptions. In each scenario, additional registrations plus remaining misses equal the baseline gap. Remaining misses are `unreached` plus `expired`.

The Atlas builder calls `population_registration.build(reference, out, controls)` after producing the population's `places.csv`. It reads G2 and requires a fresh `out/registration/`. From the Atlas source root, run `mise exec -- uv run --no-project python -B tests/population_registration.py` to check the exercise.

## Test a missed visit

Choose two months from November through April on the [planning map](data/population/Population.html#view=registration). The same two months close both island circuits to visiting teams. Other districts retain their calls. The rebooking plan moves each lost quarterly visit to the next open month with no scheduled visit on that circuit. A replacement after December carries into January. An attempt includes a cancellation. Each held visit still has six appointments.

Use [calendar.csv](data/population/operations/calendar.csv) to see the months actually worked, per district and ferry. Select one plan, one reach percentage and one pair of cancelled months. For February and November, use `02+11`. The no-cancellation control is `none`. Sum the `completed` column once, or take the corresponding national result from [totals.csv](data/population/operations/totals.csv). For the mean age at completion, divide the sum of `age_months` by the sum of `completed`. A month is an intake and review accounting interval. Actual weather, sailing dates, crew costs and staffing are outside the model.
