# Where could school places be needed?

**Try Navaro first.** The district has 95 primary offerings in the [national inventory](data/country/districts.csv). How many should go in the city, and how many in the surrounding villages? Applying one national school size puts 82 in the city. Using the district’s own demand per school puts 73 there. Both options keep the same district total.

The difference matters across Solmara. The district approach puts primary offerings in nine more settlements and gives 1,990 more potential pupils an option in their own settlement. Under the reference loads it can accommodate **1,703 fewer** potential pupils in the rainy-season test. Raise all loads by 20% and the district approach can accommodate **2,611 more**. Larger schools in fewer places and smaller catchments answer different needs. Neither calculation establishes how many children attend school.

## Read the comparison

These results use the 1 January 2026 population scenario, seed 2026, and the [G2 reference](REFERENCE.md). Only the named sites have authored locations. The two complete layouts are hypothetical and retain those sites. Every additional offering is a count at a settlement, without a building, site address or enrolment list.

| Level and layout | Offerings | Settlements | Demand in the same settlement | Dry fit | Rainy fit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Primary, named examples | 7 | 6 | 11,146 | 1,568 | 1,568 |
| Primary, national load | 620 | 250 | 131,306 | 128,590 | 127,552 |
| Primary, district load | 620 | 259 | 133,296 | 127,048 | 125,849 |
| Secondary, named examples | 3 | 3 | 22,434 | 1,175 | 1,141 |
| Secondary, national load | 242 | 139 | 90,330 | 99,347 | 96,427 |
| Secondary, district load | 242 | 139 | 90,289 | 99,291 | 96,086 |

**Fit** is the largest number the model can match to its assumed capacity. It allows a match in the home settlement or across a regional walk of at most 60 minutes between settlement centres. It tests all eligible destinations, including those across district lines. It cannot establish an hour’s walk from home to school. The named examples represent a small selection of the inventory. Subtracting their fit from national demand would give a misleading shortage.

**Try a shorter regional walk.** At the reference load in rain, the secondary layout based on district demand fits 341 fewer pupils than the national-size layout with 60 minutes to walk. With only 30 minutes it fits 61 more, 89,241 compared with 89,180. The same potential schools stay in place. The regional limit affects only travel between settlements, so it leaves the largest unknown untouched, the time from the front door to a school within the same place. Open [Schools](data/population/Population.html#view=schools&school=secondary) and change the regional walk to 30, 45 or 60 minutes.

**Pyr Village** shows why grade matters. [Pyr Island School](data/country/services.csv) (`SC-005`) teaches primary and lower secondary. It contributes once to each level, with no upper-secondary capacity. The foot network cannot cross the ferry channel. In both complete layouts the model places a separate hypothetical full secondary offering in Pyr Village. This leaves the named school unchanged. Carrowen Harbour Primary (`SC-006`) counts once even though it has two entrances and can serve as an emergency shelter.

## Build the demand

The [school assumptions](COUNTRY.md#why-these-numbers) give the target participation rates. The synthetic population supplies the age distribution of each settlement. Age bands stand in for grades.

| Ages | Residents | Assumed participation | Demand |
| --- | ---: | ---: | ---: |
| 6–11, primary | 143,108 | 97% | 138,815 |
| 12–14, lower secondary | 72,143 | 80% | 57,714 |
| 15–17, upper secondary | 70,081 | 80% | 56,065 |

Round each national band once and assign whole counts to settlements by largest remainder, breaking ties by place ID. The [story households](data/country/people.csv) are already in the population. Local counts allow for incoming pupil P-003, primary pupils P-007, P-008 and P-015, lower-secondary pupil P-011 and school leaver P-017. The model makes no new person-to-school links. Birthdays, grade repetition, migration, participation differences and changes during the year are outside the scenario.

## Locate the offerings and test capacity

1. **Keep the district inventory fixed.** G2 `district_supply` reserves all seven primary and three secondary examples across nine named sites. The remaining 613 primary and 239 secondary offerings have no fixed location. A combined school can teach at both levels, so adding the two inventories does not give a count of buildings.
2. **Choose a working school size for placement.** The `national_load` alternative uses 224 primary pupils, or 235 in each secondary band. The `planned` alternative divides each district’s demand in each band by its offerings teaching that band, rounding up. Every hypothetical secondary offering teaches both bands.
3. **Place one offering at a time.** Start by drawing down demand around the reserved schools in place-ID order. For each additional offering, prefer the settlement that could take the largest remaining demand up to its working size. Count local demand first, then other settlements in the district within 60 minutes on foot in the rains, nearest first. Break ties by remaining local demand, then by original local demand per offering after adding one, then place ID. Repeat until the district quota is met. This greedy procedure tests a possible layout. It does not find a national optimum.
4. **Hold each layout fixed across seasons.** Read the bidirectional `net_edges` walking times in [the national GeoPackage](data/reference/solmara.gpkg), excluding ferry legs and missing costs. Route between the 415 `net_stops` place centres. Compare named and hypothetical options at the same resolution. Report the nearest settlement with the appropriate grade band before considering capacity.
5. **Compare like with like.** For every layout and season, test the same national loads. At the reference load, one primary offering has 224 places, one full secondary offering has 470 and Pyr’s lower-secondary offering has 235. At 80% and 120%, round per band and offering to 179 or 269 primary and 188 or 282 per secondary band. A maximum-flow calculation lets competing origins use alternative destinations, with separate limits by age band. The count is an upper bound under those rules. It does not predict actual school choices, travel times or attendance.

The 60-minute screen and the load range are scenario choices. The reference loads come from national averages. There are no measured classroom sizes, staff rosters or grade-specific seat counts. The model also lacks child-specific speeds, school buses, boarding, admission rules, escort arrangements and routes inside candidate settlements. Even where a school is known, the centre and school differ. G2 `service_access` gives 7.5 minutes in the dry season and 11.3 in the rains from the Pyr Village centre to `SC-005`. The settlement comparison records that journey as `same_place` with minutes left blank.

## Use the output

The [school module](scripts/population_schools.py) reads the population run’s `places.csv` and the read-only G2 package. It writes five files under the run’s `schools/` folder.

| File | How to use it |
| --- | --- |
| `places.csv` | Join on `place_id`. Compare `*_demand` with district-based `*_offerings`, the named subset `*_named` and the separate alternative `*_national_load`. All secondary offerings teach lower grades. Use `upper_offerings` and `upper_national_load` for the older band. |
| `districts.csv` | Join on `district_code`. Compare demand per offering with the benchmark total under the national loads. District totals do not account for travel between districts. |
| `named.csv` | Join on `site_id` and `level`. Nine named schools give ten rows. `lower_upper` identifies full secondary provision. |
| `access.csv` | Select one `layout` and `season`, then one `band` per origin. `same_place` has unknown local time. `within_60` and `over_60` refer only to walks between distinct centres. `no_walk_route` means the foot network cannot reach any qualifying centre. Never add counts across layouts or seasons. |
| `summary.json` | Read `primary` or `secondary`, then `walk`, layout and season. The four travel categories partition demand. `fit_low`, `fit_base` and `fit_high` are separate capacity tests on those same people. |

Run the [checks](tests/population_schools.py) from the atlas root with `uv run --no-project python -B tests/population_schools.py`. They use a separate proportional age fixture to exercise the model against all G2 settlements and district controls. The figures above use the population scenario, which has different local age distributions.

In `schools/summary.json` the fields `fit_base`, `fit_low` and `fit_high` use the 60-minute regional limit. For the shorter runs append `_30` or `_45` to those names. The row-level status in `schools/access.csv` always uses 60 minutes.
