# People and services in Solmara

Open [the national map](data/reconciled/index.html) for the fictional country on 1 January 2026. **Use 2026.8-P2 for people and services, with 2026.8-G2 for places and routes.** The 415 settlements and the administrative boundaries keep their identifiers. The population remains 1,318,200 across 313,233 households.

## Three short demonstrations

1. **Check a denominator.** Open [Navaro commune](data/reconciled/index.html#area=XS-040204&mode=civil). The register covers **19,329 of 19,884** children under five, or **97.2%**. The previous P1 allocation put 19,143 children here. Substituting it would imply 101% coverage. Select **Show registration by age one**. Now 3,809 of 3,927 estimated births qualify. Late registrations can still count towards the first measure. The city, commune and district each have a separate code.
2. **Change the final walk.** Choose [hospitals in rain](data/reconciled/index.html#area=XS&mode=access). Starting from occupied doors, 845,416 residents can reach a hospital stop within an hour. Allow 15 minutes after each settlement proxy and rerun the choice. The figure falls to 773,729. Expand the bed calculation. The annual exercise allocates 454,790 resident equivalents either way, yet 24 settlements see their allocations change. The hour is a comparison threshold for this exercise.
3. **Follow a notification.** Find [Marindi District Hospital](data/reconciled/index.html#site=HF-002). Compare the clinical referral to Navaro with the potential notification handoff to the Marindi civil counter `PS-002`. That counter has a registrar and example hours. A backup in a different settlement, `CR-008`, has no recorded hours. A health notification and a registered birth are separate events. The [cross-agency stories](journeys/index.html) in the Atlas repository explore the next steps.

## Choose a source

| Question | Current source and limits |
| --- | --- |
| Who lives here? | [Population guide](POPULATION-RECONCILED.md) and [83 areas](data/reconciled/population/area_services.csv). Filter one level before summing. The 2,822 published age and sex counts constrain the simulation. Estimates below commune level are synthetic. |
| Who has a registered birth? | [Civil registration](CIVIL-RECONCILED.md) supplies aggregate counts and [alternative visit schedules](data/reconciled/population/registration/policies.csv). Individual registration status is unknown. |
| Where are the services? | [Permanent directory](SITES-RECONCILED.md) with 261 health sites, 22 civil counters and separate [supplementary records](data/reconciled/directory/supplementary.csv). The 260 referral links describe policy. The 471 assignments distribute planned first contacts across sites. |
| Which sites could accept a visit? | [Counter hours and notification options](COUNTERS-RECONCILED.md) and [hospital allowance](CAPACITY-RECONCILED.md). Missing hours stay unknown. The bed allocation is a workload exercise. |
| Where do the school and other offerings fit? | [Combined inventory](INVENTORY-RECONCILED.md) with 2,393 locations and 2,394 offerings. It replaces 257 hypothetical health and civil slots and 48 anonymous school placements. Retain the source column. |
| How can a person get there? | [Door journeys](data/reconciled/journeys/index.html) and the [J2 guide](SERVICE-JOURNEYS-RECONCILED.md). The seven linked health centres retain their entrances. Another 95 have a settlement stop only. Separate mobility, availability and trip cost. |
| How should I map these? | [QGIS project](data/reconciled/Services.qgz) and [GeoPackage](data/reconciled/Services.gpkg) stay together. The [map guide](RECONCILED-GIS.md) covers four themes. [Point quality](QUALITY-RECONCILED.md) identifies 29 symbols to review on the older illustrated map. |

The full directory has 26 linked entrances. The other 257 sites share 187 stops. A register point is an illustrative coordinate. It can be as far as 3,719 m from a routing stop. Use the site ID to look up the stop, address and door. Several sites can share one stop. A zero-minute stop-to-stop trip leaves the last leg unknown.

## Reuse the data

Run these commands **inside the extracted folder** with Python 3. See the [query guide](RECONCILED-QUERY.md) for examples. The [catalogue](data/reconciled/reconciled.json) names the tables and the six parent inventories. Browser maps work offline.

```sh
python3 -B verify.py
python3 -B query.py area XS-040204 --service civilOffices --season rainy
python3 -B query.py site HF-002
```

For a new simulation, use `areaCode` or `code` at a fixed level and `place_id` for settlements. Join `site_id` to a permanent or supplementary record before using its `stop_id`. Keep `household_id` and `door_id` for G2 households. Only authored `story_id` values describe named people. Anonymous member slots cannot identify the same person in P1 and P2. The age tables do not identify a patient, a diagnosis or a claim.

## What changed from the published Atlas?

The [country tables](https://github.com/dpgcollaborative/solmara-atlas/tree/ee07c420f7fc2b9d678097b0116c2eef3ea01bb3/data/country) and [health tables](https://github.com/dpgcollaborative/solmara-atlas/tree/ee07c420f7fc2b9d678097b0116c2eef3ea01bb3/data/health) supply the controls, staff and service network. The [source inventory](data/source/services/published.json) pins the input files by content. Four originals are kept alongside the change tables. The current health register retains every site ID, settlement, referral and staff count. [Nineteen symbols](data/source/services/placements.csv) moved inside their revised built-up outlines. No village moved.

The 2026.5 story map uses its own travel model. The [396 comparisons](data/reconciled/published/travel-times-comparison.csv) retain all destination IDs and statuses. Local paths change 72 times. For the [264 commune-seat hospital journeys](data/reconciled/published/hospital-access-comparison.csv), 115 times and three nearest hospitals change. Both comparisons preserve the old numbers. For current home-based work use the [G2 resident estimates](data/reconciled/directory/access/places.csv).

The 70 authored sites, 24 named residents and nine story households keep their original identifiers and G2 joins. At Marindi Community Health Centre, the health register supplies `fixed` connectivity. The earlier G2 exercise used `mobile-data`, retained in `g2_connection` in [event sites](data/reconciled/population/events/sites.csv). The 48 [country events](data/reconciled/population/events/timeline.csv) and 16 [health events](data/health/timeline.csv) reference separate roles. Keep later events out of the January snapshot.

The sealed G2 five-hospital studies and their alternative nine sites remain historical comparisons. P1, I1 and J1 also keep their original assumptions. Regional transport, fares and emergency exercises that use J1’s 14 named doors can still replay those routes. A result for those doors says nothing about opening times at a newly listed centre. The official service register takes precedence in new analyses.

## Rebuild from the Atlas repository

Use a fresh destination outside `data/` with QGIS Python, GDAL, PROJ, Shapely, NumPy and SciPy available. The build checks the six sealed inputs, source controls, service identity and matching results, then writes a new folder. It leaves the active edition unchanged.

```sh
python3 -B scripts/reconcile_release.py /path/to/new/reconciled
python3 -B tests/reconcile_release.py /path/to/new/reconciled
python3 -B tests/reconcile_project.py /path/to/new/reconciled
```
