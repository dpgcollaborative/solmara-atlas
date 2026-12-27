# Solmara physical geography

**Solmara Atlas 2026.5** is the canonical physical geography of this fictional country. It retains the boundaries, administrative history, place identifiers, coordinates and census allocations of 1 January 2026. The 2026.4 source layers remain available for comparison. All terrain, structures and service conditions are synthetic.

## Explore the country

Open `Solmara-3D.html` in the field kit, or `miniature/index.html` in the web bundle or source checkout. Both work offline with a WebGL 2 browser. In **Highlands**, choose the volcanic chain, eastern cirque, Marindi Valley or West Coast Road. The same menu contains 415 places and 99 rivers. Select Marindi River, trace it through Lake Indara, then compare dry and rainy channels. Drag to orbit, Shift-drag to pan and scroll to zoom. **Earlier** restores 2026.4. **Current** shows 2026.5. **Mobile** distinguishes places without an estimate from known gaps.

Open `solmara-terrain.qgz` beside its GeoPackage and seven TIFFs. In the QGIS download they are inside `geography/`. Use the themes **Terrain**, **Drainage**, **Rainy access**, **Mobile · original** and **Mobile · terrain**. Try the **Archipelago**, **Orvan highlands** and **Pyr crossing** bookmarks. The **Solmara** print layout includes the elevation key and scale. The project was checked in QGIS 4.4 with 30 layers drawn from 21 vector tables and seven grids.

## Run a closure scenario

The Python 3.10+ example reads the physical GeoPackage and changes no files. The field kit places the script and package together. In the QGIS download substitute `scripts/simulate_access.py` and `geography/solmara.gpkg` in these commands. In the source checkout the package is `data/geography/solmara.gpkg`. The top-level service map uses a separate file with the same base name.

```sh
python3 simulate_access.py solmara.gpkg ST-0516 ST-0649 --mode road --season dry
python3 simulate_access.py solmara.gpkg ST-0516 ST-0649 --mode road --season dry --close TC-TN--44476558_-7200000
python3 simulate_access.py solmara.gpkg ST-0904 ST-0271 --mode foot --season dry --close TC-TN-45642585_10920552
python3 simulate_access.py solmara.gpkg ST-0739 ST-0271 --mode ferry --season rainy --directions
```

| Example | Simulated result |
| --- | --- |
| Marindi to Navaro by road | 170.361 km in 205.61 minutes. Closing the Island Road bridge adds 9.974 km and 24.62 minutes. |
| Orvan to Carrowen Harbour | The footbridge closure removes the mapped walk. |
| Pyr Village to Carrowen Harbour | One rainy-season crossing with a 65-minute wait, about 370 minutes in total. |
| Osnor to Lydessa | The rainy scenario closes the West Coast Road to vehicles. People can still walk. |

With `--directions`, the result includes ordered steps. Use `edge_id` to look up each line in `transport_edges`. Draw its coordinates backwards for `direction = reverse`. Each step records the mode, departure wait, speed, distance, duration and elapsed minutes. A crossing ID marks a crossing reached at the end of a step. Unnamed links retain their identifiers. There is no turn restriction catalogue, street address geocoder or spoken guidance.

For an independent calculation, put the directory containing `qgis_network.py` on the QGIS Python console path and pass the physical package. The same object can answer many requests for one mode, season and optional closure.

```python
from qgis_network import RegionalNetwork
network = RegionalNetwork("/path/to/geography/solmara.gpkg", mode="ferry", season="rainy")
trip = network.route("ST-0739", "ST-0271")
print(trip["minutes"], trip["steps"])
```

QGIS uses its native shortest-path implementation. Both routers minimise minutes. The command-line tool breaks ties by distance and wait. A tied route can therefore differ. A single ferry is required in ferry mode. The terminal approach and waiting time are included.

For a map comparison, drag the supplied `Solmara-scenarios.geojson` into QGIS. Select by feature ID to compare the normal Marindi route with the bridge detour, or filter by origin and season for the Orvan and Pyr journeys. The six lines follow the ordered network edges and terminate at the seats. Travel time is in minutes and distance is in kilometres.

