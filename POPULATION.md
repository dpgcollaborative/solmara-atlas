# People and services in Solmara

[Open the planning atlas](data/population/Population.html) · [Explore in QGIS](data/population/Population.qgz) · [Read the geography guide](POPULATION-GIS.md) · [Compare priorities](COUNTRY-PRIORITIES.md)

**P1 is one synthetic population on the G2 geography.** It describes 1,318,200 usual residents in 313,233 households on 1 January 2026. Every one of the 415 settlements keeps its G2 population, household sizes, buildings and access network. The existing 24 named people count once. Everyone else has a simulated age and a position within a household. All people, places and programme rules are fictional.

The [offline explorer](data/population/Population.html) travels as a single file. The full package adds the tables, SQLite database, portable QGIS project, source notes and a query tool. P1 uses the [G2 reference](data/reference/reference.json). Loading it leaves the selected edition of the Atlas unchanged.

## Pick a demonstration

| Start here | Try this | What the comparison can show |
| --- | --- | --- |
| [Orvan](data/population/Population.html#view=people&area=ST-0904) | Select ages 6 to 11. Compare Orvan with Navaro. | The baseline has 167 children of these ages in Orvan. Eight allocations give 147 to 188. Changing the geographic assumption in Navaro has a larger effect than rerunning the same one. [Age tests](POPULATION-SENSITIVITY.md) |
| [Hospital routes](data/population/Population.html#view=access&layer=both) | Use the 60-minute rainy trip and +1 m water level. Then select people aged 65 or older. | Of 32,943 residents in the coastal screen, 23,398 are already outside the time limit. Of these, 1,580 are at least 65 in P1. The model leaves roads open. [Map methods](POPULATION-GIS.md) |
| [Schools](data/population/Population.html#view=schools&area=ST-0649) | Raise assumed school size 20% without moving a school. Compare the layouts. | In rain, the district layout fits 1,703 fewer potential primary pupils at the reference load and 2,611 more with larger schools. These figures are nationwide. [School methods](POPULATION-SCHOOLS.md) |
| [Civil registration](data/population/Population.html#view=registration&area=ST-0739) | Compare cancellations in February and November, then switch to a different pair. | A replacement date can recover all 17 lost on-time registrations across the two islands. A monthly service finishes some applications earlier. [Queue and calendar](POPULATION-REGISTRATION.md) |
| [Service sites](data/population/Population.html#view=inventory) | Select the civil registration service. Compare the district inventory and the address gap. | Of 22 planned fixed offices, 11 have known locations. A visiting team can take an application without creating another permanent office. [Inventory](POPULATION-INVENTORY.md) |
| [Casebook](data/population/Population.html#view=stories&event=E-012) | Step from 12 to 17 to 24 March. | The hospital notification, registration and pending child support application happen on different dates. The exercise never silently adds a newborn to the January baseline. [Event notes](POPULATION-EVENTS.md) |

Use the search box for a settlement name or code. A district and a settlement can share a name. Selecting Marindi town gives 62,800 people, compared with 69,944 in the commune and 194,400 in the district. The casebook follows the event instead of applying an area filter. The address bar keeps the selected options.

## Where the numbers come from

The [population controls](data/population-inputs/profile.json) reproduce a bounded extract of Solmara’s fictional country profile, version `solmara-profile-2026.2`. The table of age and sex totals provides 17 national age groups. Combine the two columns at each age band. The profile also sets counts under five, under 18, aged 65 or above, annual births and deaths, identity documents, programme terms and zone weights. The system assigns no sex, relationship, job, disability, income, legal identity or programme status to an anonymous household member.

1. **Count usual residence once.** Select A4 dwellings occupied on 1 January, including the start date and excluding the end date. Two address periods for HH-1192561 contribute one household after its move. A temporary stay by HH-1224422 leaves its usual home in the count. The [UN discussion of place of usual residence](https://unstats.un.org/unsd/demographic/meetings/egm/NewYork/2013/UNSD_Population_topics.pdf#page=9) explains why presence and residence answer different questions.
2. **Preserve controls before allocating ages.** Keep all five-year totals, the child and adult split and the school planning cohorts. Within bands, allocate integers by largest remainders. Use neighbouring cohort sizes to smooth ages 20 to 79. Distribute the open 80+ group using the shape of [Statistics Mauritius 2022, Table D1](https://statsmauritius.govmu.org/Documents/Census_and_Surveys/Census2022/HPC_TR_Vol2_Demography_Yr22%20_120126.pdf#page=15). The highest category represents ages 100 and above.
3. **Keep the authored families.** Compute ages on the reference date from their source dates of birth. Subtract these 24 people from the age totals before allocating the remaining residents.
4. **Fill the remaining households.** Larger homes and higher zone birth rates increase the chance of children at home. Reserve at least one adult per household and an adult at least 16 years older than the oldest minor in a home with children. Reserve one-person households before drawing adults for larger homes. These are simulation choices. They omit some plausible arrangements, including households headed by children. The [alternative age tests](POPULATION-SENSITIVITY.md) explain the assumptions about small homes and how the results change under the [Timor-Leste census youth pattern](https://timor-leste.unfpa.org/sites/default/files/pub-pdf/final-main-report_tlphc-census_2022.pdf#page=105).
5. **Validate each geography.** Match each household to one unit, one occupied entrance and the effective G2 walk. Match the building centre to the C3 coastal grid. Cross-check all 24,780 place and cell combinations for counts and first connected water levels. Keep the 446 entrances without usual residents out of the denominator. The 309,763 occupied dwelling units can each hold more than one household.

The model has 5,200 residents aged 65 or older in one-person households. Of these, 2,304 share an entrance with another household and 149 share a dwelling. Co-residence does not establish care arrangements. Never interpret a village-level zero as evidence that nobody needs help.

## Run a question offline

From an extracted copy of the package, use standard Python 3.10 or later. The following commands verify the package and ask about residents aged 65 or older in Carrowen district. The second report counts residents who lose all routes when the Pyr ferry is unavailable.

```sh
python3 -B verify_population.py
python3 -B query_population.py . --area XS-0303 --min-age 65 --season rainy --minutes 60 --water-cm 100
python3 -B query_population.py . --area XS-030310 --mode suspended
```

The query returns `within`, `over` and `unreachable` as disjoint counts. Their sum is `residents`. When requested, `coastal` is a subset of the same population. Time and age cutoffs include their endpoints. Omit the upper age bound to include everyone aged 100 or above. Mode `mixed` includes walking, roads and ferries. Mode `foot` excludes ferries. Mode `suspended` removes only FR-02. Trip estimates use common speeds and five mapped hospitals. They exclude service queues, clinical decisions and patient capacity.

To run the same query from the Atlas checkout, use `mise exec -- uv run --no-project python -B scripts/population_query.py data/population` followed by the same options. The [portable verifier](data/population/verify_population.py) checks file integrity and core counts. The manifest identifies a specific build. It is not a digital signature.

## Use the files

| File or directory | Record and key | Important limit |
| --- | --- | --- |
| [Population metadata](data/population/population.json) | Edition, parent reference, dates, source fingerprints and output digests | The parent path is relative to the Atlas source root. The offline package carries its digest and edition. |
| [Settlements](data/population/places.csv) and [areas](data/population/areas.csv) | One row per `place_id` or one row per administrative `code` | Select one `level` before summing areas. The 83 rows cover country, provinces, districts and communes. The place table also carries parent codes and names. |
| [Ages](data/population/ages.csv) | One `place_id` and completed age, including zero counts | Under-18, school ages and under-five overlap in summary tables. Use single years for a custom group. |
| [People](data/population/people.sqlite) | `members` joins `households` on `household_id`. Each household points to `places` and `doors`. | `member_no` is local to one realization and household. It gives no order of kinship or permanent person identifier. Only the 24 explicit `story_id` values join to authored people. |
| [Travel and coast](data/population/access/) | `cells.csv` groups by `place_id`, disjoint `age_band` and first `coast_code` | Codes 1 through 5 mean +25, +50, +100, +200 and +300 cm. Code 0 remains unreached through +300 cm. Include 1 through 3 for +1 m. Do not sum cumulative thresholds. |
| [Sensitivity](data/population/sensitivity/) | Select one model, random seed and geographic level in `runs.csv` | 24 allocations share the same households. A seed is a run identifier, never a new year. |
| [Services](data/population/inventory/), [schools](data/population/schools/) and [registration](data/population/registration/) | Service inventory, school layouts and outreach workloads | Distinguish district offerings, mapped locations and hypothetical placements. National fits permit crossing a district boundary. |
| [Operations](data/population/operations/) | Timetables and payments, separate exercises | The four programme budgets apply no eligibility test to the anonymous population. |
| [Cases](data/population/events/) | Stable event ID, date, place and optional named actor, office or service | Event validity dates include their endpoints. Occupancy end dates are exclusive. |
| [QGIS project](data/population/Population.qgz) and [GeoPackage](data/population/Population.gpkg) | Place, commune, district and province layers | Keep the two files together. Use a copy for editing. |

A SQL example counts people once, even at entrances serving several families. It returns 1,580 for the baseline allocation.

```sql
SELECT count(*) AS older_residents
FROM members AS m
JOIN households AS h USING (household_id)
JOIN doors AS d USING (door_id)
WHERE m.age_years >= 65
  AND d.coast_code BETWEEN 1 AND 3
  AND d.rainy_hospital_min > 60;
```

For all ages, 812,756 residents are within an hour in dry conditions and 539,177 in rain. Of the 23,398 residents in the +1 m screen and beyond an hour in rain, 14,541 were already beyond an hour in the dry season. The other 8,857 cross the time limit. The travel and water conditions share a home location. Neither the speed nor the open network changes in response to that water level. There is no predicted flood date, road damage or evacuation order.

## Programme budgets

Hold the [programme amounts](data/population/operations/payments.csv) and fictional caseloads fixed for twelve months.

| Programme | Assumption | XSL |
| --- | --- | ---: |
| Child Support Grant | 38,000 children × 600 monthly | 273,600,000 |
| Old-Age Social Pension | 64,000 people × 1,600 monthly | 1,228,800,000 |
| Disability Allowance | 11,500 people × 1,500 monthly | 207,000,000 |
| Regular year | Sum of the three payment streams | 1,709,400,000 |
| One Cyclone Recovery Cash round | 15,000 households × 6,000 once | 90,000,000 |
| Regular year plus one round | One severe-event exercise | 1,799,400,000 |

Payments, people and households are different units. An actual grant decision would require the relevant evidence in [the country rules](COUNTRY.md). The [cyclone exercise](emergency/index.html) selects 285 fictional households to teach decisions. It is separate from the national register and cannot measure the population’s eligibility rate.

## Reproduce from the Atlas source

Use [the environment set up for the national data](NATIONAL.md) with QGIS Python, GDAL, PROJ, NumPy and Shapely. The following build reads the selected G2 package, the bounded profile extract and the country examples. It creates a new directory outside the checkout. Use a new destination for each build. It keeps existing data and the shared reference untouched.

```sh
QT_QPA_PLATFORM=offscreen GDAL_PAM_ENABLED=NO mise exec -- uv run --no-project "$QGIS_PYTHON" -B scripts/population_release.py build "$NEW_WORKSPACE"
mise exec -- uv run --no-project python -B scripts/population_release.py verify "$NEW_WORKSPACE/population"
```

The [test suite](tests/population_release.py) checks the source hashes and portable verifier. The [browser checks](tests/population_view.mjs) exercise desktop and phone layouts offline. [Project checks](tests/population_project.py) render the relocated QGIS project and its print layouts. Logical layers and counts are reproducible. QGIS can assign new internal identifiers and save metadata to the project file.

For the optional [six walking pilots](MOBILITY.md) in this checkout, run `mise exec -- uv run --no-project python -B scripts/population_mobility.py data/population data/mobility`. It validates door, place and building IDs for 47,925 pilot entrances, including 163 with no residents. Each pilot applies one chosen travel profile to every home. The age counts describe people at those entrances. They cannot establish who uses a wheelchair or needs assistance.
