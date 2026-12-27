# Solmara on foot

[Open the offline map](data/mobility/index.html) · [QGIS project](data/mobility/Mobility.qgz) · [Country studies and design references](MOBILITY-SOURCES.md)

**M1 is a six-place experiment on the sealed 2026.8-G2 geography.** It follows 47,925 registered doors serving 84,972 households and 317,005 fictional residents. It asks which part of a trip limits access and what might change if one specific piece of infrastructure were improved. It cannot certify accessibility, predict anyone’s travel, dispatch a team or establish eligibility for a service.

## Try it in five minutes

Open `index.html` in a recent browser with the extracted folder intact. No server, internet connection or installation is required. The map opens at Lower Mango House in Orvan. Switch between **Today** and **Proposal**, then change the profile to walking. The staircase stays in place. A longer approach beside it can shorten a journey that otherwise takes a detour around the block.

Choose **See steps** for an elevation section at equal scales. **Locate work** centres the proposed intervention, even when your journey goes elsewhere. The timeline along the bottom shows the vertical profile, with horizontal distance measured along the modelled travel surface. Click the profile to locate a segment. **Inspect links** gives the matching GIS numbers. **Find barrier** shows the first link with the worst outcome on the displayed alignment. A broken red trace illustrates a blockage. It has no travel time.

Choose a door by address, ID or roof. Select the destination, weather and travel profile. Reverse the trip to compare the climb home. Use the plus and minus buttons or arrow keys on the map. A bookmark preserves the selection. **Use example** restores the settlement’s initial exercise.

| Settlement and key | Try this comparison | What the model leaves out |
|---|---|---|
| Orvan · ST-0904 | At the garden steps, compare a six-riser flight and a proposed side route. From D-0904-100808, an assisted chair trip falls from 102 to 53 seconds. | Help is still needed on the approach. There is no assumption of a helper at the door. |
| Tamva · LC-040305-05 | Seven doors average 28.9 m to G2 contact. Follow the continuing 7.83 km trail to its far junction. Close about 40 m in a storm, then test a retained section. | The slide location and successful stabilisation are hypothetical. Other unmapped trails and waiting for repairs are excluded. |
| Arnyr · ST-0905 | Compare the visiting clinic’s 60 mm entrance lip with a regraded 1.47 m approach. Switch to the upper garden landing as a control. | Passage at the entrance says nothing about visiting hours, treatment or interior movement. |
| Pyr Village · ST-0739 | Change the 32 m jetty deck from a 0.76 m pinch point to 1.55 m with rails. Try the storm after renewal. | The closure remains. Boarding, tide, the vessel and the ferry journey are outside the graph. |
| Marindi · ST-0516 | Take D-0516-10584, 4 Orchard Lane, to the south door of MK-001. Test a dropped kerb at the 98 mm lip. | The market interior and Stall 12 are beyond the endpoint. The walking solver can choose a different alignment from the playable street scene. |
| Navaro · ST-0649 | Compare drainage and a widened 0.72 m entrance at the welfare office with the unchanged referral hospital. | A possible flooded entrance is a local stress test. It is not a forecast for the city. |

## Read the comparison correctly

Every column assigns **one hypothetical travel profile to every resident’s door**. The totals are population coverage under a test condition. They do not estimate how many residents use a wheelchair, have a disability or will seek assistance. An address with no residents can be a destination. Weighted national origins, people at work and potential visitors are never added to the residential totals.

Each journey uses the least restrictive available outcome, then the fastest path within that class. A slower independent path beats a faster path needing help. The solver searches three successively broader networks and retains each entire predecessor tree, so changing route class midway cannot corrupt the reported journey. Profiles and weather use symmetric access limits but direction-sensitive effort. For trips back from a destination, upward and downward costs switch. The comparison table therefore works in either direction. Time comparisons in the files run from door to destination.