The ticket office is a 70 m walk from the Carrowen landing. A foot-enabled approach permits a stop before the town centre. The example chooses the fastest permitted route between regional seats. Ferry mode requires one crossing, uses vehicles on open roads and walks the remaining land links. The speeds and waits are authored scenarios. The calculation does not model traffic, slope-dependent pace, schedules, queues or a final street address. Edor and Corga are outside the regional network. An absent path means there is no mapped connection for the selected mode.

**The 08:00 journeys use the regional model.** Orvan takes 358 minutes on foot in the dry season and 534 in the rains. Pyr takes 239 and 370 minutes including 25 and 65 minutes waiting. Both estimates stop at Carrowen Harbour's settlement anchor. HF-004 is shown at its separate address about 1.1 km inland. Use the facility matrix for door-to-door comparisons. The earlier view retains the earlier estimates.

## Coordinate and measurement conventions

- The GeoPackage and GeoTIFFs use WGS 84, EPSG:4326. Coordinates are longitude then latitude. The project displays WGS 84 / UTM zone 44S, EPSG:32744. Use the projected CRS for metric overlays. Model lengths use local kilometres with 109.45 km per degree of longitude and 110.61 km per degree of latitude.
- The 361 × 361 raster sample grid is centred on 79.6° E, 10.4° S. Its angular spacings correspond to nominal 400 m samples. Row zero is north, column zero is west. The zero-based cell address is `row * 361 + column`. NoData is −9999. Keep categorical grids on the original lattice and use nearest-neighbour sampling. Recompute receivers if the elevation grid is resampled.
- Heights are metres relative to fictional mean sea level. The DEM contains land and level inland water. Ocean is NoData. The viewer refines the visible waterline using the vector shore polygons. The viewer exaggerates relief 3.8 times and adds a small model base. QGIS hillshade uses 1.6 times the vertical scale. Neither display treatment enters the elevation TIFF.
- Grid-cell area is a nominal 0.16 km². Vector shorelines remain the source for exact coast and administrative overlays. Shore triangles supporting coastal settlements add 54 grid samples relative to the centre-in-polygon mask. Narrow promontories, wharves and mouths can differ by one cell. Do not infer parcel slopes, coastal flood exposure, safe building sites or road design limits from these data.

## Layer guide

Use the keys below in joins. GeoPackage row numbers are storage details. Keep IDs with the dataset version. Cell-based IDs and coordinate-based crossing IDs may change if a later terrain revision moves a junction.

