# Read the infrastructure maps in QGIS

Open **Infrastructure.qgz** with **Infrastructure.gpkg** alongside it. This offline pair contains the fictional 2026.8-I1 service scenario on the G2 islands, roads, rivers and settlements. The population counts come from P1. Choose a theme in the Layers panel or open the print layout with the same name. Bookmarks change the extent separately.

| Theme | What to inspect |
| --- | --- |
| 01 · Cash near home | Compare the colour of each commune with the dots for individual settlements. Colour shows the share of residents who live in a settlement with a candidate withdrawal point. Count distinct doors, so a branch and its ATM contribute one host. The measure includes all ages and assumes working services on Tuesday morning. It cannot establish a particular person's journey, account compatibility or cash availability. |
| 02 · Dry markets | Trace the example loads from collection areas to the receiving markets. Among the 44 markets only Marindi Market Hall has a named entrance. Other markers use settlement centres. Timed routes can include walking and ferry waits. |
| 03 · Rainy markets | Select **Pyr Village** and inspect the sailing. Compare the arrival window with the dry sheet. Several consignments can share a road. Use Identify Features or the attribute table to compare all overlapping journeys. A route meeting its cut-off does not confirm a freight service. |
| 04 · Marindi doors | Use the **Marindi** bookmark to see the hall and its ATM at separate entrances. The centre marker groups 41 services with unknown addresses. It does not locate those facilities inside the square. A4 lanes and building outlines provide context in Marindi only. |

The other bookmarks are **Archipelago**, **Navaro** and **Orvan**. Named entrances and commercial candidates appear when zoomed in past 1:90,000 on the door theme. Turn on map tips to inspect the operator, assumed schedule and location basis. Opening days start with Monday as 1. Empty hours remain unknown.

## Count records at the right level

- `sites` contains 2,393 records. The 70 named entrances retain their G2 locations. Another 1,136 records share 1,029 candidate shop or office doors. The 1,187 remaining records use 276 settlement centres. Inspect **All sites · overlapping records** for the full table regardless of scale. Distinct symbols can overlap.
- `offerings` is an attribute table. Join it to `sites` by `site_id` to count 2,394 offerings. Pyr Island School contributes a primary and a secondary offering. Filter `district_control=1` for the 2,334 planned offerings. Retain text identifiers.
- `places` holds 415 points with resident, adult, site and offer counts. In `communes`, divide `local_cash` by `residents` for the share displayed on the map. No travel threshold is implied. See the [banking assumptions](INFRASTRUCTURE-BANKS.md).
- `supply` holds 10 market runs in each of two seasons. Filter by `run` and `season`. Each part is one actual G2 edge in journey order. Individual parts retain their original digitising direction. Match the pipe-separated `edge_ids` to `network.id`. Do not infer travel direction from vertex order.
- National geometries use WGS 84, EPSG:4326. The map and both Marindi detail layers use WGS 84 / UTM zone 44S, EPSG:32744. The Marindi layers retain A4 geometry and IDs without household records.

## Rebuild and check

Use QGIS Python with matching GDAL and PROJ resources (`NATIONAL.md` in the Atlas source). Set `OUT` to an unsealed I1 stage containing `sites.csv`, `offerings.csv` and `markets/supply.csv`. The builder refuses to replace either GIS file. From the source root run

```sh
QT_QPA_PLATFORM=offscreen uv run --no-project "$QGIS_PYTHON" -B scripts/infrastructure_project.py data/reference data/population "$OUT"
QT_QPA_PLATFORM=offscreen uv run --no-project "$QGIS_PYTHON" -B tests/infrastructure_project.py "$OUT"
```

Add `--views "$VIEWS"` to the test to export the four print previews. Use `--rebuild` to regenerate a temporary pair from the three tables. Checks compare coordinates, market route geometry and service counts, then move just the two files and reopen, label and render the maps. Generated QGIS file identifiers can change across rebuilds.
