# Birth registration on the reconciled population

For **Navaro commune** (`XS-040204`), use **19,329 of 19,884** children under five, or **97.2%**. The [published registration table](data/country/registration-coverage.csv) and the [2026.8-P2 resident counts](data/reconciled/population/areas.csv) agree. Use the area code to distinguish the commune from Navaro district.

The earlier [P1 exercise](POPULATION-REGISTRATION.md) used 18,612 of 19,143 in the same commune. Dividing the published 19,329 by P1's 19,143 would give 101.0%. The same mistake would put Serano commune and Navaro district above 100%. These are different allocations of the same fictional population on the same date. The differences measure a change in the model.

## Choose the count that answers your question

| Question | Numerator | Denominator | Gap |
| --- | ---: | ---: | ---: |
| Of one year's estimated live births, how many register by age one? | 21,402 | 23,728 | 2,326 |
| How many resident children under five have a registered birth on 1 January 2026? | 105,844 | 116,312 | 10,468 |
| How many residents aged 18 or older hold an ID card on that date under the P1 assumptions? | 767,811 | 892,803 | 124,992 |

Only the first row feeds the visiting team's queue. The second includes late registrations. A hospital birth notification, a civil registration and a national ID card are distinct events. No table assigns status to a person. Nela's March birth and registration are events after the January snapshot.

Use [areas.csv](data/reconciled/population/registration/areas.csv) for published registration counts. Filter to one level before adding rows. The 66 communes sum to 12 districts, four provinces and one country. [denominators.csv](data/reconciled/population/registration/denominators.csv) compares the two scenarios for all 83 areas and 415 settlements. Select one measure and use its numerator and denominator from the same edition. A positive `excess_over_p1_denominator` flags an impossible cross-edition calculation. Zero does not make such a calculation valid.

[Settlement figures](data/reconciled/population/registration/places.csv) are estimates within each commune. Divide annual births in proportion to residents times the [zone birth rate](data/country/zone-rates.csv). Divide the commune's first-year gap by estimated births times the zone's first-year shortfall. Use the same shortfall as a proxy weight on resident children under five for their separate gap. For adults, divide the national card gap by local adults times the P1 zone share without a card. Each division allocates whole cases by largest remainders, with ties in settlement ID order. The build rejects any gap larger than its local denominator.

## Counters and visiting teams

[Offices](data/reconciled/population/registration/offices.csv) lists all 31 civil department sites. Select `role=counter` for the **22 permanent public offices**. Eleven have service records on the sealed G2 network. The other eleven have published settlement locations. Headquarters, four provincial offices and the embassy desk are outside this count. Ketterin (`CR-001`), Pyr (`PS-008`) and Edor (`PS-009`) have visiting intake. None adds a permanent office.

[Staff](data/reconciled/population/registration/staff.csv) keeps the 58 published staff IDs. Join `siteId` to `site_id` for the 47 civil department staff and to the [service directory](data/country/services.csv) for the 11 health staff. Each counter has one registrar in the roster. Staffing and district coverage cannot tell us how many cases a counter handles.

## What happens if the ferry visits are cancelled?

Pyr now has 224 estimated annual births, 45 missing registration by age one. P1 estimated 225 and 44. At 50% reach the national allocation sends 22 additional cases to the Pyr circuit. Losing February and November leaves 12 completions on Pyr. Rebooking restores all 22. Across Solmara, rebooking yields 329 additional timely registrations for at most 60 attempted visits in each of the 15 pairs of wet-season cancellations. The scenario assumes crews and boats are available on replacement dates.

[District policies](data/reconciled/population/registration/policies.csv) and [monthly queues](data/reconciled/population/registration/queue.csv) replay seven P1 plans on the new counts. The [calendar comparisons](data/reconciled/population/operations/totals.csv) cover four schedules, two levels of reach and 16 disruption settings including the uninterrupted year. Select one row for a national result. The 12 district circuits and two ferry circuits use G2 suspension scenarios. The simulation keeps six intake slots per extra visit, contact at three months, oldest cases first and a one-month review. Counts cover one repeating year after the waiting list stabilises. Extra visits neither predict weather nor change routine service, the under-five snapshot or permanent office supply.

## Reproduction

Call `reconcile_civil.build(country, reference, parent, population)` from the Atlas scripts after preparing P2. Pass paths to `data/country`, `data/reference`, `data/population` and a fresh P2 stage with `places.csv` and `areas.csv`. The function creates only `registration/`. The operations build then reads its queue. Run `mise exec -- uv run --no-project python -B tests/reconcile_civil.py` from the source root to check the tables, replay and repeatability against the installed inputs.
