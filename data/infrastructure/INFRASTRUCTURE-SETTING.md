# What does the livelihood zone miss?

**Start in Osnor.** Its growers' collection point `AG-001` is part of the bean trade story (`COUNTRY.md` in the Atlas source). The nearest illustrated field is 57 km from the village. That tells us how far the map extends. The field generator (`scripts/valley_fields.py` in the Atlas source) clipped the demonstration belt to Marindi district. It never tried to map the farms supplying Osnor.

[Settlement context](setting/places.csv) preserves all 415 G2 place IDs, nine livelihood zones, 313,233 households and 1,318,200 residents. Join on `place_id`. Four of the 66 communes contain more than one zone, so a commune-wide replacement would change some labels. No screen below assigns an occupation, crop or employer to anyone.

## Where to try a different story

| Example | What the geography adds |
| --- | --- |
| Odrena · `ST-0692` | The authored irrigation store `AG-002` describes collection beside a canal. Odrena sits 180 m from the sea, 2.14 km from a mapped river and 1.36 km from the closest field. Its 2 km circle contains 101.20 ha of drawn cropland. Ask about the canal supply and season before proposing an irrigated crop. |
| Davesa · `ST-0526` | An irrigated-farming label coexists with a centre only 7 m from the coast and 12.83 km from the valley polygons. Consider a coastal trading story alongside farming. |
| Varen · `ST-0014` | The packing house `AG-003` grades produce and provides cold storage. It is a concrete industry example in an industrial-port zone. A port label alone cannot establish a freight terminal. |
| Osnor · `ST-0325` | Lydessa is nearest by distance and takes 42 minutes in dry weather. In rain the quickest town is South Cape at 141 minutes. A different town wins by rainy travel time than by straight distance at 66 settlements. |
| Neren · `LC-010304-03` | A remote-highland label persists at 61 m elevation. Its rainy journey to town takes 138 minutes. Remoteness and height convey different things. |
| Calvera · `ST-0544` | This coastal-fishing village of 5,419 is also within an eight-minute rainy regional trip of a town. A commuting or retail story could fit. There is no measured commute flow. |

## Audit thresholds

The [sensitivity table](setting/sensitivity.csv) varies one threshold per row. The counts below are places. Flags overlap and 143 places have at least one. A flag calls for checking a story against the local situation. It is never a rule to change the inherited zone.

| Flag and test | Thresholds | Places in the same order |
| --- | --- | --- |
| `inland_fishing` · coastal-fishing farther than the stated distance from the sea | 1 / 2 / 5 km | 65 / 33 / 7 |
| `inland_port` · industrial-port farther than that distance | 1 / 2 / 5 km | 7 / 5 / 0 |
| `irrigation_unmapped` · irrigated-farming farther than the stated distance from a mapped field | 1 / 2 / 3 km | 13 / 10 / 9 |
| `valley_overlap` · another zone at or within that distance | 1 / 2 / 3 km | 6 / 7 / 10 |
| `urban_fringe` · a non-town outside peri-urban and metropolitan zones, with its quickest rainy town at most 5 km straight away and reachable within the time | 15 / 30 / 60 min | 12 / 21 / 38 |
| `peri_urban_slow` · peri-urban farther by rainy travel time | 15 / 30 / 60 min | 36 / 27 / 15 |
| `low_highland` · remote-highland lower than the stated height | 150 / 300 / 600 m | 6 / 12 / 27 |
| `market_town_slow` · market-town zone farther by rainy travel time from any town | 30 / 60 / 120 min | 47 / 35 / 19 |

The middle thresholds are display choices. Population makes a difference. Of 109 coastal-fishing places, 33 centres sit over 2 km inland, representing 25,764 of 193,592 residents. Just 532 live in the seven places over 5 km away. Check both place and resident counts.

## Reading the measures

- **Land use.** Project G2 `places` and all 844 `farm_plots` to WGS 84 / UTM 44S (EPSG:32744). Find the shortest centre-to-polygon distance and intersect the combined field footprint with circles of 500, 1,000, 2,000 and 3,000 m. Each circle uses 256 straight segments. Include all fields regardless of the map's display switch. `farm_id` identifies the nearest drawn polygon, including for distant places. The 3,656.74 ha footprint includes an authored riverside parcel. The field colours and areas cannot establish crop, yield, tenure, holding size, water access or employment.
- **Area overlap.** Sixteen places have some mapped cropland within 2 km. Adding their individual overlaps gives 6,444.16 ha because the same fields recur. Taking the union of the circles first gives 3,633.67 ha. The [summary](setting/summary.json) reports these unique areas per radius. A small overlap, such as 0.83 ha for Sela, may lie across a boundary or channel.
- **Terrain and climate.** C3 supplies distance to the sea excluding lakes, to mapped river lines, centre elevation, percentage grade from 100 m terrain, and synthetic 1991–2020 annual, dry (May–October) and wet rainfall in millimetres. The [zone table](setting/zones.csv) gives unweighted settlement medians. For example remote-highland centres have a median 374 mm of dry-season rain and 2.41% grade, against 212 mm and 0.39% for irrigated-farming. A centre can be level above a gorge. These samples cannot establish field slope, soil, irrigation demand, water availability or a traversable route.
- **Travel.** `road_m` measures straight distance to a dual-season vehicle leg on a main road, local road or causeway. `urban_m` measures the nearest of 13 towns, market towns or port cities by centre. The dry and rainy IDs instead minimise G2 mixed regional travel between stops, including ferry waits. `urban_rainy_m` gives straight distance to the rainy winner. Only Marindi's regional stop differs appreciably from its centre, by 41 m. A town trip of zero means the origin is a town. Removing both passenger ferries isolates all 12 outer-island places from the town network. The six `hub_ids` are G2 economy and transport service examples in the same place. They omit most businesses.
- **Household context.** The counts `rainy60` and `rainy_foot60` come from P1's inhabited entrances to five named hospitals within one hour using mixed travel and walking respectively. `coast100` counts residents in the +100 cm ocean-connected screen. It does not count people within 100 m of shore. None of these counts estimates access to work.

[Samoa's Agriculture Survey](https://www.sbs.gov.ws/agriculture-survey/) asks separately about land, crops, fisheries, labour and income. That separation is useful for keeping mixed livelihoods possible. [Mauritius's irrigation projects](https://ia.govmu.org/ia/?page_id=798) record the scheme, area, planters and crop mix. Solmara lacks that evidence even where a field is drawn. [EU and OECD urban-area methods](https://www.oecd.org/content/dam/oecd/en/publications/reports/2019/12/the-eu-oecd-definition-of-a-functional-urban-area_cef4a128/d58cb34d-en.pdf#page=8) use commuting patterns. Our travel screen can suggest a settlement for review but cannot supply those flows or delineate a labour market.

With QGIS Python, its matching PROJ data and Shapely 2, run the builder (`scripts/infrastructure_setting.py` in the Atlas source) and tests (`tests/infrastructure_setting.py` in the Atlas source) from the atlas root. Use an existing staging folder without a `setting/` directory.

```sh
"$QGIS_PYTHON" -B scripts/infrastructure_setting.py "$STAGE"
"$QGIS_PYTHON" -B tests/infrastructure_setting.py
```
