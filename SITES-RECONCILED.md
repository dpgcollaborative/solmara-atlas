# Which health or civil registration site can someone reach?

In Pyr Village, the nurse at `HF-012` can see a family locally. The registrar visits at `PS-008`. Anyone needing a permanent registration counter must travel. The [directory](data/reconciled/directory/sites.csv) keeps those distinctions when estimating journeys for Solmara’s 1,318,200 fictional residents.

## Find a site

Use [sites.csv](data/reconciled/directory/sites.csv) or its [GeoJSON points](data/reconciled/directory/sites.geojson) for the complete permanent inventory. Join on `site_id`. The 15 existing health examples and 11 permanent counter examples are already included.

| Service | Sites | Linked A4 doors | Distinct G2 route stops |
| --- | ---: | ---: | ---: |
| Hospitals | 14 | 5 | 13 |
| Health centres | 102 | 7 | 52 |
| Nursing stations | 145 | 3 | 145 |
| Civil registration counters | 22 | 11 | 22 |

The [health register](data/health/facilities.csv) supplies the full health network, including opening years, services and referral links. For civil registration, [service examples](data/country/services.csv) supply `PS-001` to `PS-006`, `PS-010` and `CR-002` to `CR-005`. The [office register](data/country/registration-offices.csv) supplies `CR-006` to `CR-016`. The directory checks every district against [its four totals](data/country/districts.csv).

[Supplementary sites](data/reconciled/directory/supplementary.csv) are excluded from permanent access calculations. They include Arnyr’s visiting clinic `HC-003`, civil outreach in Ketterin, Pyr and Edor (`CR-001`, `PS-008`, `PS-009`), headquarters and four provincial offices without public counters (`CR-017` to `CR-021`). The embassy desk `CR-022` has no domestic coordinates or route. Marindi’s permit office `PS-007` is a different service.

[Staff](data/reconciled/directory/staff.csv) links 67 named roles in health and registration, including head office staff. `registrar_id` identifies the registrar of each permanent counter. `person_id` is filled only where the source links a worker to a resident. Use the facility’s `midwives` and `nurses` totals for staffing. Adding the story characters to those totals would double count. Beds, water, power and connection come from the health infrastructure register. A blank field means that no value is supplied.

[Assignments](data/reconciled/directory/assignments.csv) gives planned first contacts, split across facilities where necessary. The counts balance to every settlement’s population and every facility’s `assigned_residents`. Hospitals receive referrals and have zero assigned first contacts. Follow `refers_to` for the published referral. For example, Eastmere Health Centre retains its referral to `HF-001` even though Eastmere now has its own hospital in the inventory. A shorter route does not alter a referral.

## Interpret the geography

- `longitude` and `latitude` are the local register point, in that order, in WGS84. The directory preserves that point even if the route ends elsewhere. `commune_code` comes from the assigned settlement. `point_commune` lists the G2 commune polygons covering the point. `in_commune` checks the assignment.
- For `position=entrance`, journeys end at the authored G2 service stop. The directory links to the corresponding A4 `door_id`, `host_building_id` and `label`, along with the national source keys `address_id` and `building_id`. These positions can differ. For Marindi District Hospital, the A4 door is about 25 metres from the route stop. The estimate excludes that final offset.
- For `position=centre`, journeys end at the settlement stop. Each of the 257 such permanent sites retains its own ID. There is no verified building, door or final walk. A civil branch may be represented by the settlement point itself. A health point can lie kilometres from the stop. A zero-minute result from the same stop means the journey inside town is unknown.
- `offset_m` measures straight-line distance from the register point to `stop_lon,stop_lat`. `door_offset_m` measures the distance to `door_lon,door_lat` when available. Both use WGS84 / UTM zone 44S. Neither measures a walk.

