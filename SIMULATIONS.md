# Solmara simulations · 2026.8-G2

**Start at the two Island Road bridges.** Open [interrupted journeys](data/reference/Simulations.html#routes/expanded). Both ferries and 16 crossings are paused. Try reopening the western Ildga bridge, then the Torek bridge as well. The first change reconnects nobody to a hospital. Together the two bridges restore a route for 182,937 people. Every one of those journeys still takes more than an hour. Reset the pauses and try the suggested pair. Replacing the Torek bridge with the one near Torreval brings 104,824 of those people within the hour.

[Explore the five maps offline](data/reference/Simulations.html) · [Open the national GeoPackage](data/reference/solmara.gpkg) · [Open the QGIS project](data/reference/Studies.qgz) · [Read the map keys](STUDY-MAPS.md) · [Download one row per place](data/reference/current_places.csv)

For new health or registration simulations, use the [P2 service map](data/reconciled/index.html) with the [G2 reference](REFERENCE.md). The examples on this page preserve the earlier G2 hospital layouts for comparison. The [comparison table](data/reference/comparison.csv) shows how the settlement plans changed access since the [field edition](FIELD.md). Solmara is fictional. Its reference date remains 1 January 2026. The four provinces, 12 districts, 66 communes, 415 place IDs and their coordinates carry forward from [the reference edition](NATIONAL.md). The same 313,233 households represent 1,318,200 residents. Every study uses that geography, including places outside the scope of a particular service. New design options and operating assumptions have their own identifiers. The named hospitals, ferry services, mobile reception reports, river names and original story journeys keep their meaning.

## What changes a decision?

| Try this | What the comparison shows | Use it for |
| --- | --- | --- |
| [Runoff](data/reference/Simulations.html#runoff/cyclone) | With the same 130 mm mean rainfall, slower infiltration raises direct runoff from 278.0 to 467.6 million m³. Seven of the 171 stream crossings exceed the assumed bank in every section test under both soil assumptions. | Compare inspection priorities with the [GRASS GIS drainage checks](RUNOFF.md). An inspection pause is a scenario choice. |
| [Orvan at 30 minutes](data/reference/Simulations.html#runoff/orvan/overlap) | Only 23.5% of the cells in the highest 1% in either calculation are in both sets. Concentrated flow and water remaining on the ground answer different questions. | Read the [water budget](SURFACE.md) before using local depths. Upstream inflow from beyond the tile is missing. |
| [Water systems](data/reference/Simulations.html#water/elevation) | After changes to pipe sizes, valves, storage and pumping, all 176 piped places meet the 15 m ordinary-day target at registered heights. Five fall short using grid heights and revised pump duty. At registered heights, 83 fall short at peak demand and 44 during a separate grid outage. | Check heights and pump assumptions first. The [EPANET networks](WATER.md) cover trunk supply to 1,082,851 residents. The 98 proposed tank sites and their feeders need local review. |
| [LTE at Turga](data/reference/Simulations.html#radio/M-ST-0721) | Adding LTE at an existing voice mast moves nine centres across −115 dBm with both terrain samplings. In the baseline, 94 of 415 centres have an uncertain classification. | Choose sites to investigate with [P.1812 outdoor estimates](RADIO.md). Actual reception, indoor coverage and upload success remain separate questions. |
| [Hospital options](data/reference/Simulations.html#care/rainy_drive/max_60) | In rain, 532,451 people can reach one of the five named hospitals from home in an hour over land. The assumed workload permits 448,308 resident equivalents. Nine hypothetical locations raise those figures to 856,328 and 630,361. | See the [original AccessMod experiment](CARE.md) and [G2 grid results](data/reference/studies/care/summary.json). Changing how demand is assigned among the 14 sites could raise the second figure to 678,258. No staffing or clinical outcomes are modelled. |

The five maps run from a single HTML file. The QGIS project uses six themes and three bookmarks. Preserve the folder structure when moving the database, project and grids. The [weighted access map](data/reference/Access.html) and [single-crossing exercise](data/reference/Crossings.html) use the same regional network. The [earlier 3D terrain model](data/national/Relief.html) and original Atlas stories retain their own assumptions.

## Why these islands

The island outlines derive from the Weytes, Nor and Pyr islands in an [Azgaar test map](https://github.com/Azgaar/Fantasy-Map-Generator/blob/3b2435b730cc2b8aba381cf331e845b0067b3251/tests/fixtures/1.112.1.map) under its [MIT notice](licenses/Azgaar-MIT.txt). Solmara sets its own location, scale, relief and settlements. Real islands guide the relationships and orders of magnitude in the model.

- **Réunion** helps explain how inhabited terraces can sit beside steep ravines and depend on paths and crossings. [The Mafate trail description](https://randotectec.reunion-parcnational.fr/itineraire/boucle-des-ilets-du-bas-mafate/) informs the five upland communes. [Météo-France](https://meteofrance.re/fr/climat/pluviometrie-et-temperatures-la-reunion) supports a contrast between windward slopes and the lee. The atlas varies rainfall with relief and exposure. It has no local gauge history.
- **Mauritius** supplies a scale for domestic water use, initial rainfall losses and radio frequencies. The model rounds [198.9 litres per resident per day](https://statsmauritius.govmu.org/Documents/Statistics/ESI/2026/EI1929/Energy_Water_Yr25_050626.pdf#page=13) to 200, tests two soil groups from the [Land Drainage Master Plan](https://lda.govmu.org/lda/wp-content/uploads/2025/08/MD235%20AdaptAction-Mauritius-LDMP%20%28D5.1%29Vol1.pdf#page=227) and uses [ICTA band midpoints](https://www.icta.mu/documents/2026/03/Guidelines_Registration-to-setup_modify-base-station_Mar2023.pdf#page=13). These choices imply no shared soil map, spectrum licences or storm recurrence interval.
- **Fiji and Timor-Leste** help set the scale of the network of [hospitals, health centres and posts](https://cdn.who.int/media/docs/default-source/timor-leste-docs/6_national-strategic-plan-for-leprosy_clean_03apri2023.pdf?download=true#page=11). [Fiji's reported hospital sizes](https://www.health.gov.fj/wp-content/uploads/2020/01/Health-Status-Report-2017.pdf#page=21) inform the bed scenarios. The [Fijian water service target](https://waterauthority.com.fj/wp-content/uploads/2024/04/WAF-Customer-Service-Charter-2023-2025.pdf#page=14) is 10 m at a meter. Solmara adds a hypothetical 5 m at a settlement outlet for the journey through local pipes.
- **Comoros and Fiji** inform the reliance of outer islands on sailings. The national route graph represents boarding and waiting. The land-only grid deliberately isolates ferry-dependent places. **Samoa** informed the original settlement corridor and **Vanuatu** the local registration service stories. No hydraulic or radio values were inferred from those two analogues.

## Who can reach a hospital in an hour?

**Current network.** The [P2 comparison](data/reconciled/directory/access/national.csv) uses all 14 registered hospitals and 251,817 occupied entrances. Mixed travel in rain puts 845,416 residents within the hour. With 15 minutes added at settlement proxies, 773,729 remain within reach. See the [capacity exercise](CAPACITY-RECONCILED.md) for bed assumptions.

**Original five hospitals.**

Use one row in the comparison at a time. All examples here are rainy journeys to a named hospital, with walking and vehicles available. Compare unrounded time with 60 minutes inclusive. The hour is an analytical threshold.

| Origin and method | Within an hour | Detail |
| --- | ---: | --- |
| Registered door, transport graph | 539,177 | Use the [complete register](data/reference/walks/places.csv) to count people once at their current entrance. Includes the public trip and boarding waits. |
| Weighted home, transport graph | 535,826 | The [sample](data/reference/walk.json) expands 16,326 local origins to represent the national population. |
| Public stop, transport graph | 727,433 | The graph uses mapped roads, trails, entrances and optional passenger ferries. The service category is `hospital`. |
| Place centre, travel grid | 645,580 | The 100 m travel grid permits land travel. A place changes sides of the threshold as a whole. |
| Weighted home, travel grid | 532,451 | [16,326 residential origins](HOMES.md) represent neighbourhoods using household and resident weights. |
| Home, grid with suspect steps removed | 524,286 | A separate [crossing audit](data/reference/studies/barriers/audit.json) blocks 88 steps over a channel more than 200 m from a mapped crossing. Nine places account for the difference. |

The G2 grid uses a directed eight-neighbour calculation in SciPy. It reproduces the [earlier AccessMod study](CARE.md) before applying the field roads and the G2 weighted origins. The [approach records](data/reference/walks/effective.csv.gz) use 3 km/h in dry weather and 2 km/h in rain. An internal stair is outside the trip. Only 26 exterior terrace approaches have a step inventory and local lane steps remain unclassified. The screen cannot establish accessible routes.

Eastmere shows why the counts differ. The trip takes 58.14 minutes by graph and 60.80 on the grid. All 79,200 residents change sides of the threshold. Only 5,340 are within the hour when starting at homes on the grid. Use registered entrances for a population estimate on the road network. For a route to a specific hospital, use the [G2 directions tool](DATA.md#facility-trips-and-land-use), which reports distance, elapsed time, boarding waits and ordered geometry.

An available journey says nothing about workload. The Atlas applies its own allocation to the grid times. The 448,308 resident equivalents allocated in the five-hospital case plus 84,143 within reach but outside capacity give 532,451 within reach. The remaining 767,155 residents are beyond the hour and 18,594 have no land route. The crossing sensitivity changes reach alone. Do not mix it with the original capacity allocation.

## Reopening links

This exercise changes the available links on the [transport graph](TRANSPORT.md), recomputes routes and keeps every origin. A pause can represent an inspection or suspended sailing. No case asserts structural failure or authorizes reopening a bridge. For each of eight service categories, choose a single scenario. Here the destination is the fastest of five named hospitals.

| Scenario | Paused at the same time | No remaining route | Within one hour |
| --- | --- | ---: | ---: |
| `rainy_mixed` in `service_access` | None beyond normal rainy rules | 0 | 727,433 |
| `sailings_paused` | Both ferries | 18,594 | 727,433 |
| `inspect` | Seven crossings that flag in both soil cases | 4,004 | 610,580 |
| `combined` | Both ferries and those seven crossings | 22,598 | 610,580 |
| `expanded` | Both ferries and all 16 crossings that flag in every section test for slower infiltration | 226,848 | 563,912 |

The last four cases are in `operational_access`. See [the national totals and paused IDs](data/reference/summary.json). Selection depends on uncertain channel conditions. Raising the assumed roughness by 10% increases the expanded list to 20 crossings, leaving 354,862 people without a hospital route. See `inspection_sensitivity` for all eight variations.

The [reopening table](data/reference/restoration.csv) tests every single link and every pair in the combined and expanded scenarios. The 216 choices cover 89,640 possible place journeys. The `restoration_changes` table stores only the 6,883 journeys that change. Begin with the chosen scenario's hospital rows and replace those with a matching `before_id` for the chosen `run_id`. Keep all the other rows.

- `reconnected` counts people who regain any route. `new_within_hour` counts people now within an hour who were outside it or had no route. A person may qualify for both. Never add the two columns.
- **Try this pair** ranks two-link options by reconnections, then gains within one hour. In the expanded exercise four pairs reconnect 182,937 people. Either Ildga bridge plus the bridge near Torreval also restores one-hour access for 104,824 of them. Either Ildga bridge plus the Torek bridge restores one-hour access for none of them. All four leave 43,911 with no route.
- The two Ildga bridges have separate IDs and locations. West is `TC-TN-46949285_-49170297` and east is `TC-TN-47066619_-49184198`. A named river can have several crossings. Use IDs in analyses.
- A different goal can favour a different link. In the combined exercise, restoring the bridge near Torreval alone moves 104,824 people within an hour but reconnects no one. The exercise assigns no cost, repair time or safety rating.

## Query the country

Open [solmara.gpkg](data/reference/solmara.gpkg) read-only in a spatial database viewer or SQLite. For a quick spreadsheet import use [current_places.csv](data/reference/current_places.csv), keeping IDs as text. It has one row per `places.place_id`, keyed by `id`. Coordinates use longitude and latitude in degrees. The [catalogue](data/reference/catalog.json) gives every table key, geometry type, coordinate system and join. Grids have their own transforms, units and NoData values. Use UTM 44S (EPSG:32744) for local distances.

**Which facilities merit a water and power check?** The 70-site directory preserves authored supplies, connections and power fallback. Of these, 62 are linked to the piped model. The pressure flag at 60 sites during the grid outage refers to the place centre. The eight sites outside the piped model have a blank pressure flag. A low-pressure flag cannot establish that an office closes.

```sql
SELECT id, name, on_grid_loss, outage_low, paired_outdoor
FROM service_readiness
WHERE outage_low = 1
ORDER BY id;
```

**Who benefits from the western Ildga and Torek pair?** The result has 57 places. Null in the fourth column means there was no hospital route under the expanded pauses. Use `expanded/TC-TN-46949285_-49170297/TC-TN-51023459_-35564498` as the run ID for the alternative via Torreval.

```sql
SELECT p.id, p.name, a.residents, a.minutes AS paused_min, c.minutes AS reopened_min
FROM restoration_changes AS c
JOIN operational_access AS a ON a.id = c.before_id
JOIN current_places AS p ON p.id = c.place_id
WHERE c.run_id = 'expanded/TC-TN-44252333_-25419844/TC-TN-46949285_-49170297'
ORDER BY c.minutes, p.id;
```

### Read a place record

| Fields in `current_places` | Interpretation |
| --- | --- |
| `rain_mm`, `excess_mm`, `drained_mm`, `rainy_mm` | Severe local rainfall and direct runoff, runoff with faster infiltration, and local rainfall for the 50 mm national event. These are 24-hour totals at the place. |
| `water`, `power`, `pressure_m`, `peak_m`, `outage_m` | Supply classes and daily minimum pressure head at the outlet under adjusted, high-demand and grid-loss scenarios. Missing hydraulic values mean outside the network. A value of zero is a model result. |
| `terrain_pressure_m`, `elevation_sensitive`, `tank_empty_fixed` | Outlet pressure after revised pump lift, a change in target band, and whether storage runs dry with old pump curves and new elevations. The last two flags describe different experiments. |
| `mobile`, `assessment`, `rsrp_100m_dbm`, `rsrp_50m_dbm` | Authored service class, joint outdoor estimate and two reference signal powers. The 211 unknown service reports remain unknown. Closer sampling uses the same terrain source. |
| `hospital_min`, `stress_min`, `accessmod_min` | Hospital minutes from the public stop for rainy mixed travel and the combined pauses, then from the settlement centre on the rainy land grid. A blank time has no usable journey. Read the corresponding status or destination. |
| `homes_within_hour`, `screened_homes` | Resident counts within an hour from weighted homes, before and after the crossing screen. Neither field counts buildings. |
| `served`, `unmet`, `beyond_hour`, `unreachable`, `unknown` | Mutually exclusive resident counts under the rainy, five-hospital grid case. They sum to `residents`. The first two sum to `homes_within_hour`. `capacity_pct` is 100 × `served` divided by all residents of the place. |
| `dry_served`, `expanded_served` | Separate allocations under dry travel with five hospitals and rainy travel with 14 sites. The latter uses additional hospital locations. The route scenario called `expanded` instead means additional crossing pauses. |

## Check and reproduce

The [catalogue](data/reference/catalog.json) records 76 national layers and tables, 157 checked joins, 145 input fingerprints and 23 study grids. The four registry tables record releases, layers, links and sources. Keep the edition, scenario, origin type and layout with every extract.

Run these checks at the project root using the [QGIS Python setup](NATIONAL.md#rebuild). The first resolves the edition and checks its file hashes using standard Python. The national verifier checks the source fingerprints, layer contents, joins and comparison against 2026.8. The two offline tests use Playwright and Chromium. Set `SOLMARA_PLAYWRIGHT` to an installed Playwright module if needed.

```sh
python3 -B scripts/reference_release.py current
uv run --no-project "$QGIS_PYTHON" -B scripts/g2_national.py verify data/reference
node tests/g2_views.mjs data/reference
node tests/g2_scenarios.mjs data/reference
```

To replay the national component, choose a fresh parent directory outside `data`. This reads A4, H3, the complete door walks and the settlement and climate totals. The [field database](data/field/solmara.gpkg) and [settlement plans](data/growth/national/growth.gpkg) stay unchanged. Compare `catalog.json`, `changes.json`, the exported tables and the rendered maps. Container timestamps and database bytes may differ. The component alone lacks a new climate and housing release, an explorer and an outer manifest. Keep using the sealed reference for analysis.

```sh
uv run --no-project "$QGIS_PYTHON" -B scripts/g2_national.py build new-run/reference data/reference
```

**Rerun the engines.** The individual guides describe versions, source files, command lines and checks. Use new output directories. External engines, reference radio maps and validation archives are separate dependencies.

1. [Runoff and channel assumptions](RUNOFF.md) use [GRASS GIS](https://grass.osgeo.org/grass84/manuals/r.watershed.html) for watershed comparisons. Local [surface water](SURFACE.md) uses a separate mass-conserving calculation. Use [SIMWE](https://grass.osgeo.org/grass84/manuals/r.sim.water.html) for relative concentration only.
2. [Hospital travel](CARE.md) uses the [AccessMod](https://www.who.int/tools/accessmod-geographic-access-to-health-care) 5.9.1 travel module built from source with GRASS GIS 8.4.1. The published run used that build. The prebuilt image launch path remains unverified. Run the independent [channel crossing screen](CARE-BARRIERS.md) after the travel calculation. The Atlas computes workload separately.
3. [Water supply](WATER.md) includes six ready-to-run [EPANET](https://www.epa.gov/water-research/epanet) networks. Preserve both the registered and terrain-height runs until better elevation evidence is available.
4. [Mobile paths](RADIO.md) use [ITU-R P.1812](https://www.itu.int/rec/R-REC-P.1812/en) with two profile spacings. The guide covers the 63 reference checks and the separate ITU data terms.

Keep alternatives in a working copy. A change to a population weight, path, crossing, catchment, supply area or facility can affect several studies. Recalculate affected inputs and allocations, issue a new release with its parent and compare natural keys and totals before using the results in a story.
