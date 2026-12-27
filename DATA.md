# Solmara data guide

For current service data use [P2 on G2](RECONCILED.md). Read [services.json](data/services.json) for the edition, parent and SHA-256 of the file inventory. [Area totals](data/reconciled/population/area_services.csv) and [settlement estimates](data/reconciled/population/places.csv) supply current denominators. [Service sites](data/reconciled/directory/sites.csv) give the 283 permanent register entries with point, routing stop and door where known. Use [the combined inventory](INVENTORY-RECONCILED.md) for other sectors. For hours, referrals and throughput, use the [counter comparison](COUNTERS-RECONCILED.md) and [hospital study](CAPACITY-RECONCILED.md). The earlier G2 and I1 travel and staffing studies retain their original site choices.

Use [2026.8-G2](REFERENCE.md) for the geography. The [atlas pointer](data/atlas.json) selects a single edition. From the repository, `python3 -B scripts/reference_release.py current` checks the selection and file hashes. When using an extracted copy, run `python3 -B verify_reference.py` and `python3 -B verify_country.py` there.

Start with [one row per place](data/reference/current_places.csv) or open the [national GeoPackage](data/reference/solmara.gpkg). Use the [catalogue](data/reference/catalog.json) for keys, layers and provenance and the [inventory](data/reference/country.json) for coordinate systems. Select a single scenario and hospital layout before summing residents.

For all buildings and households use [A4](data/reference/addresses/addresses.gpkg) and [H3](data/reference/addresses/housing.gpkg). Join the address unit to its entrance and the entrance to its building. Select occupancies where `valid_from` is absent or on or before 1 January 2026 and `valid_to` is absent or later. This gives 313,233 households once each. Adding the weighted national sample would count the same population twice. Use identifiers as text and retain the edition with every extract.

Use physical geography `2026.5` to reproduce the original roads, rivers, heights and service calculations. The administrative boundary revision and population allocation stay at `solmara-context-2026.4`, with a reference date of 1 January 2026.

## Physical geography

The G2 [100 m elevation grid](data/reference/basemaps/elevation_100m.tif) and [26 local terrain models](HILLSIDE.md) support country and hillside analysis. The following older assets reproduce the original stories.

