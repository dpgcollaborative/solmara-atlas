# What could a caseworker know on that date?

On **16 March 2026**, Marindi District Hospital has notified the registrar of Nela Corgan’s birth. The first entry showing registration is dated **17 March**. A week later her mother applies for child support. The last entry on that application still says **pending**.

Open the [population map](data/population/Population.html) or the [dated entries](data/population/events/timeline.csv) to replay these fictional cases. The dates show what the story establishes. Each office would need its own authority to see evidence or make a decision.

## Follow two cases in the same home

The [January household](data/country/people.csv) includes Elvessa, Torv, Lina and Mira. Elvessa is pregnant at the start of the year. Nela first appears in the birth story, without a January person key. The `person_id` for the whole birth story is **P-001, Elvessa**. Never reuse that key for the baby.

The 24 named people in nine households already count towards Solmara’s **1,318,200 residents and 313,233 households**. Replaying a case leaves those totals and the [January budget](HOUSEHOLD-ECONOMY.md) unchanged.

| Date in 2026 | Service | What the entry establishes |
| --- | --- | --- |
| 3 February · E-008 | Community health centre · HC-001 | An antenatal visit and a plan for delivery. |
| 12 March · E-012 | District hospital · HF-002 | Elvessa gives birth to Nela. The hospital sends a notification. |
| 17 March · E-013 | Civil registration · PS-002 | Orlan checks the declaration and registers the birth. The declaration’s filing date and any certificate issue date remain unknown. |
| 24 March · E-014 | Welfare office · SW-001 | Lisvena helps Elvessa update the household and apply for support. No decision or payment follows in the story. |
| 4 May · E-018 | Welfare office · SW-001 | The office approves Mira’s Old-Age Social Pension. |
| 29 May · E-019 | Community bank · BK-001 | The bank credits 1,600 stelo, 25 days after approval. |
| 30 May · E-020 | Market ATM · AT-002 | Mira withdraws 400 stelo. That moves funds into cash. The household gained 1,600 stelo in total from the pension. |

The hospital, registrar, welfare office, bank and ATM each have a separate service key. The ATM and market hall share a street address but use different entrances.

## Could everyone supply a house number?

