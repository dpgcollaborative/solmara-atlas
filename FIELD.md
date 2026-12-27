# Solmara field atlas 2026.8

Use the files together for new simulations. In the repository they are under `data/field/`. In the download they sit beside this guide. Unzip the whole folder and open `index.html` in a browser. No server, account or network is needed. The 3D district needs WebGL 2.

Solmara is fictional. This edition revises geography for the same 1 January 2026 population. It retains all 415 named places, the administrative hierarchy and boundaries, the 70 service IDs, 313,233 households and 1,318,200 residents. It is suitable for demonstrations and scenario analysis. The terrain, engineering works, addresses and travel times are synthetic.

## Three places to start

1. **Market Square**. Select **Show old lines** to see where roads crossed Marindi Market Hall. Choose **Full route**, switch to rain and expand **Directions from the household stop**. Compare walking with driving and walking. Use **Walk through Marindi in 3D** to follow the approach. The measured trip finishes at the south door. Stall 12 is inside. The ATM has a separate east entrance.
2. **Hillside homes**. Compare the natural ground with the proposed floor and stepped or sloping approach. Open a door in the register to see the plot and the onward connection to the road. The dashed section shows the original slope. Vertical scales vary between sites.
3. **Landmarks**. Choose an entrance to compare the original wording with the revised direction. Open the register and search using the old phrase. The dotted line gives orientation from a landmark. The access path determines travel time.

In QGIS open `Field.qgz` and pair each theme with the bookmark of the same name. The other projects cover national studies, addresses, housing, map linework and climate. Keep relative paths intact when copying the folder. Save edits in a separate working copy.

## What changed

### Streets and services

Nine connected legs form a 392 m public perimeter. Eleven old road and path segments were retired, six of which crossed the hall. Nineteen new segments include frontage connections and the pedestrian approaches. Neither a car route nor a utility main uses the interior of the hall. The new graph has 1,224 nodes, 1,280 edges, 498 stops and 173 crossings.

Marindi's place marker stays in the square. Its routing stop `ST-0516` is on River Road, 41 m away. The service IDs are unchanged. The hall marker `MK-001` stays at the building centre, 18 m north of its entrance. Use the door or network stop for arrival. The ATM marker `AT-002` moved 32.8 m from outside the square to the exterior door on the east wall, matching the address, service and climate layers. This changed its 100 m grid cell. Rechecking all 70 sites at five water levels left the 350 coastal screening results unchanged. Elvessa Corgan's household routing point is 10 m from the registered door at 4 Orchard Lane. The original stop lets the story, 3D playback and service table use the same starting point. Walking from there to the hall takes 11.5 minutes dry and 15.9 in rain over 709 m. The 825 m drive and walk takes 2.6 or 4.0 minutes. Parking, queues and time inside the building are excluded. The 3D drive ends at the perimeter.

The address register reconnects 59 approaches. Twelve meet the perimeter and eleven reach a usable kerb earlier than the end of the recorded path. Six represent 109 residents. Starting road travel at first contact saves about 18 seconds per resident in rain on those hospital journeys. `walks/market_joins.csv` records the joins and time differences.

### Sloping sites

The 26 homes retain their occupants, plots, coordinates and doors. A local level pad, cut and fill faces and a three-dimensional path to the gate replace the assumption that the floor follows a 25–32% hillside. Twelve approaches have a total of 97 risers. The site model covers 129 residents. It leaves the regional elevation grid unchanged.

The designs imply approximately 2,581 m³ of cut and 2,784 m³ of fill. Thirteen sites have a retaining edge above 3 m, including six above 4 m. The largest is 4.84 m. Review stability, drainage and access before using these as construction examples. A fine mesh interpolated from a 100 m grid does not provide survey accuracy. There is no soil, foundation or structural assessment.

### Inland directions

Of 240 fishing references, 72 in 36 settlements now describe tool sheds or drying racks. The remaining 168 refer to settlements within 2 km of the sea and below 100 m, or within 300 m of a lake. This is a rule at the settlement anchor. It does not infer a navigable river or verify a fishing business. The 884 revised directions retain their former wording as searchable aliases. Join on landmark and door IDs, never a phrase.

## Choose a population measure

All counts below refer to the same population. Never sum them. Travel times include modelled ferry waits where applicable.

| Hospital within an hour | Dry | Rainy | Starting point |
| --- | ---: | ---: | --- |
| Settlement network | 909,564 | 727,433 | Everyone at the settlement stop |
| Weighted sample in `Access.html` | 808,124 | 536,640 | 16,326 residential origins linked to doors |
| Complete register | 823,028 | 549,522 | Every registered approach with residents counted once |
| Complete register excluding known steps | 823,000 | 549,498 | Exclude any approach with mapped steps |