| Layer | Interpretation |
| --- | --- |
| adm0, adm1, adm2, adm3 | Original country, four provinces, 12 districts and 66 communes. Join each child’s parent_code to its parent’s admin_code, then seat_id to places.place_id. |
| islands, places | Original three shore polygons and 415 gazetteer locations with source populations. The 66 ST- seats are transport anchors. LC- localities have no inferred regional links. elevation_m is interpolated, while basin_id and mobile use the nearest sample. Population totals belong to communities and must not be assigned to one exposed pixel. |
| services, communities | 70 illustrative service addresses and 33 authored community profiles. Join settlementId to place_id. Facility power and connectivity are distinct from outdoor reception. |
| summits, contours | Original summit anchors, their nearest model cells and 100 m contour lines. The three peaks are 2,470 m north, 3,000 m central and 2,410 m south. |
| farm_plots, landcover.tif | The 844 fields cover 36.57 km². The display flag selects 782 for the miniature. Land cover combines settlement presence, fields, exposure, slope and elevation. The grid classes are listed in catalog.json. No crop yield, soils or surveyed vegetation are implied. |
| elevation.tif, contributing_area.tif | Conditioned elevation and total contributing area at each cell in nominal km², including the cell itself. |
| flow_direction.tif, outlet.tif, basin_outlets | Clockwise receiver codes 1 east, 2 southeast, 3 south, 4 southwest, 5 west, 6 northwest, 7 north and 8 northeast. Prefix the outlet integer with BAS- to join basin_id. All 1,668 receiving sea cells are present, including small areas with direct coastal runoff. |
| water_nodes, water_reaches, lakes | Join from_id and to_id to node_id. Geometry runs downstream. The 332 river reaches split at junctions. There are 223 perennial and 109 intermittent reaches. Nine level lake_link features lead through the two lakes. The mouths are the first receiving sea samples. Filter kind=river for stream length. |
| rivers | All 99 names retain their source_id. Join source_id to water_reaches.river_id and order by river_seq to trace an entire named course. Six of these steps traverse lakes. See RIVERS.md for former courses, changed outlets and the name register. |
| transport_nodes, transport_edges | 232 nodes and 237 edges. Use node_id with from_node and to_node. length_m and bidirectional describe movement. Six dry/rainy eligibility fields distinguish road, foot and combined ferry travel. Each has a matching _kmh field giving effective speed. A zero marks an unavailable mode. The catalogue includes the travel assumptions. kind=ferry identifies sailings. source_layer and source_fid refer to roads, ferry_routes or streets. Eight generated connectors have neither. |
| crossings, street_crossings | 120 regional road bridges, ten footbridges and two causeways. node_id joins the transport graph. reach_id joins streams for bridges. The three local crossings are on Osnor school path, Navaro Civic Street and Navaro Hospital Road. Geometry alone does not permit transfers. |
| masts, mobile_atlas.tif, mobile.tif | 24 community sites and five illustrative infill sites. Service codes are 0 unknown, 1 no service, 2 calls and SMS, 3 patchy 4G and 4 reliable 4G. The Atlas grid samples 26 scenario areas with community precedence at South Cape. The current grid limits reception by terrain and caps it at the authored level. Of the 415 places, 211 have no estimate and 67 have no signal. |

The regional graph includes ferry approaches and the Davesa shore path. The facility graph also includes neighbourhood streets and walking approaches to services and homes. Its 554 edges support 21,000 comparisons. The usual maximum for an approach is 400 m. AG-003 allows 410 m to retain access after realignment. Household and stall locations need their own local survey scale.

## Why the islands look this way