[Favina’s rented home](data/reference/addresses/Addresses.html#ST-0516/PR-007) has an assigned number. On 4 February she leaves it off her declaration. The officer refuses the filing on 5 February. On 9 February she files again with number 6 and Home Affairs records it. The original refusal remains visible. Only the corrected declaration names a target door. The population register stays unchanged.

Now try the same **required field** nationwide. For homes of **571,765 people, or 43.4% of residents**, the January address register alone cannot fill that field. Two very different situations explain the gap.

| Number at the home entrance | Occupied doors | Households | Residents |
| --- | ---: | ---: | ---: |
| Assigned | 132,087 | 187,360 | 746,435 |
| Inapplicable | 115,971 | 120,549 | 550,572 |
| Unknown | 3,759 | 5,324 | 21,193 |
| Total | 251,817 | 313,233 | 1,318,200 |

An **inapplicable** number calls for a different description. Halvi’s home on Pyr has directions from a water stand. An **unknown** number needs confirmation. Favina’s **missing** number describes her submitted form. It belongs to neither of those two groups.

Compare [settlements](data/population/events/numbering.csv). In 69 places, including Pyr Village, Orvan and Arnyr, numbering is inapplicable at every occupied entrance. In Marindi alone, 5,436 residents live at homes where numbering is inapplicable and 1,404 where it is unknown. A team designing a national form could test a separate way to record directions and a way to flag numbers for verification. This comparison leaves [rule R-03](data/country/rules.csv) intact. It predicts no applications, refusals or eligibility outcomes.

## Distinguish a service location from a visit

- **Island identity.** Rough seas delay the outreach team on 9 February. The service is ID-004, but Halvi checks the date at Pyr Nursing Station, PR-016 / HF-012. From her January home the G2 rainy walking estimates are 15.38 minutes to outreach and 20.94 to the station. The team takes the application offline on 16 February. The story gives no precise intake door. Staff submit it at ID-003 in Carrowen Harbour on 17 February. There is no recorded mainland trip by Halvi, card decision or dated telecommunications outage.
- **Counter 4.** On 28 April Marindi Santos saves company evidence, shares details and then submits a premises application. Her daytime grant covers 2027. The simulated payment of 1,200 stelo on 8 May concerns a separate evening request, refused on 11 May. The daytime grant stands. PS-007 identifies the office, MK-001 the site of the counter.
- **Locker 7.** Elvessa receives her trading permit on 3 June (E-022). Its term begins on 1 July. The council allocates the locker on 3 July (E-025). Under [rule R-02](data/country/rules.csv), the allocation lasts through the permit’s final day, 31 December 2026. A replay on 1 January 2027 still shows the historical allocation with its end date. It confers no right to use the locker in 2027.
- **School shelter.** Belvina helps open the hall in February 2025. The G2 school stop SC-006 has a separate shelter entrance in the address register. A trip estimate to the school cannot establish how long it took to reach the hall during that cyclone.

## Replay the records

From the Atlas source root, inspect the cases through the end of 16 March or stop after sharing evidence on 28 April, before submission.

```sh
mise exec -- uv run --no-project python -B scripts/population_events.py data/population/events 2026-03-16
mise exec -- uv run --no-project python -B scripts/population_events.py data/population/events 2026-04-28 --through E-035
```

The Python function `as_of(folder, day, through=None)` reads the exported tables and includes all stories through the chosen point. Order is by date and event ID, with no inferred times of day. The last known fact for each topic carries its source event. Read validity dates separately. A recorded approval can cover a future period. After the last entry on 18 August 2026 the replay makes no further updates.

| File in [events](data/population/events/) | How to use it |
| --- | --- |
| `timeline.csv` | Six history rows precede 1 January. The 42 later entries are optional scenarios. The [case steps](data/country/case-steps.csv) link 32 entries to ten formal cases. Keep any `starts_after` event when isolating a case. |
| `people.csv` | Join `person_id` to the explicit `story_id` in the population members. Age and residence refer to 1 January. A timeline row’s `place_id` is this home, while `site_place_id` locates the service. A story key conveys no identity credential. |
| `sites.csv` and `premises.csv` | Use service, premises, unit and door keys. Blank service IDs have no supplied facility endpoint. Connection and grid-loss fields describe G2 assumptions. |
| `trips.csv` | Compare 23 household and service pairs in two seasons and two modes. Preserve unreachable trips with blank times. These are one-way G2 estimates from the January home. |
| `facts.csv` and `roles.csv` | Join facts by `event_id`. Amounts are whole stelo. Validity dates here include both endpoints. A blank `from_event_id` means the role was present on 1 January. Other roles start with the specified entry. |
| `conflicts.csv` | Review interpretation cautions by event, including five entries where the service differs from the scenario premises’ site. |
| `numbering.csv` and `summary.json` | Count each occupied entrance once, even when households share it. The 415 place rows reconcile to G2. Summary counts for people and households describe only the authored sample. |

For a named trip, use `trips.csv` with its authored G2 origin stop. For a household planning comparison, use the effective A4 entrance walk in `people.sqlite`. Both can lead to the same hospital and differ slightly in the first few metres. From the Corgan household to HF-002, the rainy mixed trip takes 4.14 minutes in the story and 4.37 minutes from the registered entrance. Retain the origin and travel mode with the time.

In `people.csv`, `regular_site_id` preserves the [source association](data/country/people.csv) with a school, workplace or other service. It cannot establish current attendance. Veran (P-017) finished school on 5 December 2025. Lina (P-003) starts her first term on 26 January 2026. Both have school links on 1 January.

The population builder calls `population_events.build(reference, out)` with verified G2 and a fresh `out/events/` destination. When `out/people.sqlite` is present the builder checks the named members, ages, household sizes and A4 entrances. The [source timeline](data/country/timeline.csv) supplies event wording. [The replay code](scripts/population_events.py) attaches reviewed facts and cautions by event ID. Run `mise exec -- uv run --no-project python -B tests/population_events.py` to verify the joins, country totals and all 48 replay points.
