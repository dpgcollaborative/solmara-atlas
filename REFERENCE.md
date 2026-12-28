# Solmara reference geography

[Open the atlas](data/reference/index.html) · [Find an entrance](data/reference/addresses/Addresses.html) · [Watch a settlement grow](data/reference/Growth.html) · [Compare layouts by settlement](data/reference/comparison.csv)

Use **2026.8-G2** for maps and simulations as of 1 January 2026. The 415 settlements contain 313,233 households and 1,318,200 residents. Solmara and all records are fictional. The provincial, district and commune boundaries remain fixed.

## Try three visits

1. Open [6 Orchard Lane](data/reference/addresses/Addresses.html#ST-0516/PR-007). Choose **Show path**. Visit [Stall 12](data/reference/addresses/Addresses.html#ST-0516/D-0516-10948/Stall%2012) and compare the market entrance with the stall. Walk the district in [Marindi](data/reference/explorer/index.html).
2. Open [Eastmere](data/reference/Growth.html#ST-0012/2026/B-0012-05456). Compare the Field A3 layout on the left with G2 on the right. Return to 2026 and follow the address link on a building. The five dates represent a simulated settlement history. Changes between two 2026 layouts do not establish that anyone moved.
3. In [Orvan](data/reference/Growth.html#ST-0904/2026), open **When a hamlet moves**. The [overnight exercise](data/reference/orvan-nights.csv) and [garden seasons](data/reference/orvan-gardens.csv) illustrate gaps in residence and agriculture records. They do not alter the population. Compare the [temporary shelter exercise](data/reference/addresses/Addresses.html#ST-0904/shelter/initial), which has no assigned occupants.

## Choose a source

| Question | File and key |
|---|---|
| Which files belong together? | [Reference](data/reference/reference.json) names the editions and core digests. [Inventory](data/reference/country.json) names the files and coordinate systems. [Catalogue](data/reference/catalog.json) lists national layers and joins. |
| Where is each household? | In [A4](data/reference/addresses/addresses.gpkg), join active `occupancy.unit_id` to `address_units.id`, then `door_id` to `doors.id`. Follow `building_id` to `structures.id`, then `parcel_id` to `lots.id`. Join `place_id` to `localities.id`. Keep six-digit postcodes as text. |
| What does the building look like? | Join [H3](data/reference/addresses/housing.gpkg) `homes.id` to A4 `structures.id`. The two files share 276,936 footprints, including stores. See [103 smaller Marindi plans](data/reference/floor-review.csv). The 48 m² per household target is a simulation assumption. |
| How do I reach it? | Join A4 `walks.door_id` and `gates.door_id` to the door. Join `walks.id` to `walk_id` in [effective walks](data/reference/walks/effective.csv.gz). Use its `edge_id`, `fraction` and `effective_m` for current trips. |
| What is the regional route? | [National G2](data/reference/solmara.gpkg) contains the regional network and services. Join `places.place_id` to A4 `localities.id`. A4 `source_id` links lots, structures and doors to corresponding national sample IDs when present. |
| How does terrain affect the approach? | [S1](data/reference/HILLSIDE.md) refines 26 terraces. Join on `building_id` or `walk_id`. The 13 split floors have internal steps, excluded from outdoor distances. |
| Who is exposed to a scenario? | [C3](data/reference/climate/Climate.html) uses occupied building centres for household weather and coastal screening. Its [storm journeys](data/reference/climate/storms/hospital.csv) begin at public stops. |
| What changed over time? | [Phases](data/reference/phases.csv) covers 415 places at five dates. Count each place once per date. Present occupancy cannot reconstruct past populations. |

Use one population estimate per analysis. The 16,326 weighted origins in [walk.csv](data/reference/walk.csv) represent the same people as the 252,263 door walks. The weighted estimate puts 535,826 residents within an hour of a hospital in the rainy season. The complete door model puts 539,177 within that hour. The two estimates answer the question at different spatial resolutions.

### Rehearse a simulation

From the extracted folder or `data/reference/`, the search needs standard Python. The route query also needs GDAL's Python bindings.

```sh
python3 -B addresses/address_search.py addresses/addresses.gpkg "MK-001 Stall 12"
python3 -B g2_transport.py solmara.gpkg HH-0000008 HF-002 --season rainy
```

Use `g2_transport.Router` for story trips. Five story homes now use `home_access` in place of their old regional approach. For a household location use A4 or `household_links`. Reading the inherited home points from `net_stops` gives the old locations. Keep the three transport modules together.

For all doors use [settlement results](data/reference/walks/places.csv) or the effective walks. The A4 line stores the full horizontal plan. Ten [Market Square contacts](data/reference/walks/market_joins.csv) use the first public kerb after the gate. Nine shorten the line. The 26 terrace approaches use their three-dimensional door-to-gate length. Grade samples use the 25 m Orvan tile and a 100 m grid elsewhere. Grades are unknown for walks serving 538 residents. Only known terrace steps enter the stair screen. A zero cannot establish step-free access. Thin lines show connected centrelines with no guarantee of width, permission or safety. One Marovel shelter approach passes about 16 cm from a lot.

### Read the comparison

[Comparison](data/reference/comparison.csv) pairs the same people and door IDs between the earlier field edition and G2. `changed_edges` counts doors that join a different public edge. `moved_yards` counts modelled sites. `changed_labels` counts doors with revised directions or addresses. Earlier wording is searchable. A label, a landmark or an entrance cannot prove residence or ownership.

| Residents within 60 minutes of a hospital | Field | G2 | Gained | Lost |
|---|---:|---:|---:|---:|
| Dry | 823,028 | 812,756 | 45,262 | 55,534 |
| Rainy | 549,522 | 539,177 | 58,717 | 69,062 |

Gained and lost count residents crossing the threshold in opposite directions. In Eastmere the rainy total rises by 174, while 4,732 gain and 4,558 lose access within the hour. The routes use a mixed journey with walking and ferry waits. These differences come from modelling the first part of the trip.

At +1 m the occupied-building estimate on ocean-connected low ground changes from 35,083 to 32,943 residents in 7,983 households at 32 places. Moving the G2 building sample by one grid cell gives a range of 7,681 to 71,945. This is a sensitivity test. It cannot predict damage. Three weighted points representing 32 people fall outside dry-cell coverage and remain unknown in the separate neighbourhood comparison.

## Verify a copy

Keep the directory intact. Run both checks from a clean extracted copy. The first checks the complete [manifest](data/reference/SHA256SUMS) and edition bindings. The second recounts the active population and reconciles the national and local records. The checks detect mixed or changed files. For an independent check compare the manifest digest with the one in the atlas pointer.

```sh
python3 -B verify_reference.py
python3 -B verify_country.py
```

Open [Field](data/reference/Field.qgz), [Addresses](data/reference/addresses/Addresses.qgz), [Housing](data/reference/addresses/Housing.qgz), [Climate](data/reference/climate/Climate.qgz), [Chart](data/reference/cartography/Chart.qgz) or [Studies](data/reference/Studies.qgz) in QGIS. Save edits and analysis outputs outside this copy. Use the layer CRS from the inventory and EPSG:32744 for local metric measurements.

## Use the shared selection

Start at [data/atlas.json](data/atlas.json). Resolve its paths relative to `data/`. In the checkout run `python3 -B scripts/reference_release.py current` before using a new local copy. For a simulation started from the repository root, resolve once and pass these paths through the run.

```python
from scripts.reference_release import resolve

root = resolve()
national = root / "solmara.gpkg"
register = root / "addresses" / "addresses.gpkg"
effective = root / "walks" / "effective.csv.gz"
```

The [source timeline](data/growth/national/Growth.html) preserves the earlier labels used to construct G2. Use [the current timeline](data/reference/Growth.html) to visit a door. The [field package](FIELD.md) and [original pilots](GROWTH.md) remain available for reproducing historical comparisons.

## Rebuild outside the checkout

Use the [growth GIS environment](GROWTH.md#rebuild-and-verify) with unpacked field, national terrain, G2, explorer and study inputs. Set `QGIS_PYTHON` to its Python executable and `WORK` to a new directory outside the checkout. The builder checks the G2 source hash, builds draft locations and walks, derives the national sample, binds the register to that national file and regenerates the local views. It leaves the shared selection alone.

```sh
uv run --no-project "$QGIS_PYTHON" -B scripts/reference_build.py "$WORK"
uv run --no-project "$QGIS_PYTHON" -B tests/reference_build.py "$WORK/reference"
```

The second command compares the reproduced results to the installed package. The comparison covers the population inventory, weighted and complete walk tables, seasonal journeys, settlement counts, climate exposures, timeline and district. GeoPackage creation times can vary, so each delivery has its own manifest.