Solmara adapts Weytes, Nor and Pyr from [Azgaar's map fixture](https://github.com/Azgaar/Fantasy-Map-Generator/blob/3b2435b730cc2b8aba381cf331e845b0067b3251/tests/fixtures/1.112.1.map). The Atlas set the scale and location, named the places and established the country data. The real islands below informed design choices. No measured elevations, population counts or coverage predictions were transplanted.

- **Réunion.** [BRGM's geological description](https://rgf.brgm.fr/fr/actualite/article/notice-de-carte-geologique-des-cirques-du-massif-du-piton-des-neiges-ile-de) describes steep amphitheatres with narrow river exits. [Réunion National Park's Mafate guide](https://randotectec.reunion-parcnational.fr/itineraire/boucle-des-ilets-du-bas-mafate/) connects inhabited terraces by trails and crossings. Solmara uses an open eastern cirque with a surviving spur, branching ravines and small benches beneath the five roadless villages. This is a designed relief surface without an eruption history or geological age model.
- **Trade winds and cultivation.** [Météo-France](https://meteofrance.re/fr/climat/pluviometrie-et-temperatures-la-reunion) describes windward rainfall and drier leeward districts. The [Mauritius land management plan](https://lda.govmu.org/lda/wp-content/uploads/2025/08/MD235%20AdaptAction-Mauritius-LDMP%20%28D5.1%29Vol1.pdf#page=76) describes catchments and irrigation. The model keeps Marindi's irrigated western plain and weights eastern and southeastern catchments more heavily when selecting channels. This does not assign rainfall volumes or imply an irrigation water balance.
- **Comoros.** [UNEP's island comparison](https://open.unep.org/docs/gef/PIF/5694_PIF.pdf#page=4) illustrates differences in permanent surface water across volcanic islands. Small catchments on Pyr have intermittent channels. Nor has no mapped perennial stream. Permeability has not been measured or simulated.
- **Fiji, Samoa and Vanuatu.** [Fiji's footbridge example](https://www.fiji.gov.fj/new-footcrossing-brings-safer-daily-journeys-for-marou-villagers/) and [universal service programme](https://taf.org.fj/universal-service-obligation/) informed pedestrian crossings and uneven service along remote corridors. [Samoa's census](https://sbs.gov.ws/documents/census/2021/Census-2021-Final-Report_221122_051222.pdf#page=10) distinguishes the capital, surrounding corridor and rural regions. The Atlas uses Vanuatu as a service-delivery reference. [Vanuatu's regulator](https://www.trbr.vu/telecom-industry/universal-access/coverage/mobile-and-broadband-coverage) also describes terrain shadows. These comparisons support retaining local network gaps and distinct communities.
- **Mapping conventions.** The [USGS hydro-flattening reference](https://www.usgs.gov/ngp-standards-and-specifications/lidar-base-specification-appendix-2-hydro-flattening-reference) distinguishes level lakes from continuous downhill drainage and flow beneath bridges. The [USGS hydrography dictionary](https://www.usgs.gov/ngp-standards-and-specifications/national-hydrography-dataset-nhd-data-dictionary-feature-classes) informed explicit reach identifiers and direction. The [OGC GeoPackage](https://www.ogc.org/standards/geopackage/) keeps related vector layers together. These choices do not imply survey certification.

## Model assumptions

The elevation model starts with 1,752 Atlas elevation samples. Control lines connect the three summit cells to spurs and saddles. Coherent variation breaks up the slopes. A narrow taper forms the coast. Settlement benches blend with the new surface without moving the sites. The DEM resolves broad landforms, not individual homes. The 3D view uses illustrative clusters where detailed roof groups are absent.

Drainage is conditioned by a priority flood from the sea, with limited incision, a second routing pass and a single spill point per lake. Each cell has one receiver along a permitted downslope edge or diagonal. Lake links may be level. The stream network uses contributing area plus 45 explicit headwater cells. All 47,696 active samples reach a sea outlet. Use flow_direction.tif for the intended routing, especially across flat water. An independent algorithm on rounded elevations can select a different spill cell. Dry and rainy layers select channel persistence. A flood, erosion or landslide simulation would also need time series, soils, infiltration, channel sections and hydraulic structures.

Regional road fitting penalises steep sections, lateral displacement and awkward water crossings while retaining junctions. Grade preferences are illustrative. Bridges are inferred at crossings. A real road inventory would need widths, load limits, deck heights, surface condition and surveyed positions.

The outdoor mobile example uses 30 m masts, 1.5 m receivers, a representative 900 MHz carrier and a dominant-obstruction approximation from [ITU-R P.526](https://www.itu.int/rec/R-REC-P.526/en). Clear-path category ranges of 6, 11 and 16 km are fictional. The terrain can reduce service between the anchors. Buildings, traffic, power, weather, backhaul and measured link budgets are absent.

## Rebuild from the Atlas checkout

Run the following from the source checkout with QGIS Python, GDAL utilities, SQLite and Node on PATH. The first command builds and tests in a temporary directory, then installs the validated products. Use `--check` to leave the checkout unchanged. Close GIS projects before updating. See DATA.md for the full input list.

```sh
python3 -B scripts/rebuild_geography.py
python3 -B tests/simulate_access.py data/geography/solmara.gpkg
node --test tests/*.js tests/test_river_names.mjs
node tests/miniature.mjs
```

The optional `node scripts/bundle_miniature.mjs Solmara-3D.html` bundles all scripts and credits in a new file. Its return link points to the companion offline map at `web/index.html`.

For new 3D scenes, load the data scripts in the order used in `miniature/index.html`. Call `solmaraModel(solmara, solmaraHeights, true)` for the current model or pass false for the earlier surface. `grid.project([lon,lat])` returns local kilometres east and south of the origin. Use `grid.elevation(x,z)` for unexaggerated metres and `grid.height(x,z)` only for matching the tabletop viewer.

Atlas and viewer under Apache 2.0. See the accompanying licence, Azgaar notice and [Solmara Atlas provenance](https://github.com/dpgcollaborative/solmara-atlas/blob/main/PROVENANCE.md). The single-file viewer includes the Three.js MIT notice.