| Map label | File value | How to use it |
|---|---|---|
| Unassisted | accessible | No additional constraint for that hypothetical profile, including any team already specified. |
| Needs help | assistance | The time assumes the additional help is available immediately. |
| Unknown | unknown | An optimistic time can be computed but at least one decision depends on missing or uncertain evidence. Exclude from confirmed reach. |
| Blocked | blocked | No feasible or unresolved path exists under these rules. The query returns null travel time and no route geometry. |

For a dry manual wheelchair trip to Orvan’s upper landing, the proposal shortens same-category trips for 764 residents requiring help by roughly 9 to 49 seconds. The 48 additional residents with shorter optimistic times remain unresolved. Nobody changes access class. By contrast, the Tamva storm closes the only mapped trail for all 45 residents in the walking scenario. With the retained section, 43 have a modelled trip and two remain unresolved. These comparisons separate restored access, time saved and missing evidence.

## Reuse the data

- [Doors](data/mobility/doors.csv) contains one row per G2 door for each place’s opening exercise, joined by `place_id`, `door_id` and `building_id`. Check the profile and weather before comparing places. `g2_contact_m` follows the effective G2 first mile, independent of the chosen M1 route. Empty time means blocked. Unknown times are optimistic.
- [Scenarios](data/mobility/scenarios.csv) contains 576 population comparisons across six places, two targets, eight profiles, three weather conditions and two layouts. Values are people. `target` is local and zero-based. `proposal=0` means today and `1` means the alternative.
- [Paired changes](data/mobility/paired.csv) compares the same doors in 288 cases. `now_feasible` moves from blocked or unknown into either accessible or assisted. The assisted-to-unassisted count is separate. Faster and slower require the same resolved class on both sides and a difference exceeding one millisecond. Losses and increased assistance are separate columns.
- [GeoPackage](data/mobility/mobility.gpkg) uses EPSG:32744 in metres. Open the QGIS project alongside it. Use the six spatial bookmarks and the two map themes to switch layouts. `links` joins to queries by `place_id` and `edge_index` or `id`. Node numbers are local to the pilot. Use G2 IDs for cross-edition joins. `doors`, `destinations`, `step_edges` and `landings` preserve the spatial relationships. The 339,419 link records include alternatives. Filter `phase IN (0,1)` for the baseline or `phase IN (0,2)` for the proposal before routing or measuring totals.
- [Terrain notes](data/mobility/terrain/terrain.json) accompany six one-kilometre study patches with 2 m grid spacing. They record parent inputs, deltas and edge blending. Two metres describes the synthetic grid spacing, not the accuracy of the elevation data. Regional context and areas beyond these patches use the underlying models.
- Navaro’s detailed patch covers the referral hospital. The welfare office sits outside it. The offline map shows regional terrain there and the QGIS bookmark has a plain background.
- [Travel rules](data/mobility/rules.js) records the thresholds and coefficients. Profiles are `walk`, `rest`, `chair`, `crutches`, `pushchair`, `outreach`, `produce` and `stretcher`. The latter three represent carrying supplies, carrying produce and a stretcher team. Weather values are `dry`, `rain` and `storm`.

### Query without QGIS

The extracted package includes the Python engine. Use Python 3.11 or newer with NumPy, SciPy and pyproj installed. From the directory containing `index.html`, run the following to generate an assisted-trip GeoJSON feature or a JSON report explaining the trail closure.

```sh
python -B simulation/mobility_query.py . ST-0904 D-0904-100808 --profile chair --proposal --geojson
python -B simulation/mobility_query.py . LC-040305-05 D-040305-05-100067 --profile walk --weather storm
```

Add `--target 1` to choose the second destination or `--return-trip` for the leg from the destination to the door. GeoJSON uses longitude and latitude. A same-door trip gives a point. A blocked trip gives null geometry and may list barriers found on one diagnostic trace. For sensitivity runs, load a copy of the JSON settings using `mobility_query.read_rules`, modify the copy in memory and pass it to `mobility_query.route`. Keep the shipped results and their assumptions together.

