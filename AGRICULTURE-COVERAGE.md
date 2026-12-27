# Where Solmara has mapped fields

**Start in Osnor.** Orra and Aurin Salvane grow beans. In a later scenario Orra delivers
beans to the cooperative on 7 April 2026. It sends them to Marindi the next day. The Atlas
has a collection point in Osnor and no mapped outline for the family’s hillside
plot. A search that starts with mapped fields alone would miss this farm.

## Reading the coverage files

`coverage/places.csv` keeps all 415 settlements. Look up `ST-0325` for Osnor
and `ST-0692` for Odrena, where a store distributes seed and collects
vegetables. Neither service identifies the plots its customers cultivate.

| Columns | Source and interpretation |
| --- | --- |
| `place_id`, name, type, zone, commune, district, residents, households | The 1 January 2026 population snapshot, 2026.8-P2. These are counts of all residents and households in each settlement. |
| `zone_livelihoods` | Broad livelihood descriptions preserved in 2026.8-I1. A zone can contain several activities. |
| `i1_profile`, `i1_activities` | I1 proposes a scenario for each settlement. The pipe separates options. For example, Osnor’s `example:beans` refers to the Salvane story and `candidate:garden` to a possible activity. Examples may refer to a household, site or proposal. Check the original I1 activity evidence before assuming a business operates. |
| `fields`, `area_ha` | Count and sum of mapped outlines grouped here for orientation. The area is the sum of recorded hectares to eight decimal places. Rounding each outline first can produce a small difference from a total calculated from the original geometry. |
| `candidates` | Outlines without a review flag in `land/fields.csv`. This screen cannot establish suitability, irrigation, tenure or production. |
| `coverage` | `mapped-context` means at least one nearby outline was grouped here. `no-mapped-field` means none was grouped here. A zero in either count gives no information about how many people farm. |

The 844 cropland outlines are confined to Marindi Valley. The land inventory
assigns each outline to the commune containing its largest share, then finds
the nearest settlement centre within that commune from a point inside that
share. The coverage table counts the whole outline once. For area inside a
boundary, use the intersected pieces from the land inventory. The nearest
settlement does not identify a farmer’s home.

`coverage/summary.json` records the input digests and the mapped and unmapped
place totals. The join uses `place_id` and checks the P2 and I1 place details.
It uses only aggregate population data. I1 contributes 21 profiles and 1,609
activity options, including 21 examples and 1,588 candidates. These options
provide no estimate of the number of workers, farms or livestock keepers.

## What to collect next

In the irrigated belt, ask separately about rice and vegetables. In rural
smallholder areas, include rain-fed roots, spices, tea and livestock. Leave
room for coconut and mixed farming on the coast, household gardens on outer
islands, and small livestock and gardens in the highlands and at town edges.
Solmara’s rains run from November to April. Record actual crop dates and water
sources for each season. No crop, animal species or yield follows from a zone.

Sri Lanka’s [agriculture architecture, pages 85–86](https://agrimin.gov.lk/wp-content/uploads/2026/01/SL-GAEA_V1.3.pdf#page=85)
describes separate farmer, paddy and non-paddy records. Its [statistical
abstract](https://www.statistics.gov.lk/abstract2025/chapter5) explains how
seasonal paddy parcel listings and sampled yields serve different purposes.
For paddy, estimated tonnes equal net harvested hectares multiplied by yield
in kilograms per net hectare and divided by 1,000. A mapped polygon alone
supplies neither input. Record the area basis for [other seasonal crops](https://www.statistics.gov.lk/Agriculture/StaticalInformation/SeasonalCrops)
and distinguish [livestock keepers, animal counts and output](https://www.statistics.gov.lk/Agriculture/StaticalInformation/LivestockStatistics).
Solmara borrows these distinctions without importing Sri Lankan yields, seasons,
coverage rates or legal rules.
