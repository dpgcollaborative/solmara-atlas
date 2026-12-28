# Where do age and hospital access overlap?

**Compare Orvan with Navaro.** In Orvan, all 130 children under five and all 42 residents aged 65 or older face a rainy-season journey of more than an hour to hospital. In Navaro the proportions are smaller, yet the same journey affects 3,798 children under five and 4,410 older residents. The first comparison shows how concentrated the difficulty is. The second helps estimate the number of people an outreach service might need to reach.

These are results from **2026.8-P1**, a synthetic population for 1 January 2026 on the [G2 reference geography](REFERENCE.md). Solmara, the households and the service scenarios are fictional.

## Explore the maps

Keep [Population.qgz](data/population/Population.qgz) and [Population.gpkg](data/population/Population.gpkg) together. The pair works offline without the rest of the atlas. Open the project in QGIS, choose a map theme in the Layers panel or open the corresponding print layout. Use the **Archipelago**, **Orvan**, **Navaro** and **Pyr Village** bookmarks to change scale. Enable map tips to inspect age, travel, school and registration counts.

| Theme | What the map counts | National total |
| --- | --- | ---: |
| Children | Residents younger than 18 | 425,397 |
| Older residents | Residents aged 65 or older | 91,283 |
| Hospital access | Residents more than 60 minutes from a mapped hospital in the rains | 779,023 |

Circles show counts at the usual settlement of residence. Grey circles mean zero. Colour fills show the percentage of each commune's residents in the selected group. Each theme uses its own thresholds. The percentages use summed counts divided by summed residents, so small villages and large cities contribute in proportion to their population. A shaded commune can contain extensive uninhabited terrain.

## Reuse the layers

The four spatially indexed layers preserve the geometry and codes from [solmara.gpkg](data/reference/solmara.gpkg). Coordinates are in EPSG:4326. The project displays them in EPSG:32744 for local measurements in metres. Identify each row by its code. Names can repeat across places and administrative levels.

| Layer | Features | Join key | G2 geometry |
| --- | ---: | --- | --- |
| `places` | 415 points | `place_id` | `places` |
| `communes` | 66 multipolygons | `commune_code` | `adm3.admin_code` |
| `districts` | 12 multipolygons | `district_code` | `adm2.admin_code` |
| `provinces` | 4 multipolygons | `province_code` | `adm1.admin_code` |

Choose one layer per total. Each covers the same 1,318,200 residents and 313,233 households. Each row records `edition`, `reference` and `as_of`. Boundaries aggregate settlements by administrative code. The layers contain no household or door identifiers.

| Fields | Interpretation |
| --- | --- |
| `age0_4`, `age0_17`, `age6_11`, `age12_14`, `age15_17`, `age12_17`, `age18_plus`, `age65_plus` | Ages in completed years. Bands overlap. Age five falls outside the preschool and school demand bands. Check [sensitivity to age assumptions](POPULATION-SENSITIVITY.md) before interpreting small differences. |
| `living_alone`, `alone65`, `homes_with_children`, `homes_with_older`, `homes_both` | One-person households, the subset aged 65+, households with children under 18, those with someone aged 65+, and those with both age groups. |
| `births`, `registered_by_one`, `missed_by_one`, `under5_unregistered`, `adults_without_card` | [Registration scenario](POPULATION-REGISTRATION.md). Annual birth flows and the existing population without a document are separate measures. |
| `primary_demand`, `secondary_demand`, `*_offerings`, `*_named`, `*_national_load` | [School scenario](POPULATION-SCHOOLS.md). Potential pupils, district-based offering counts, named subset and a separate national-load alternative. Hypothetical offerings have no site coordinates. |
| `dry60`, `rainy60`, `dry120`, `rainy120` | Residents within the specified minutes using mixed travel to one of five mapped hospitals. The 60-minute group is included in the 120-minute group. `*_foot*` uses walking only and `*_pyr*` suspends ferry FR-02. `*_cut` counts residents without a route under that scenario. |
| `rainy_over60`, `age0_4_rainy_over60`, `age65_plus_rainy_over60` | Over an hour in rain for all ages, under-fives and people aged 65+. The two age-specific counts use the joint age and route records at occupied entrances. Nationally these are 71,504 and 51,389. |
| `lost_hour`, `pyr_cut` | Residents within an hour in dry conditions who exceed it in rain, and those who lose the rainy hospital route when FR-02 stops. |
| `coast100`, `coast100_rainy_over60` | Residents at buildings in the +100 cm ocean-connected coastal screen and the subset already beyond an hour in rain. The screen leaves travel times unchanged. The other thresholds are +25, +50, +200 and +300 cm. |
| `number_unknown`, `unknown_grade`, `known_steps` | Residents with unknown house-number status, missing walk gradient or recorded steps. Descriptive addresses may still work. Zero recorded steps cannot establish step-free access. |

The hospital model starts at occupied entrances and includes walking and ferry waits. It excludes time waiting for care. The 539,177 residents within an hour in rain and the 779,023 beyond it partition the same population. Keep these full-door results separate from weighted estimates and trips from settlement centres.

## Rebuild and check

Use the [GIS environment](NATIONAL.md) with QGIS Python, GDAL and matching PROJ resources. Set `OUT` to an unsealed P1 staging directory with `places.csv`, `registration/places.csv`, `schools/places.csv`, `access/places.csv` and `access/cells.csv`. The [builder](scripts/population_project.py) runs once per process with a temporary QGIS profile and refuses to replace either output. From the atlas root, run

```sh
QT_QPA_PLATFORM=offscreen uv run --no-project "$QGIS_PYTHON" -B scripts/population_project.py data/reference "$OUT"
QT_QPA_PLATFORM=offscreen uv run --no-project "$QGIS_PYTHON" -B tests/population_project.py "$OUT"
```

The [test](tests/population_project.py) compares every geometry and count against the inputs, then moves the pair to an isolated directory and renders all three themes and sheets. Add `--views "$VIEWS"` to save the print previews in a separate directory. QGIS generates project identifiers and save metadata, so compare layers, figures and rendered views across rebuilds. For data and archive checks alone, use `uv run --no-project python -B tests/population_project.py "$OUT" --data-only`.
