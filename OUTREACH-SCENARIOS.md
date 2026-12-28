# How many births would outreach register sooner?

The same **334 intakes** can produce **330 or 240 additional registrations by age one**. The difference depends on how long families would wait for routine registration. Before committing to more trips, ask how many children still lack a record at three months and how quickly those families usually finish registration.

These fictional comparisons leave the [P2 registration figures](CIVIL-RECONCILED.md) and G2 geography intact. The first changes when routine registration happens. The second changes where the model places registration gaps. Run them separately.

## Count the difference a visit makes

In [calendars.csv](data/baseline-options/outreach/calendars.csv), select `cancel_months=02+11`, `plan=rebook` and `order=draw`. Both ferries lose the February and November visits. Teams rebook the visits. Assume 5% of otherwise timely registrations take longer than three months. Both runs contact the same 1,702 families.

| Age at delayed routine registration | Intakes | Additional by age one | Completed earlier | Routine completed during review |
| --- | ---: | ---: | ---: | ---: |
| 6½ months | 334 | 330 | 3 | 1 |
| 11½ months | 334 | 240 | 94 | 0 |

Only `additional` reduces the original 2,326 missed registrations among 23,728 annual births. The 94 accelerated cases in the second row already belonged to the 21,402 timely registrations. Counting them again would overstate the improvement. The resulting total is **21,642**. No annual completion changes the January snapshot of children under five.

### Would monthly island visits help with the same number of appointments?

Keep February and November cancelled. Now try the more demanding `eleven_15pct` case, with 15% delayed to 11½ months. These are results for **Pyr and Nor together**. Other circuits retain quarterly schedules.

| Plan | Island visits attempted | Visits held | Appointments offered | Additional by one, draw order | Additional by one, reversed ties |
| --- | ---: | ---: | ---: | ---: | ---: |
| Quarterly | 8 | 4 | 24 | 13 | 15 |
| Rebook | 12 | 8 | 48 | 26 | 28 |
| Monthly, same annual appointments as rebooking | 24 | 20 | 48 | 28 | 30 |
| Monthly, six appointments per visit | 24 | 20 | 120 | 39 | 39 |

At 48 appointments, the extra twelve attempts bring two more timely registrations in each ordering. The larger gain at 120 appointments requires more intake capacity too. With 5% delayed to 11½ months, the two 48-appointment plans both add 40 in draw order. The exercise assigns no cost or cancellation probability.

Use [circuits.csv](data/baseline-options/outreach/circuits.csv) for the uninterrupted year and the February and November case. Select one timing, order, cancellation setting and plan. Filter `ferry_id` to `FR-02` for Pyr or `FR-01` for Nor. In the national table, the `island_` columns are included in national totals. The 15 pairs of wet-season months and the uninterrupted year are alternatives.

### What the team can see

1. Each of the 14 circuits keeps its P2 births and ordinary timely total. Anonymous births enter the three-month age group evenly across the year. In `early`, every routine registration that would finish by one happens at 2½ months. The other timings defer 5% to 6½ months, 5% to 11½ months or 15% to 11½ months, rounded per circuit. The rest of the timely group finishes at 2½ months.
2. At three months, draw half of the children who still have no record. Round cumulative contacts half up within each circuit. The routine dates and contact order use separate reproducible shuffles. The team sees current status only. The `missed_contacts` and `routine_contacts` columns describe the draw after the fact. Reversing the order within each age group tests ties without changing membership.
3. At each visit, remove anyone already registered and offer intake to the oldest waiting children first. Review takes one month. A routine registration during review consumes the appointment without advancing registration. Children still waiting after the intake at ten months leave the exercise. Repeat the calendar until January starts with an identical queue. December intakes finish the next January. Divide `age_months` by additional plus accelerated completions for their mean age in months.
4. The P2 calendars normally allow six intakes per visit. In `monthly_equal_slots`, each island has two appointments per month. A cancelled month's pair moves to the next held visit, even across December. This preserves 24 appointments per island per year with at most six per visit.

The `p2_targeted` column gives the original comparison when available. P2 draws from families who otherwise miss age one and rounds the national contact count once. This experiment rounds by circuit and varies arrival months. Even the early case therefore has 1,167 contacts instead of 1,163. Compare timings within the new experiment to isolate the effect of delayed registration. The scenarios cannot establish how common the delays are or support statistical intervals.

## How much does settlement assignment matter?

In [places.csv](data/baseline-options/outreach/places.csv), `over_hour=1` identifies places whose median rainy journey from home to a civil counter exceeds 60 minutes. That median covers residents of all ages. A child's individual journey remains unknown. These places account for 33,259 children under five and 6,898 annual births.

| Gap in those places | Half weight | P2 | Double weight | Feasible range |
| --- | ---: | ---: | ---: | ---: |
| Children under five without a registered birth | 3,912 | 4,523 | 5,288 | 2,876 to 9,077 |
| Annual births missing registration by age one | 888 | 1,017 | 1,187 | 654 to 2,000 |

Within each commune, keep all settlement populations, births and the two commune gap totals. Multiply the P2 zone shortfall weight in places over an hour away by half or two. Allocate each gap to individual settlements by the corresponding local denominator times the adjusted weight. Round with largest remainders in place ID order, then add the results for the longer journeys. The unmodified weights reproduce each P2 settlement.

[Commune bounds](data/baseline-options/outreach/communes.csv) show what the counts alone permit. The maximum is the smaller of the whole gap and the population over an hour away. The minimum puts as much of the gap as possible in the remaining population. Both endpoints preserve each commune's controls. The model cannot establish that travel caused registration delays.

## Reproduce

From the Atlas source root, choose a working folder without an existing `outreach/` directory. The builder checks the sealed P2 and G2 inputs. The [summary](data/baseline-options/outreach/summary.json) records the source editions and timing choices.

```sh
mise exec -- uv run --no-project python -B scripts/baseline_outreach.py data "$STAGE"
mise exec -- uv run --no-project python -B tests/baseline_outreach.py
```