The [I1 crosswalk](data/reconciled/directory/i1_crosswalk.csv) accounts for district totals exactly once. Only the 26 `retained` IDs describe the same authored sites. For the 257 I1 hypothetical locations, the build pairs equal services within a district, preferring the same settlement, then pairing residual slots in ID order. There are 179 `same-place` and 78 `different-place` replacements. These are accounting pairs. They establish no physical identity, relocation, opening hours or continuity of staff. The `i1_` fields describe earlier assumptions. Keep the original I1 outputs with their own sites.

## Read the journey estimates

The [national table](data/reconciled/directory/access/national.csv) counts residents whose quickest mixed journey takes at most 60 minutes. Every service is assessed separately. One resident can appear in several service rows.

| Service | Dry | Rainy | Rainy with 15 extra minutes at proxy stops |
| --- | ---: | ---: | ---: |
| Hospitals | 1,058,380 | 845,416 | 773,729 |
| Health centres | 1,169,802 | 1,038,804 | 927,998 |
| Nursing stations | 1,215,922 | 1,073,531 | 930,022 |
| Civil registration counters | 1,096,224 | 906,882 | 873,070 |

`case=official` uses the full register with no extra time at settlement stops. `case=plus15` adds a hypothetical 15 minutes at each settlement proxy before selecting the quickest option again. These are sensitivity cases. A real last leg could take longer. `proxy_residents` counts people for whom the chosen destination lacks a mapped service stop.

- [Settlement origins](data/reconciled/directory/access/centres.csv) covers 415 settlements, four services, both seasons and two travel modes. `walk` excludes vehicles and ferries. `mixed` allows vehicles wherever available on the road graph, walking elsewhere and ferries with G2 waits. Blank time and site indicate no route.
- [Resident results](data/reconciled/directory/access/places.csv) start at each of the 251,817 inhabited A4 entrances, include its effective walk and test both directions along its connecting edge. Each person supplies one unit of weight per run. `p50_min` is the median among reachable residents. `plurality_site` represents the most frequently selected stop group. `centre_min` and `centre_site` instead start at the settlement stop.
- [Quickest stops](data/reconciled/directory/access/catchments.csv) counts residents once per service, season and case. Several sites at a single proxy share one row. The first ID in lexical order represents that group. Read all the IDs in `tied_sites`, `centre_tied_sites` or `plurality_tied_sites`, separated by `|`. For example, Navaro’s `HF-213` represents both `HF-213` and `HF-214`. These counts cannot establish demand for one branch or replace the published catchment assignment.

The estimates use the [G2 network](REFERENCE.md). They differ from the historical commune-seat hospital calculation, which ends at town centres and omits G2’s added paths. They do not use a public timetable, test accessibility, estimate fares or account for opening hours, staff availability, queues or eligibility. All sites, people and journeys are fictional.

## Join to age and coastal exposure

The P2 adapter recomputes mixed, walking-only and Pyr ferry suspension (`FR-02`) times to the same 14 hospitals in both seasons. Only `dry_site`, `rainy_site` and the six travel-time fields in the P2 `doors` table change. Site IDs represent the normal mixed case. A blank time denotes no available route. The suspension leaves 10,218 residents without a route. Walking only leaves 18,594 without a route.

P2 `access/cells.csv`, `access/places.csv` and `access/summary.json` retain the P1 layout with the P2 age allocation. The coastal screen describes the building’s C3 cell. It does not flood roads or change journey times. The build checks both seasons’ 60- and 120-minute counts against the directory nationally and at each settlement.

## Rebuild

Use the project’s geospatial Python environment with GDAL, Shapely, NumPy, SciPy and PROJ. Use a new output directory. The last command requires the fresh unsealed P2 stage from `reconcile_population.build`, before any access outputs exist.

```sh
python -B tests/reconcile_sites.py
python -B tests/reconcile_sites_doors.py
python -B scripts/reconcile_sites.py data data/reference data/infrastructure "$stage/directory"
python -B scripts/reconcile_sites_doors.py data/reference "$stage/directory" "$stage/population"
```

Both commands read G2 in place. The first checks the sealed I1 inputs. The second accepts a private P2 database and refuses a sealed package. Neither edits the reference or P1.
