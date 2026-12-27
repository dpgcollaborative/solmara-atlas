# How much does the age estimate depend on the model?

**In Orvan, plan for a range.** The baseline puts 167 children aged 6–11 in the village. Eight runs of the same model give 147 to 188. Every run keeps Orvan at 1,020 residents and uses the same homes. A school planner could test whether a proposed classroom still works at the upper end. The counts describe residents of school age. [School participation and capacity](POPULATION-SCHOOLS.md) require separate assumptions.

All 24 runs describe **1 January 2026** in fictional Solmara. The [G2 reference](REFERENCE.md) fixes 415 settlements and the sizes and locations of 313,233 households. The [24 named residents](data/country/people.csv) keep their ages and homes. The model distributes the remaining ages among those households. Each run counts 1,318,200 residents.

## What changes?

Each model uses the same eight random seeds, numbered 2026 to 2033. These numbers identify repeatable draws on the same date. P1 uses the base model with seed 2026. A range reports the smallest and largest counts seen in eight draws. It carries no confidence level and does not cover every possible outcome.

| Model | Input that changes | Ages 6–11 nationwide | Ages 12–17 nationwide | Residents aged 65+ in one-person households |
| --- | --- | ---: | ---: | ---: |
| Base | Only the random draw | 143,108 | 142,224 | 5,158–5,384 |
| Timor-Leste age pattern | Relative numbers at each age within five fixed groups | 140,849 | 143,758 | 5,167–5,367 |
| Weaker zone weights | Each zone weight moves halfway towards 18 births per thousand | 143,108 | 142,224 | 5,167–5,383 |

Every model fixes the national counts under five at 116,312 and aged 65 or older at 91,283. Local counts can change even when a national total stays fixed.

**Age pattern.** The [population inputs](data/population-inputs/profile.json) include relative counts from the [2022 Timor-Leste census](https://timor-leste.unfpa.org/sites/default/files/pub-pdf/final-main-report_tlphc-census_2022.pdf#page=105). Apply these within ages 0–4, 5–9, 10–14, 15–17 and 18–19 separately. Each group keeps its Solmara total. Ages 5, 6, 11 and 12 can shift within their groups, so the two school-age totals change. The comparison borrows no household locations, enrolment rates or family relationships.

**Zone weights.** The [age allocator](scripts/population_ages.py) uses household size and each zone's birth rate to influence where children live. The weaker alternative moves the remote highland weight from 27 to 22.5 and the metropolitan weight from 15 to 16.5. It leaves household sizes, national ages and the separate [annual registration exercise](POPULATION-REGISTRATION.md) unchanged.

| Area and age group | Base range | Weaker zone weights |
| --- | ---: | ---: |
| Remote highlands, under five | 1,601–1,752 | 1,501–1,582 |
| Remote highlands, aged 65+ | 652–701 | 728–811 |
| Navaro city, ages 6–11 | 18,960–19,444 | 21,000–21,346 |

For each example the gap between the models survives all eight draws. A local age count would help choose the zone weights. Repeating the same assumption with more seeds alone cannot settle that choice. Even with the same seed, changing the inputs can change later draws. Compare groups of residents across models. A household member number cannot track a person between them.

## Who lives in a small household?

The [Mauritius census atlas, table 3](https://statsmauritius.govmu.org/Documents/Census_and_Surveys/Census2022/HPC_AR_Vol4_Atlas_Yr22-041225.pdf#page=17) reports that 12.4% of private households in 2022 had one person. The [ageing report, table 3](https://statsmauritius.govmu.org/Documents/Census_and_Surveys/Census2022/HPC_AR_Vol6_Population_Ageing_Yr22_191126.pdf#page=16) counts people aged 60 and over. Of 242,010 people in that table, 28,111 lived alone and 54,976 lived with a spouse only. The tables use different denominators. They suggest allowing older adults to appear more often in small households. Solmara uses its own age distribution, its own household sizes and a threshold of 65.

The model reserves the one-person households before drawing adults for homes with children. Otherwise, concentrating the first two adults around the same ages leaves very few people in their thirties available to live alone. The following assumptions apply to all three models.

- Draw an age for each unassigned one-person household using the available population at each age times a relative weight. The weights at ages 18, 25, 45, 55, 65, 80 and 100+ are 1, 7, 8, 12, 36, 65 and 25. Interpolate between them. The weights are fictional and carry no percentage interpretation.
- Give each home with children at least one adult 16 or more years older than the oldest child. Usually draw the age gap from 17 to 42 years, reducing it when the children's ages span several years. In 3.5% of draws, allow a skipped generation by proposing an age 45 to 60 years above the youngest child.
- In homes with children and another available adult slot, a 55% draw places the second adult within 11 years of the first. In homes with exactly two adults and no children, a 30% draw uses the small-household weights for one adult and the same 11-year interval for the other. When a proposed age is exhausted, use the nearest available compatible age. Shuffle the remaining ages among open slots. Age proximity establishes no family relationship.

## What living alone means here

P1 counts **5,200 of 91,283 residents aged 65+** as the only member of their household. Among those 5,200 people, 2,304 share an entrance with another household, including 149 who share a dwelling. In Marindi, the 70-year-old in `HH-1194213` and the four members of `HH-1194215` occupy the same unit, `U-D-0516-10654-1`. The household count alone cannot establish whether someone is physically alone, socially isolated or needs care.

Of the 415 settlements, 106 have a zero count in P1 and 178 have a zero in at least one base draw. **71 places have no one-person household in A4**, including 30 of the 47 remote highland settlements. Those 71 stay at zero across all eight draws. Changing ages alone can never put a lone household member there. To plan outreach, check the household roster and local care arrangements before ruling out a visit.

## Read or reproduce the comparison

In the population package, `sensitivity/places.csv`, `districts.csv`, `zones.csv` and `national.csv` give separate views of the same population. Join by `place_id`, `district_code` or `zone`. The measures are `age0_4`, `age6_11`, `age12_17`, `age65_plus` and `alone65`. The last is a subset of `age65_plus`.

- A plain field such as `age6_11` is the P1 count. Append `_timor` or `_weak` for the alternative with seed 2026.
- Append `_min` or `_max` to any of those fields for its eight-run range. For example, `age6_11_weak_max` is the largest count under weaker weights.
- `runs.csv` gives the count for each `level`, `key`, `model` and `seed`. Select one level, model and seed before adding rows. To compare a new group of places, sum them within each run first. Adding their separate minima or maxima can give a combination that never occurred.
- `summary.json` records the national comparison, assumptions, seeds and G2 manifest digest.

To reproduce from the Atlas source root, set `PEOPLE_STAGE` to a working directory containing the P1 `places.csv` and no existing `sensitivity/` folder. The builder checks the reference and replays the baseline before writing the comparison.

```sh
mise exec -- uv run --no-project python -B scripts/population_sensitivity.py "$PEOPLE_STAGE"
mise exec -- uv run --no-project python -B tests/population_sensitivity.py "$PEOPLE_STAGE"
```