Use `walks/effective.csv.gz` for the complete register. Use `walks/places.csv` for settlement totals. The 252,263 approaches include non-residential destinations. The approach speed is 3 km/h dry and 2 km/h rainy. There is no extra penalty per riser. A known step affects 6,360 residents, many already beyond an hour. Grades remain unknown for 1,831 residents. Excluding known steps does not certify accessibility or search for an alternative. One sampled origin lacks a diagnostic elevation change in both seasons. It still has a measured route.

Walking alone excludes ferries and leaves 18,594 residents without a route. Suspending the Pyr ferry `FR-02` in mixed travel leaves 10,218 without a route. Blank times indicate no route. A different question in `Simulations.html` uses a directed 100 m land grid and hospital capacity. In rain it puts 531,007 within an hour before capacity constraints. The SciPy implementation reproduced the earlier AccessMod results on the original inputs before the roads were changed. The new run uses SciPy.

## Files for further work

| Use | Files |
| --- | --- |
| National geography, codes and network | `solmara.gpkg`, `catalog.json`, `changes.json`, `national_transport.py` |
| Service and outage scenarios | `Access.html`, `Crossings.html`, `Simulations.html`, `Studies.qgz`, `facility-travel.csv` |
| Market changes and trip geometry | `market/market.gpkg`, `market/journeys.json`, `explorer/index.html` |
| Door, household and housing geography | `addresses/Addresses.html`, `addresses/addresses.gpkg`, `addresses/housing.gpkg` |
| Landmarks, sites and approaches | `landmarks/landmarks.gpkg`, `terraces/terraces.gpkg`, `walks/market_joins.gpkg`, `walks/summary.json` |
| Refined linework and climate | `cartography/Linework.html`, `cartography/Simulations.html`, `climate/Climate.html`, `climate/terrain_review.csv` |

National lines use longitude and latitude. Local field layers use WGS 84 / UTM zone 44S (EPSG:32744) in metres. Read layer metadata before joining geometries. Use `net_edges`, `net_nodes`, `net_stops` and `net_crossings` for routing. The source transport layers and the old lines in the comparison are historical inputs. Use stable IDs instead of GeoPackage row numbers. National sample buildings and address-scale structures describe different levels of detail.

From the extracted folder, query a journey with Python 3.11 or newer and GDAL's Python bindings (`osgeo`). Run with `python -B` to avoid writing a bytecode cache into the verified folder.

```python
from pathlib import Path
from national_transport import Router

network = Router(Path("solmara.gpkg"))
trip = network.route("HH-0000001", "MK-001", "walk", "rainy")
print(trip["metres"], trip["minutes"])
```

The revised network drives the 21,000 story trip rows, service and storm scenarios, closure comparisons and all eight market journeys. The study also recalculates power, fibre and water corridors. Six EPANET 2.3.5 runs retain 98 tank locations. Three mains were retired and five added. At Marindi the peak-day scenario now falls below the assumed 15 m threshold for 10 h 40 min, up 70 minutes. See `studies/water/pipe_crosswalk.csv` and `studies/water/audit.json`. This is a supply scenario. It does not establish a service standard.

The regional drainage, terrain, weather, shoreline and radio inputs are unchanged. The design has no local hydrodynamic or radio propagation run for individual terraces. Climate access and the disposition of the 26 sites use the revised edition. Earlier standalone stories, the country map, historical viewers and editions 2026.6 and 2026.7 remain available as separate snapshots.

## Reproduce and verify

The chain is 2026.7 → 2026.8 → 2026.8-A3 → 2026.8-H2, with climate 2026.8-C2. The package records its inputs in `release.json` and its file digests in `SHA256SUMS`. From the extracted folder run `shasum -a 256 -c SHA256SUMS`. The catalog also records logical digests for 75 national layers and 154 relationships. Previously generated editions remain inputs to the build. Do not mix their underlying files with this edition.

In the Atlas checkout run the following with uv and a configured QGIS Python environment. The build requires GDAL, PyQGIS, NumPy, SciPy, NetworkX, pyproj and Shapely. Set `QGIS_PYTHON` to the QGIS Python executable. The EPANET step uses its own pinned uv environment. Choose unused output paths.

```sh
uv run --no-project python scripts/field_release.py verify data/field --source
uv run --no-project python scripts/field_release.py build new-field --qgis-python "$QGIS_PYTHON"
uv run --no-project python scripts/field_release.py bundle new-field Solmara-2026.8.zip
```

Compare logical layer digests and results across builds. GeoPackage headers, QGIS projects and ZIP timestamps can differ. The script refuses to replace an edition or an existing archive.
