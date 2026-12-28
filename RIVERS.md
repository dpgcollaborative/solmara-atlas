# The rivers of Solmara

The 99 river names in Atlas 2026.4 now follow the downhill paths of the islands. The names and source identifiers are unchanged. Of these paths, 86 reach the sea, ten end at a confluence and three enter a lake. A name can span several reaches. Tributaries stop where they meet the receiving river.

## Find a river on the map

Open the physical GeoPackage at `geography/solmara.gpkg` in the QGIS download or `data/geography/solmara.gpkg` in the source checkout. In the field kit it sits beside the terrain project. Select a row in `rivers` by `name` or `source_id`. To follow Marindi River from its headwater through Lake Indara to the coast, join the reaches by river ID and read them in sequence.

```sql
SELECT river_seq, reach_id, from_id, to_id, kind, season, length_km
FROM water_reaches
WHERE river_id = 278
ORDER BY river_seq
```

For channel maps and stream lengths, use `water_reaches` with `kind = 'river'`. Use `season = 'perennial'` for the illustrative dry season. The 332 river reaches also include unnamed tributaries. Nine level `lake_link` reaches record connections across open water. The named paths include 132 channel reaches and six lake links, each assigned once. At a bridge, join `crossings.reach_id` to `water_reaches.reach_id`.

The name register in [river-names.json](data/source/river-names.json) gives the start and end cells on the 361-column drainage grid. The cell number is the zero-based row times 361 plus the zero-based column. The model includes 45 head cells that the national channel threshold would omit, including seasonal gullies on the western coast. They follow the same downhill receivers. No extra runoff is added. Seasonal persistence is illustrative.

## How the main rivers changed

All 13 primary names follow the channel serving their former coastal outlet. The largest mouth displacement is 1.09 km on Ulman. Upstream, divides determine how much of a former course can still reach that coast.

| Name | Source ID | Former length, km | Current path, km | Mouth shift, km |
| --- | ---: | ---: | ---: | ---: |
| Anvela River | 81 | 13.77 | 12.36 | 0.32 |
| Ulman | 94 | 11.67 | 12.53 | 1.09 |
| Garek | 101 | 14.09 | 11.31 | 0.18 |
| Havek | 118 | 14.11 | 18.88 | 0.29 |
| Nesan | 126 | 26.25 | 16.79 | 0.56 |
| Dorur | 127 | 11.63 | 12.03 | 0.11 |
| Lindur | 157 | 10.83 | 13.36 | 0.16 |
| Brenna River | 158 | 17.46 | 16.48 | 0.35 |
| Varga | 199 | 14.14 | 8.12 | 0.08 |
| Belan | 241 | 11.56 | 9.16 | 0.47 |
| Marindi River | 278 | 11.35 | 8.83 | 0.32 |
| Navaro River | 313 | 21.93 | 6.48 | 0.36 |
| Dunva | 316 | 13.56 | 14.46 | 0.13 |

- **Marindi and Brenna.** The river name continues across each lake. Marindi passes south of the market, crosses Lake Indara, then receives Osen. Brenna follows the eastern inflow and northwestern outflow of Lake Brenna. The lake links account for 2.00 km of Marindi and 6.40 km of Brenna. Subtract `link_km` from `length_km` for the length of the named open channels.
- **Navaro and Torek.** The upper part of the former Navaro valley now drains north and its middle section drains southeast. The name stays at the east coast outlet. Torek joins the northbound drainage. This changes its receiving basin.
- **Ylor and Garem.** The Ylor turns north before reaching the coast. A spur separates Garem, which now has its own mouth. Garem and Torek are the only two names that no longer drain to the same basin as their former parent river.
- **Nesan and Varga.** The new divides shorten both rivers. Nesan's head shifts 9.10 km, the largest change in the register. Its western headwaters now drain towards Havek. Varga's mouth remains beside Havek.

## Compare a path with the earlier line

Join `source_id` to the original `rivers` layer in [the 2026.4 GeoPackage](data/source/solmara-2026.4.gpkg). `source_basin` is the old parent river identifier. `basin_id` is the current receiving sea cell, shared with the drainage layers. The fields `source_km`, `head_shift_km` and `end_shift_km` use the local model distances. The endpoint may be a confluence or an inlet.

The export samples each original segment at intervals of at most 200 m. `support_pct` is the share of the old length within 800 m of the named path. It measures proximity in one direction. For example, an extended headwater can retain 100% of an old line. The register records explicit decisions about which valley or outlet keeps each name. The score describes those choices after assignment.

At least 70% support gives `assignment = 'retained'` for 68 names. The other 31 are `realigned`, with the reason in `note`. The least similar courses are Vesan (5.0%), Murna (5.8%) and Golyr (22.6%). Each occupies a nearby valley, and all three mouths lie within 1.3 km of the former outlet. These are decisions about fictional geography at a nominal 400 m grid spacing.

In the full source checkout, run `node --test tests/test_river_names.mjs` with GDAL's `ogr2ogr` on PATH to check the source identities, path geometry, drainage families and named outlets.