### How the graph was made

The horizontal source is G2 with A4 walks, H3 roof attributes and the regional walking network. The first door-to-gate segment is private. Other walkers cannot route through a home. Shared walk tails and paths are noded on a millimetre grid with a 12 mm coincidence tolerance. Shared sections beyond gates are assumed open to pedestrians. That assumption needs field checking. No national private approach or ferry is added. Ten market approaches end at their first recorded kerb contact. The six pilots contain no S1 stepped homes. Indoor risers are excluded.

The solver checks mapped watercourse intersections against G2 crossing points within 5 cm. It never jumps to a path across a river. This checks centrelines only. Bank widths, exact bridge deck edges and the limits of a playable 3D crop can make a scene less permissive. Near a crossing, verify the full width of the approach before using a route operationally.

Orvan, Tamva and Arnyr use up to 2 m between grade samples on ordinary paths and gate walks. Other shared approaches are split at 12 m or less, with separate door links. Constructed flights, ramps and landings have explicit dimensions. Terrain, cut and fill, private gate clearances, handrails, step counts, thresholds, surfaces, drainage and closure responses are model assumptions. A slope alone never creates a staircase. The three garden flights have six, four and seven risers respectively. The Orvan side route keeps the stairs, adds 1.8 m end sections, two 8.3 m runs at about 4.82% and a level return. Pyr uses an explicit 1.60 m deck elevation over water.

Shared paths are assumed continuous except where steps are specified. The model does not read an unsurveyed zero as proof. One in thirteen by numeric ID among eligible unnumbered doors is tested with unknown width and stair status. This reproducible sensitivity sample has no empirical prevalence interpretation. Ten Navaro doors serving 100 residents retain unknown grades at their gate despite interpolated terrain. Clear widths were conservatively capped on 1,034 links at twice the distance to the nearest other structure. Walls, furniture, pedestrian conflict, rest seats and turn envelopes remain unverified.

Lengths follow the sloping segment or the horizontal stair run plus vertical rise. Grades are signed percentages in the stored direction. Reversing negates the grade. Time combines profile speed, directional effort, seconds per exterior riser, surface and weather, and any distance-based rest allowance. On flagged segments, rain makes passage uncertain and storm closes the segment. Unflagged links receive movement penalties but are not automatically closed. A proposed repair only changes the named local links.

| Link field | Interpretation |
|---|---|
| `surface` | 0 unknown, 1 firm, 2 gravel, 3 earth, 4 loose |
| `steps` | −1 unknown, 0 assumed continuous, positive values count exterior risers |
| `handrail` | −1 unknown, 0 absent, 1 present |
| `barrier` | −1 unknown, 0 none, 1 flood, 2 landslide, 3 both |
| `width_m`, `grade_pct`, `crossfall_pct` | Missing values remain null. The width is the assumed usable corridor. |
| `source_id` | Source lane, regional edge or door where available. Shared unnamed walk tails can have no unique source. |

## Rebuild in the Atlas checkout

Use the project’s QGIS Python environment with GDAL, PyQGIS, NumPy, SciPy, Pillow, pyproj and Shapely. The sealed G2 reference, both finer national elevation tiles and the Atlas scripts must be present. Choose a new output directory. The builder checks the current pointer and input hashes. QGIS runs with isolated settings. No existing package is updated.

```sh
python -B scripts/mobility_build.py build NEW_FOLDER
python -B scripts/mobility_build.py verify NEW_FOLDER
python -B tests/mobility_package.py NEW_FOLDER
python -B tests/mobility_query.py NEW_FOLDER
```

Use the scripts directory on the Python import path when running the relocated QGIS test. The browser test takes the package directory and a directory for previews, with `SOLMARA_PLAYWRIGHT` pointing to the installed Playwright module. `SHA256SUMS` covers the delivered files. Always compare an external digest if the integrity of the manifest itself matters. Save edited GIS projects and scenario outputs elsewhere.
