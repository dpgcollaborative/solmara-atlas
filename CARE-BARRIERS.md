# Which river crossings affect the one-hour estimate?

The [hospital study](CARE.md) gives mapped roads and paths priority over channel barriers. This keeps roads along a river connected. It can also let a traveller cross the river away from a mapped bridge.

On the 100 m travel grid, **458 steps** between adjacent cell centres intersect a mapped channel. **88 steps** lie more than 200 m from the nearest mapped crossing. Removing all 88 in both directions reduces the number of people within an hour of a named hospital in rainy weather from **531,007 to 522,804** with walking and vehicles available. The same 18,594 residents still lack a land route.

## Where the estimate changes

These are the nine places where fewer residents qualify in that comparison. Travel starts at [weighted residential points](HOMES.md). Each column counts residents, before any bed allocation.

| Place | District | Reference | Screened | Fewer within an hour |
| --- | --- | ---: | ---: | ---: |
| Solera | Vestrel | 3,830 | 819 | 3,011 |
| Alvindi | Vestrel | 2,228 | 122 | 2,106 |
| Estora | Marindi | 1,894 | 1,088 | 806 |
| Lindara | Ovasse | 740 | 0 | 740 |
| Narur | Marindi | 1,532 | 873 | 659 |
| Davesa | Marindi | 2,794 | 2,412 | 382 |
| Ravale | Marindi | 881 | 678 | 203 |
| Strenga | Marindi | 16,800 | 16,628 | 172 |
| Levina | Marindi | 216 | 92 | 124 |

Lindara illustrates the difference between time and connectivity. All 740 residents who qualified now take longer than an hour. They still have a route. The screen says nothing about whether an actual bridge exists or whether a road is safe to use. Several steps can represent a single crossing. Removing steps together cannot tell us which one caused a particular delay.

## Inspect the evidence

- Draw [steps.csv](data/studies/barriers/steps.csv) as lines from `x1,y1` to `x2,y2` in metres in WGS 84 / UTM zone 44S (EPSG:32744). Filter on `flagged = 1`. The two parts of `step_id` identify zero-based rows and columns on [the national visibility grid](data/national/visibility.tif), starting in the northwest corner. Each pair appears once. Steps can be traversed in either direction.
- Join `crossing_id` to `net_crossings.id` in [the national GeoPackage](data/national/national.gpkg). `distance_m` gives the shortest distance from anywhere on the straight step to that crossing point. Ties use the first ID in ascending order. The closest crossing can serve another stream.
- Join [places.csv](data/studies/barriers/places.csv) to `places.place_id` using `place_id`. It includes all 415 places for the five named hospitals in rainy drive mode. `loss` is `reference` minus `screened`. The reference equals `homes_within_hour` in the matching [AccessMod rows](data/studies/care/places.csv).
- Read [audit.json](data/studies/barriers/audit.json) for all eight combinations of layout, season and mode, including counts with no land route. The six input fingerprints use paths relative to the Atlas root.

## How to reproduce it

Use the [national build environment](NATIONAL.md#rebuild) from the Atlas root. Choose a new output directory. Both commands work offline with the published study files.

```sh
python -B scripts/care_barriers.py NEW_DIRECTORY
python -B tests/care_barriers.py NEW_DIRECTORY
```

The [script](scripts/care_barriers.py) reuses the terrain, cell speeds, barriers and origin sampling from the hospital study. It reconstructs the eight-neighbour travel graph in SciPy, using the slope in the direction of travel towards a hospital. Before screening each scenario it checks centre status, centre minutes at published precision, residents within 60 minutes from home and residents without a land route against the AccessMod tables. The calculation stops on a mismatch. Both layouts exclude ferries.

The script tests straight steps for intersection with the vector lines in `water_reaches`, including touches. A step meeting multiple lines counts once. A 165 m search buffer covers the longest step (about 141 m). The 200 m screening distance allows two cell widths for differences in alignment. It is a modelling choice. A step exactly 200 m away stays open. Distances are compared before rounding.

Only the flagged steps change. The script runs the shortest-path calculation again in SciPy and leaves the original AccessMod outputs unchanged. The screen may remove a legitimate connection or retain an unintended shortcut near another crossing. Use it to decide where to inspect the map more closely.
