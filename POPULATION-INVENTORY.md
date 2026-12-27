# Which services still need an address?

**Start with the civil registration, national ID and welfare directories.** Solmara's [district plans](data/country/districts.csv) contain 64 fixed offices and centres for these services. The [G2 map](REFERENCE.md) names 18. Before estimating trips to the full network, locate the other 46 and check which requests each counter can handle.

For a demo, follow the [card replacement story](COUNTRY.md#follow-a-case). In February, officer `STF-11` receives the application at the visiting stop on Pyr (`ID-004`) and submits it back at Carrowen Harbour (`ID-003`). That is one workplace and two service points. Treating every stop as a permanent office would make the ferry delay disappear from the story.

## What the district figures mean

These are **fictional planning assumptions for 1 January 2026**. Each planned count already includes its named examples. Subtract the examples to get the unplaced balance. An unplaced offering lacks a named location in G2. It tells us nothing about construction needs or whether a resident went without service.

| Service | Planned | Named | Unplaced | Districts with a positive plan and no example |
| --- | ---: | ---: | ---: | ---: |
| Civil registration offices | 22 | 11 | 11 | 0 |
| National ID centres | 30 | 4 | 26 | 8 |
| Welfare offices | 12 | 3 | 9 | 9 |
| Hospitals | 14 | 5 | 9 | 5 |
| Health centres | 102 | 7 | 95 | 5 |
| Nursing stations | 145 | 3 | 142 | 9 |
| Primary schools | 620 | 7 | 613 | 7 |
| Secondary schools | 242 | 3 | 239 | 9 |
| Bank branches | 113 | 6 | 107 | 7 |
| ATMs | 398 | 2 | 396 | 10 |
| Mobile money agents | 636 | 3 | 633 | 9 |
| **Offerings across all 132 district and service combinations** | **2,334** | **54** | **2,280** | **78 combinations** |

Of the 132 combinations, 118 have an unplaced balance. The totals count offerings. [Pyr Island School](POPULATION-SCHOOLS.md) (`SC-005`) teaches primary and lower secondary grades, so 53 sites account for 54 named offerings. The [hospital alternatives](PLANNING.md) and school placements are separate experiments. They never fill the gaps in this directory.

The [70 mapped sites](data/country/services.csv) include those 53, six outreach stops and 11 other sites outside the district categories. They occupy 69 buildings with 71 entrances. Marindi Market Hall (`MK-001`) and its ATM (`AT-002`) share a roof but have different entrances. Carrowen Harbour Primary (`SC-006`) has a separate shelter door. Count a school once at each level it teaches, regardless of door count.

## A first collection round

For a [visiting service exercise](POPULATION-REGISTRATION.md), try three districts covering **eight unplaced fixed offerings**. These cases test ferry travel, a visiting team based in the same district, and a team coming from another district. They do not rank districts by need.

| District | Missing fixed offerings | Check with the directory owner |
| --- | --- | --- |
| Carrowen · `XS-0303` | 1 civil, 1 ID, 1 welfare | Confirm which side of the water each belongs on. Compare the civil link from Pyr `PS-008` to `PS-004` with the ID journey in [events E-009 to E-011](data/country/timeline.csv). The ID stop has no explicit parent in the service table. |
| Salvet · `XS-0201` | 2 ID, 1 welfare | Verify which teams can travel to Nor. Edor's civil stop `PS-009` links to Salvet Quay `PS-006`. G2 records trail access for Edor and ferry access for Nor Village. The proposed Nor circuit needs its own itinerary. |
| Ketterin · `XS-0101` | 1 ID, 1 welfare | The plan has zero permanent civil offices. Record the visiting hours and responsible office for `CR-001`. Its access note names Mero Quay, in Ovasse district. |

If the aim is to resolve the largest number of entries in these three services, start instead with Navaro (9), Eastmere (6) and Marindi (5). They account for 20 of the 46 unplaced offerings nationwide.

1. **Locate the counter.** Ask for the operator's site key, services offered, district, settlement, building and public entrance. Match the G2 address to the [A4 door](DATA.md) by source ID and check the route from the street. Keep shared premises and distinct entrances. Record the source, effective date and unresolved conflicts.
2. **Check when a visit works.** Record opening times, roles and staffed slots per session, which steps the desk can complete, backup power and offline operation. For visiting teams, add the host, responsible office, sailing or foot approach, visit dates, cancellation rule and where pending work is completed. Leave unknown fields blank.
3. **Test a change in a separate scenario.** For each confirmed offering, recompute its district balance, check for duplicates and compare dry and rainy journeys before and after the change. Repeat with the ferry paused. For an office move, retire the old link and retain its history. A visiting stop never reduces the fixed-office balance.

## Read or rebuild the files

The [builder](scripts/population_inventory.py) uses the sealed [G2 GeoPackage](data/reference/solmara.gpkg) and the [story staff examples](data/country/staff.csv). Look under `inventory/` in the population package. Read identifiers as text. A vertical bar separates multiple identifiers or service keys.

| File | How to use it |
| --- | --- |
| `district_supply.csv` | Select `district_code` and `service`. The G2 fields are `planned`, `authored` (named) and `unplaced`. Expand `site_ids` to find examples. Sum counts before expanding. |
| `sites.csv` | One row per `site_id`. Read `scope` as `counted`, `outreach` or `other`. Only counted sites have `supply_keys`. Use `place_id` for settlement comparisons, `address_id` for the usual entrance and `shelter_address_id` for emergency access where present. `link` preserves explicit source links such as referrals or supervising offices. |
| `staff.csv` | Follow `staff_id` through `workplace_id` to G2 `premises_links.id`. All 11 examples have an address. Five link to three mapped sites and only one to a counted site. A blank `site_id` means the workplace has no service marker. A blank `staff_ids` in the directory means the stories supply no workplace example there. |
| `summary.json` | National and per-service totals, G2 edition and manifest digest, and a separate digest for the story staff input. `districts_without_example` excludes zero plans. |

**Check the assumptions before using a site for a demo.** Power and connection in `facility_supply` have a facility profile at 23 sites. The other 47 inherit a place scenario. Water and the paired outdoor radio estimate describe the settlement. For example, Pyr Nursing Station has an offline radio profile even though the outdoor mobile estimate is below threshold. None of these fields establishes a working indoor connection, actual opening hours or staff availability.

From the Atlas source root, set `PEOPLE_STAGE` to an existing working directory outside `data/` with no `inventory/` folder. This step does not depend on simulated household ages.

```sh
mise exec -- uv run --no-project python -B scripts/population_inventory.py "$PEOPLE_STAGE"
mise exec -- uv run --no-project python -B tests/population_inventory.py
```