[The 3D map](miniature/index.html#highlands), [physical GeoPackage](data/geography/solmara.gpkg), [QGIS terrain project](data/geography/solmara-terrain.qgz) and seven GeoTIFFs share one grid. The [geography guide](miniature/README.md) explains the 400 m spacing, fictional mean sea level, travel scenarios and model limits. Use the [catalogue](data/geography/catalog.json) to interpret classes and the [river register](RIVERS.md) for all 99 names. Use `source_id` for named rivers, `reach_id` for individual stream segments and `basin_id` for receiving coastal cells. Use `flow_direction.tif` when tracing runoff through a lake.

Each gazetteer CSV row adds `elevation_m`, `basin_id` and `mobile` to the 14 shared administrative workbook fields. The service map's projected `solmara.gpkg` uses elevation bands and stream segments for display. In that package, `admin_communes.habitable_km2` measures current land below 600 m. The former population weights survive in `allocation_km2`, `allocation_m` and `allocation_road_m`. This keeps the census stable across terrain revisions.

## Import administrative areas

| Level | Unit | Rows | Example code |
| --- | --- | ---: | --- |
| ADM0 | Country | 1 | `XS` |
| ADM1 | Province | 4 | `XS-04` (Corvala) |
| ADM2 | District | 12 | `XS-0402` (Navaro) |
| ADM3 | Commune | 66 | `XS-020205` (Marindi) |

- **Workbook.** The `ADM0` through `ADM3` sheets carry one administrative level per tab; headers are on row 1. `Gazetteer` has 415 named settlements and localities. Its `place_id` keys a point and `commune_code`, `district_code` and `province_code` join it to the hierarchy.
- **Flat CSV.** Read `admin_code` and `parent_code` as text and import in ascending `adm_level`. The country has a blank parent. Read the P-codes exactly, including the hyphen. `XS` is a Solmara demo namespace and has no assigned country or official humanitarian identifier here.
- **GeoJSON and shapefiles.** Import WGS 84 (EPSG:4326) in country-to-commune order. Use `admN_pcode` and `admN_name` for the code and name at that level. Each feature also carries ancestor P-codes and names. The shapefile DBF shortens `parent_code` to `parent_cod`; its P-code fields retain their full names. Keep each `.shp`, `.shx`, `.dbf`, `.prj` and `.cpg` together. GeoJSON coordinates are longitude, latitude.
- **QGIS.** Open `solmara-context.qgz` with `solmara.gpkg`, `solmara-context.gpkg` and `solmara-country.gpkg` in the same folder. Open `solmara.qgz` with `solmara.gpkg` for the base map. The additional `geography/solmara-terrain.qgz` uses its own GeoPackage and grids. Paths are relative, and both projects include the Country and Marindi Valley print layouts. QGIS uses WGS 84 / UTM zone 44S (EPSG:32744) for local measurements. The published projects were saved with QGIS 4.4.
- **Population.** `residents` is an authored scenario count. The country total is 1,318,200 across each level. Sum one level at a time. `valid_on` is the boundary baseline and blank `valid_to` indicates an active area in this snapshot.

The exchange layout follows the COD-AB pattern of one boundary resource per level, a gazetteer workbook, and P-code joins. Solmara is a standalone fictional dataset. Tools that only accept an HDX dataset URL need a file-import path or an adapter. For systems with a field mapping screen, use the `admN_pcode` and `admN_name` fields and test a small import in a demo environment first. [OCHA COD formats](https://knowledge.base.unocha.org/wiki/spaces/imtoolbox/pages/2493153411) · [OCHA boundary field conventions](https://github.com/OCHA-DAP/hdx-cod-ab-spec/tree/main/specs/boundaries) · [OpenSPP field mapping](https://docs.openspp.org/config_guide/area_management/hdx_integration)

## Service and access scenarios

For G2 use the [service studies](SIMULATIONS.md), [complete door results](data/reference/walks/places.csv) and [climate scenarios](data/reference/climate/Climate.html). The following context files document the historical service map.

- **Health:** for the full network of 261 permanent facilities, use the [health network](#health-network). For the original context examples, use `facilities.geojson` or `facilities.csv`. Facility `id` is stable; `settlementId` links to `place_id` in the gazetteer, `districtCode` links to ADM2 and `refersTo` links to another facility. Try Marindi District Hospital and its referral to Navaro National Referral Hospital.
- **Civil registration and government:** use the office facilities and `responsibleOfficeId` where present. The same point and area identifiers can anchor a birth notification, a district office follow-up and an offline visit.
- **Connectivity.** `mobile-coverage.geojson` has four classes derived from terrain and 29 illustrative transmitters, capped by the 26 authored zones. Unshaded land has no estimate. An explicit `none` is a modelled gap in service. Keep outdoor reception separate from the household internet assumptions in `communities.geojson` and each facility’s `connection`.
- **Seasonal travel:** `travel-times.csv` gives 33 communities × 2 service destinations × 3 travel modes × 2 seasons. Join `travelId` to the matching route geometry, where available, in `travel-routes.geojson`. Some trips are off-network, unreachable or use an inapplicable mode. Their minutes are blank. The 396 comparisons use settlement anchors for the full set of 14 hospitals and 22 permanent counters. The central Navaro branch represents the three co-located branches. A municipal permit desk and three visiting services are excluded. The scenarios use mapped routes and assumed speeds, crossing waits and seasonal closures. A useful test is Orvan on foot to a hospital in the dry and rainy seasons.
- **Development zones:** `commune-profiles.geojson` links each commune's zone, residents, households and density to its area code. The view spans the capital, industrial port, farming valley, remote highlands and ferry islands.

All counts, services and travel conditions describe fictional scenarios. The atlas provides use cases and shared geography for partner demos. Each product still needs its own import mapping and integration test.

## Country and people

[Life in Solmara](COUNTRY.md) describes the assumptions, sources and stories. The original interactive map and QGIS show the same 70 service points, nine approximate household locations, 24 residents and 48 dated events. Download all sites as [CSV](data/country/services.csv) or [GeoJSON](data/country/services.geojson). The [map dataset](data/country/map.json) also provides links between residents and sites.

[Locations](data/country/locations.csv) uses WGS 84 longitude and latitude. The points are illustrative. The 23 example facilities in `data/context` preserve the earlier sample and its anchors. Join by ID, as coordinates differ. A school that doubles as a shelter has one ID. Story lines and service referrals connect the illustrated points directly and carry no journey time.

The 12 district totals include services beyond the 70 examples. Account access, poverty ranges and livelihoods are estimates shared by communes in the same zone. The web poverty colours use the lower end of the range. Cyclone exposure is assigned by district. None of these estimates establishes an individual household’s circumstances.

| File | How to use it |
| --- | --- |
| [Districts](data/country/districts.csv) | Join `districtCode` to ADM2. Sum each service column separately. Schools can teach both levels. Permanent office counts exclude visiting teams |
| [Institutions](data/country/institutions.csv) | Use `code` to identify a ministry, agency, business or cooperative |
| [Sites](data/country/sites.csv) | Join `operator` to the institution code and `settlementId` to gazetteer `place_id`. Look up the district there. The site IDs extend the [mapped facility IDs](data/context/facilities.csv) |
| [Households](data/country/households.csv) | Join `settlementId` to the gazetteer for the home location |
| [People](data/country/people.csv) | Join `householdId` to the household `id`. Use `preferredLanguage` for correspondence (`eo`, `en`, `fr` or `ar`). An optional `siteId` names a workplace, school or regular point of contact in either site list |
| [Timeline](data/country/timeline.csv) | Select a `story` and order by `date`. The optional `personId` identifies the resident in focus and `siteId` identifies the service involved. National events can omit both |

Treat all keys as text. The extra site keys such as `HC-001` and `CR-003` identify story locations. The mapped facilities keep their `HF-` and `PS-` codes. Velcor’s own `CR-003` now counts in the regional comparison. A zero-minute walk to the same settlement leaves travel inside Velcor unresolved. For a route to the named stop use the facility trips below.

The `P-` keys link fictional stories across files. Keep them separate from national IDs, bank accounts and product record numbers. Dates use YYYY-MM-DD. Rows marked `history` precede 1 January 2026. Rows marked `scenario` describe optional changes after the starting snapshot.

For example, `P-011` belongs to `HH-0000003`. The household lives in Pyr Village (`ST-0739`) and the school (`SC-005`) is there too. Her mother lives in another household. Use the child’s home when counting residents in Carrowen district.

## Service stories

To replay [one of the ten cases](COUNTRY.md#follow-a-case), open the downloaded map and choose **Explore a service story**. The CSVs below and the [map JSON](data/country/map.json) describe the same cases. In QGIS, expand **Demo context → People and services** and open **Scenarios**. Follow the related **Case steps** and **Timeline** rows for the resident and officer handoffs.

| Table | Join and meaning |
|---|---|
| [Scenarios](data/country/scenarios.csv) | Choose an `id` and read `initialState`, `firstAction` and `repeat`. The optional `startsAfter` refers to a prerequisite timeline event. Keep its outcome when starting this scene. |
| [Case steps](data/country/case-steps.csv) | Select by `scenarioId`. Join `eventId` to the timeline. Read by date, then event ID. A blank `staffId` means no named officer acts in that step. |
| [Businesses](data/country/businesses.csv) | `startingStatus` applies on 1 January. A proposed company has a story key before it has any registration number. `premisesId` names its base. The application can concern a different address. |
| [Business roles](data/country/business-roles.csv) | Join `businessId` and `personId`. A role with an empty `fromEventId` is present at the baseline. Apply other roles only after the named event has occurred in the chosen story. One person can hold several roles. |
| [Premises](data/country/premises.csv) | Match `settlementId` to the gazetteer. Use the optional `siteId` to find a shared map point. Different stalls can share an address. Keep the `unit` and premises ID. An address without a marker has no estimated trip. |
| [Staff](data/country/staff.csv) | Match `officeCode` to [institutions](data/country/institutions.csv), `workplaceId` to premises and `reportsTo` to another staff ID. A blank supervisor is the top of this example team. These staff sit outside the sample household budgets. |
| [Rules](data/country/rules.csv) | Match `ruleId` to `id` and `officeCode` to the responsible institution. `feeXsl` is a whole number of stelo. Zero means no fee in that exercise. Requirements, validity and outcomes are fictional examples. |

For example, take `SCN-05`. Start after `E-034`, when Marindi has saved the registration of `B-003`. Her application concerns `SOL-PRM-001` at the market. Her registered office is `PR-003`. The shared facts arrive at `E-035`, the application at `E-036` and the decision at `E-037`. For a second take, keep the same business and appointment, create a fresh example request and repeat the last three steps.

Treat these IDs as joins between fictional examples. Let each service issue its own identifiers, bind signed-in users to its own roles and enforce its own rules. A starting scenario describes what to prepare. It never supplies a login, proof, role grant or payment confirmation. Keep different takes in separate copies of the starting state.

## Facility trips and land use

Use the [G2 facility table](data/reference/facility-travel.csv) for 21,000 journeys across 70 sites, 75 origins, two seasons and two modes. Select `originId`, `siteId`, `season` and `mode` together. The five relocated story entrances changed 1,340 estimates. The [change record](data/reference/trip_changes.json) identifies the households. The regional stop layer preserves the parent network. For these five homes the `home_access` layer supplies the current walk to a point along an edge. Look up each current home via `household_links` and the A4 door's `source_id`.

For directions, run the packaged router with Python and GDAL bindings. The example returns a rainy mixed journey of 22.73 minutes including the walk from the G2 entrance. The router uses `walk` for the CSV's `foot` mode. Repeat `--close` with a crossing, edge or ferry ID to test disruptions.

```sh
uv run --no-project "$QGIS_PYTHON" -B data/reference/g2_transport.py data/reference/solmara.gpkg HH-0000008 HF-002 --season rainy
```

For the full register, use [effective approaches](data/reference/walks/effective.csv.gz). Each row ties a walk to an edge and fraction, with effective length, seasonal times and hospital IDs. The five-household adjustment already appears there.

### Reproduce the original service map

[Facility trips](data/country/facility-travel.csv) contains 21,000 one-way estimates and access outcomes. Each of the nine homes and 66 settlement centres has a row for every site, season (`dry` or `rainy`) and mode (`foot` or `mixed`). Join `originId` to a household ID or gazetteer `place_id` and `siteId` to the service directory. Residents share their household’s starting point.

The quickest path uses the mapped roads, trails, [local streets](data/country/streets.geojson) and short walking approaches. The model uses 4 km/h on local streets in the dry season and 3 km/h in the rains. On trails the speeds are 3 and 2 km/h. Approaches can join the public Carrowen terminal footpath. The packing house AG-003 has a 410 m allowance, compared with 400 m elsewhere. Mixed trips assume a vehicle is available where roads are open and allow walking and ferry crossings. `minutes` includes `ferryWait` in minutes. It excludes queues, parking, appointments and individual differences in walking speed.

Only a co-located start and destination receive zero minutes. A blank time means the mode cannot connect the points (`unreachable`) or the map lacks a connection (`off-network`). For example, the Edor outreach stop is a local walk from Edor but the wider network ends outside the village. Corga has no mapped access. A missing route says nothing about the availability of a service.

In QGIS enable **Demo context → Facility trips → All facility trips (select rows)** and select rows in its attribute table to draw them. Filter by `originName`, `siteId`, `season` and `mode`. The [web paths](data/country/travel.json) use keys of the form `HH-0000001/HF-002/rainy/foot`. Each path lists one-based indices into `edges`, with negative indices for the reverse direction.

[Built-up areas](data/country/built-up.geojson) show approximate housing, town centres and service sites for 415 named places. Marindi occupies about 6.49 km². Outside town the [valley fields](data/country/farmland.geojson) cover about 36.57 km². Their shapes follow roads, riverbanks and the orientation of nearby plots. The six colours help distinguish neighbouring fields. They have no crop or ownership meaning.

Zoom in to see [blocks and parks](data/country/blocks.geojson) and [roof groups](data/country/roofs.geojson). The extra detail illustrates settlement patterns, especially around Marindi. Use the household and site records for counts and locations. Gaps between blocks suggest lanes. Only the mapped roads, paths, crossings and walking approaches determine travel times.

## Civil registration

These tables describe population, registration offices, staff, codes and formats. Every figure is modelled. All are dated 1 January 2026 unless a row gives another year.

| File | How to use it |
| --- | --- |
| [Facts](data/country/facts.csv) | Country codes, calling code, currency, time zone and domain, one per row |
| [Formats](data/country/formats.csv) | A pattern, two valid examples and one invalid example for each number. `issuer` joins to the institution code |
| [Population by age](data/country/population-by-age.csv) | Residents by sex and five-year age band. Filter `admLevel` first, then join `areaCode` to the area code. Adding all levels counts everyone four times |
| [Population by year](data/country/population-by-year.csv) | Residents by sex on 1 January of each year from 2007 to 2026, with estimated births |
| [Registration coverage](data/country/registration-coverage.csv) | Estimated births, births registered within one year, and children under five whose birth is registered |
| [Registration offices](data/country/registration-offices.csv) | The 11 permanent offices outside the 70 service points, the headquarters, four provincial offices and an embassy desk. `responsibleArea` is the area each one serves. [GeoJSON](data/country/registration-offices.geojson) has all 22 permanent offices with the births and registration rate of their district |
| [Registration staff](data/country/registration-staff.csv) | Staff at registration offices and at the hospitals that notify births. `siteId` joins to an office here or to a [service](data/country/services.csv). `personId` marks someone who is also a [resident](data/country/people.csv) |

**How the figures are made.** The national table by age and sex is in [age-bands.csv](data/country/age-bands.csv). [Zone rates](data/country/zone-rates.csv) give births and registration by type of place. Communes with higher birth rates receive more children and fewer older residents. Every table is then rounded so that communes add up to districts, provinces and the country.

**Earlier years.** The model takes growth of 1.1% a year in every area, which is births minus deaths in 2026. It holds births at 23,728 a year, because the age bands from 0 to 19 are nearly equal in size. The birth rate therefore falls from 22.2 per 1,000 in 2007 to 18.0 in 2026. The series ignores migration, storms and boundary changes.

**Limits on reuse.** Treat these earlier estimates as separate from the 2026 opening population. The 120,238 residents aged 10 to 14 exceed the 118,640 estimated births in 2011 to 2015. The series cannot support a closed cohort replay. [Compare the age groups](data/baseline-options/index.html#people) and [read the source-key and event rules](BASELINE-OPTIONS.md) before importing person records. Anonymous household slots have meaning only within one edition and date.

**Two coverage figures.** Nationally 90.2% of births are registered within one year. Among children under five 91.0% are registered, because some families register late. The five highland communes have the lowest figures. Births recorded in a health facility are a third number and belong to the health system.

**Offices.** With the 11 permanent offices on the map, the new ones match the count for each district. New offices stand in the largest communes that had none. Navaro city holds three of its district’s five. The headquarters and the provincial offices supervise others and have no counter, so the total of 22 leaves them out. Coordinates are those of the settlement. The map and QGIS have a layer with all 22 permanent offices. They leave out the headquarters, the provincial offices and the embassy desk.

**Numbers for people.** The population number and the national ID number are different identifiers. A newborn has neither when the hospital notifies the birth. The registrar issues the birth registration number.

**Symbols.** The [flag](assets/symbols/solmara-flag.svg) and [emblem](assets/symbols/solmara-emblem.svg) are proposed designs. The three peaks stand for the three islands.

Check the published demographic controls with `python3 -B scripts/build_population.py --check`. Run `scripts/rebuild_geography.py --check` using QGIS Python to stage the story maps. `scripts/build_nearest_travel.py` refreshes the 396 town comparisons and the web map together using the same regional network as `scripts/build_network.py --context-only`. Run it with QGIS Python. Use the complete geography rebuild when the network or QGIS exports change. [Solmara Maps](maps/explore/README.md) reads the selected G2 and P2 packages separately. See [the national service build](RECONCILED.md#rebuild-from-the-atlas-repository) for the current population and service package. Refresh the source inventory deliberately when adopting a new published edition.

## Rebuild the downloads

For the Maps presentation ZIP, run `python3 -B scripts/package_demos.py --output ../Solmara-Demos.zip` from the checkout. The six optional research views stay in the full installation.

For the original service map and QGIS downloads, restore the Atlas research files first. The web and QGIS projects both include the current P2 coverage view. The build stops if one of its files is missing.

Close the GIS projects. From the source checkout use QGIS Python with PyQGIS, Shapely 2 and GDAL bindings. Put Node, SQLite, GDAL utilities and matching PROJ data on the path. Tested with QGIS 4.4. The build uses a temporary copy and updates local products only after verification. Use `--check` to validate a build without installing outputs.

```sh
python3 -B scripts/rebuild_geography.py
python3 -B tests/qgis_network.py data/geography/solmara.gpkg
python3 -B scripts/simulate_access.py data/geography/solmara.gpkg ST-0739 ST-0271 --mode ferry --season rainy --directions
node --test tests/*.js tests/test_river_names.mjs
node tests/explore.mjs
node tests/miniature.mjs
```

The two browser checks need Playwright and its matching Chromium. Set `SOLMARA_PLAYWRIGHT` to an absolute Playwright `index.mjs` when using a separate installation.

The terrain build reads the historical geometry in `data/source`, the [name register](data/source/river-names.json), the [seasonal settings](data/source/travel.json), the administrative and community layers and the country records. A first pass fits the network and rebuilds the facility connections. The second pass includes fields and structures placed against those alignments. It checks that land use did not move roads, change streams or alter settlements. The current grid, GIS projects, web data, print maps and offline archives then come from the same model. GIS metadata and print rendering may vary between installations. Compare layer records, geometry and grid values for reproducibility.

The 3D scene, seasonal estimates and facility matrix use the effective speeds in the exported graph. Update the travel settings and the affected scenario tests together. A closure also needs a matching road in the viewer. Keep the land and service products from a single build together.

## Health network

[Health in Solmara](HEALTH.md) explains the network, the assumptions and eight stories. All files are in `data/health`.

| File | How to use it |
| --- | --- |
| [Facilities](data/health/facilities.csv) | All 261 permanent health facilities. Join `settlementId` to gazetteer `place_id` and `communeCode` to ADM3. `refersTo` is another facility `id`. This file includes the 15 facilities among the 70 service points. [GeoJSON](data/health/facilities.geojson) joins it with staffing and infrastructure for maps |
| [Catchments](data/health/catchments.csv) | Residents of each named place by first-contact facility. The total is 1,318,200 |
| [Staffing](data/health/staffing.csv) | Midwives and nurses for each facility |
| [Infrastructure](data/health/infrastructure.csv) | Join on `facilityId`. `power` and `connection` use the same words as the mapped facilities. `fixed` means steady internet, and `offline-radio` means none, so reports go by radio or voice call. `reliablePower` and `runningWater` are yes or no. A `borehole` has a pump and taps, so it counts as running water. `beds` is zero where nobody stays overnight |
| [Hospital access](data/health/hospital-access.csv) | Minutes from each commune seat to the nearest of all 14 hospitals. The [regional travel times](data/context/travel-times.csv) use the same hospitals, with separate road, walking and ferry trips for 33 communities. The [trips to the 70 sites](data/country/facility-travel.csv) cover five hospitals |
| [Coverage](data/health/coverage.csv), [rates](data/health/condition-rates.csv), [seasonality](data/health/seasonality.csv), [reporting](data/health/reporting.csv) and [vaccine supply](data/health/vaccine-supply.csv) | Assumptions for generating health data. Join `zone` to the gazetteer |
| [Stories](data/health/stories.csv), [timeline](data/health/timeline.csv) and [staff](data/health/staff.csv) | Join `storyId` to a story, `staffId` to health staff and `siteId` to a facility |

## Household economy

The [January 2026 budgets](HOUSEHOLD-ECONOMY.md) use whole stelo (XSL). Join the three files to [households](data/country/households.csv) on `householdId` → `id`. Each household has one budget, one record of opening resources and one or more sources of income.

| File | How to read it |
| --- | --- |
| [Livelihoods](data/country/livelihoods.csv) | Sum `receipts − workCosts` by household **before** joining to spending. Salaries are take-home pay. Enterprise receipts are sales. Costs cover operations, with loan instalments recorded separately. `personId` names the earner or benefit recipient in [people](data/country/people.csv). Nyra is the child covered by the grant and Orra collects it. A blank person identifies a joint enterprise |
| [Resources](data/country/resources.csv) | On 1 January, `cash + bankFunds + walletFunds = openingFunds`. Bank and wallet codes refer to [institutions](data/country/institutions.csv). A blank provider means no account of that type in this example. Family tenure means rent-free use of family housing. Assets are descriptive. A loan purpose identifies the purchase being repaid |
| [Budgets](data/country/budgets.csv) | `received` and `sent` are transfers between households. Government benefits appear only in livelihoods. Living expenses are `food + rent + utilities + transport + school + health + other`. Utilities include cooking fuel and communications. Other includes clothing, household supplies and personal spending. `ownFood` values food produced and eaten at home at local replacement prices |

Add net income and transfers received to opening funds. Subtract transfers sent, living expenses and `loanPayments` to get `closingFunds` on 31 January. Leave `ownFood` out of this calculation. No rental value is assigned to owned or rent-free homes. Funds include liquid savings, so drawing on them creates no income. Moving money between a bank, a wallet and a purse leaves the total unchanged.

The budgets describe January only. School purchases and the weather vary by season. Later timeline events and the alternative scenarios in the guide are separate from these balances.
