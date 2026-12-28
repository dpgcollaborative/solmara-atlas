# Finding a door in Solmara

**Current edition** · [Open the G2 address atlas](data/reference/addresses/Addresses.html) · [Register A4](data/reference/addresses/addresses.gpkg) · [Housing H3](data/reference/addresses/housing.gpkg) · [Settlement counts](data/reference/addresses/settlements.csv) · [Maps and simulations](REFERENCE.md)

For current visits, use the A4 door, its gate and [effective walk](data/reference/walks/effective.csv.gz). The switch to G2 retained household and building IDs. It changed 173,540 address labels. Search by an earlier name or number to find possible matches, then confirm the current location. An old address can refer to a different door today.

## Archived address atlas and design notes

The examples and counts below document A2 and H1. Use them to reproduce the earlier layout.

[Open the offline map](data/addresses/Addresses.html) · [Settlement counts](data/addresses/settlements.csv) · [Spatial register](data/addresses/addresses.gpkg.xz) · [QGIS project](data/addresses/Addresses.qgz)

**2026.7-A2 · 1 January 2026.** A field team can locate a gate, a programme designer can test an incomplete declaration and a planner can count households sharing an approach. Everything here is fictional. A mapped door, a bill and a statement about where someone lives answer different questions.

Open `Addresses.html` in a recent browser with `index.js`, `market.js`, `details.js`, `elevation.js`, `exercise.js` and the `places` folder beside it. The map opens from a file, with no server or network. Choose a settlement before searching. Use the examples menu to visit a case, click a roof, or use the arrow keys to pan and + and − to zoom. **Show path** fits the inferred walk from the blue door through the square gate to the public network. Technical details give identifiers for a later simulation.

**2026.7-H1 · Homes and shelter.** Choose **Explore an example** and look under **Housing and construction** or **Temporary shelter · Storm exercise**. The housing layer adds construction details to the same buildings. The exercise adds no residents or registered addresses.

[Housing counts](data/addresses/housing.csv) · [Housing GeoPackage](data/addresses/housing.gpkg.xz) · [Housing QGIS project](data/addresses/Housing.qgz)

## Rehearse a visit

| Start | Try this | What to watch for |
|---|---|---|
| [Marindi market](data/addresses/Addresses.html#ST-0516/MK-001/Stall%2012) | Switch from Stall 12 to Locker 7, then select the ATM entrance. | Four premises share the hall's main door. The ATM has its own exterior access. The cutaway uses the [market tour](marindi/README.md) for the stall position. Verandas, trees and merchandise are illustrated scenery. |
| [Orchard Lane](data/addresses/Addresses.html#ST-0516/PR-007) | Search for Orchard Lane before supplying number 6. | Number 4 is an assumption. Number 6 and PR-007 identify the rented home. In SCN-03 the first filing omits the number. The February refusal and corrected declaration are separate events in a possible continuation of the story. |
| [Navaro](data/addresses/Addresses.html#ST-0649/PR-009) | Find the shop and flats at [206 Pine Drive](data/addresses/Addresses.html#ST-0649/D-0649-198873/Shop%201). Search for `7 Customs Lane`, `Old Customs Way` and `PO Box 417`. | Two entrances claim the same wording. A former street name can still help find a building. The box is for letters. Searching for the box clears the residential pin and shows the delivery preference. |
| [Orvan](data/addresses/Addresses.html#ST-0904) | Walk the steps between terraces. Compare the direction from a landmark with the blue route. | Directions are approximate compass bearings and straight-line distances. There is no house number to correct here. A path can reach a trail without reaching a road. |
| [Pyr Village](data/addresses/Addresses.html#ST-0739/ID-004) | Choose **To the landing**. Compare the outreach point, nursing station and ferry. | The village centre and landing are about 5.3 km apart in a straight line. The jetty follows the final 32 m of the ferry alignment. A delayed report can travel after the visit. The child staying with a grandmother counts on Pyr once. |
| [Marovel](data/addresses/Addresses.html#ST-0907/D-0907-101774) | Follow East Terrace west, then look north to Cotton Terrace. Compare the older angled homes with the new plots. | Street edges follow the bends. The net racks stand beside Dune Terrace. The house number can be inapplicable even on a named lane. |
| [Eastmere](data/addresses/Addresses.html#ST-0012) | Choose the subdivision example. | An older plot description needs clarification before a particular door can be selected. A split or a move must not duplicate a household. |

The examples also cover two households sharing a meter and a dwelling, a renter without a bill, a home without a title, a temporary stay after displacement and a household that moved. Treat the cases as exercises. They establish no legal rules about admissible evidence, tenure or eligibility. Only the authored declaration follows the existing [scenario](data/country/scenarios.csv).

![Cotton, Dune, East and Fern Terraces near the net racks in Marovel](data/addresses/Marovel.png)

## Read a roof and a frontage

Select a building to compare its plan with a side view. Zoom in to see sheet seams, roof ridges, tank tops, awnings and repairs. Expand **Building history** to see a possible sequence of construction, extension and roof renewal. Elevations show the type of building. Their proportions, surroundings, windows and details are illustrative. A view of the sea in a drawing does not establish a sight line.

| Compare | Look for |
|---|---|
| [Navaro apartments](data/addresses/Addresses.html#ST-0649/D-0649-15062) · [Shop and home](data/addresses/Addresses.html#ST-0649/D-0649-198873) · [Western extension](data/addresses/Addresses.html#ST-0649/D-0649-12971) | A seven-storey block, a retail frontage and a patched roof within one city. Low buildings with four or more named flats also get an apartment frontage. |
| [Orvan](data/addresses/Addresses.html#ST-0904/D-0904-16574) · [Felo](data/addresses/Addresses.html#LC-010202-01/D-010202-01-101059) | Compare a short frontage on a stone terrace with a broader farmhouse. In Orvan 164 of 186 main buildings have metal roofs. |
| [Marovel](data/addresses/Addresses.html#ST-0907/D-0907-16616) · [Pyr Village](data/addresses/Addresses.html#ST-0739/D-0739-101919) | Look under a raised floor and through an open-sided home. Pyr has 533 metal roofs, 145 concrete, 62 thatched and 12 tiled among 752 main buildings. |
| [Orchard Lane](data/addresses/Addresses.html#ST-0516/PR-007) | The walk supplies the principal roofs for numbers 4 and 6 and 38 Jade Way. Number 4 has metal over the front rooms and a flat rear section. The map records the main covering. |

[See the city](data/addresses/Navaro.png) · [See the highland terraces](data/addresses/Orvan.png) · [See the island](data/addresses/Pyr.png)

### What the comparisons support

Each source counts a different thing. Solmara uses buildings as its unit. Its local mixes are design assumptions for simulation. The figures below illustrate why a single urban or remote style would be misleading.

| Reference | Observation and use in the model |
|---|---|
| [Statistics Mauritius, 2022 housing census, HBD04](https://statsmauritius.govmu.org/Documents/Census_and_Surveys/Census2022/HPC_TR_Vol1_Housing_Living_Yr22.pdf#page=26) · [Rodrigues](https://statsmauritius.govmu.org/Documents/Census_and_Surveys/Census2022/HPC_TR_Vol1_Housing_Living_Yr22.pdf#page=94) | Concrete walls and roof occur on 282,410 of 297,790 wholly or partly residential buildings in the Republic. On Rodrigues the count is 10,634 of 13,506, with another 1,560 having concrete walls and an iron or tin roof. Slabs occur in villages too. |
| [INSEED Comoros, 2017 census, table 3.4](https://www.inseed-comores.org/wp-content/uploads/2024/02/Rapport-Analyse-Menages-et-Habitat-RGPH-2017-aux-Comores.pdf#page=39) | Household shares for straw or leaf roofs vary from 17.5% on Mwali to 3.7% on Ndzuwani and 0.4% on Ngazidja. The table gives corrugated sheet 54.1% on Mwali. Allow different mixes even among islands. |
| [Parc national de La Réunion and CAUE, Mafate design guide](https://reunion-parcnational.fr/sites/reunion/files/2026-12/guide-complet-de-preconisations-architecturales-et-paysageres-pour-mafate.pdf#page=36) | The illustrations and guidance for mountain settlements inform the low pitched roofs, light additions and retaining walls along Orvan's steps. This is a design reference with no frequency estimate. |
| [Samoa Bureau of Statistics, 2016, tables 5 and 6](https://sbs.gov.ws/digi/5-2016CensusBriefNo.4.pdf#page=10) · [2021, H1.1](https://www.sbs.gov.ws/documents/census/2021/Factsheet-Samoa-PHC2021SBS_21112022_v4FINAL.pdf#page=16) | Iron roofs covered 7,992 of 8,424 dwellings in urban Apia and 10,987 of 13,767 on Savai‘i. Open walls are counted separately. In 2021 the census listed 2,173 open Samoan fale with extensions. Model open sides, roof and additions separately. |
| [Vanuatu National Statistics Office, 2020 census, §5.4.5](https://vnso.gov.vu/sites/default/files/2020_Vanuatu_National_Population_and_Housing_Census_-_Analytical_report_Volume_2.pdf#page=103) | Among private households, metal roofing reached 89.9% in urban areas and traditional roofing reached 50.8% in rural areas. Keep metal in the city and allow a wider rural mix. |
| [Fiji Ministry of Agriculture, 2020 agriculture census](https://www.fao.org/fileadmin/templates/ess/ess_test_folder/World_Census_Agriculture/WCA_2020/WCA_2020_new_doc/FJI_REP1_ENG_2020.pdf#page=12) | Among agricultural households, 37.3% reported permanent tin or corrugated iron walls and 34.1% wood. This supports both kinds of farm cladding. These are wall figures for agricultural households only. |

### Run a temporary shelter exercise

Open [Navaro after the storm](data/addresses/Addresses.html#ST-0649/shelter/initial) or [Orvan on foot](data/addresses/Addresses.html#ST-0904/shelter/initial). Choose a site date, then click a numbered pad or select it in the panel. Compare a tent with a tarpaulin over poles. Sites supplied on foot or by boat favour lighter kits in this exercise. Each active site has a water point and wash block.

![A temporary site in Navaro with a selected sheeted frame](data/addresses/Shelters.png)

Across nine locations, **1 January** shows open ground. On **12 February** there are 31 family tents and 27 sheeted frames. On **15 April** there are 31 transitional shelters with metal roofs and timber frames. On **1 October** all sites are clear. Select [recovery](data/addresses/Addresses.html#ST-0649/shelter/recovery) or [see a still](data/addresses/Recovery.png). Pad identifiers persist across phases. No household has been assigned to a pad. Living temporarily with family can leave no visible change on the map.

[IOM's March 2023 Vanuatu report](https://roasiapacific.iom.int/sites/g/files/tmzbdl671/files/documents/2023-03/IOM%20Sitrep-fin-20230328.pdf#page=1) records both evacuation centres and host families. The [Red Cross account of Cyclone Judy](https://www.ifrc.org/press-release/cyclone-judy-wreaks-havoc-across-vanuatu-red-cross-ready-respond) describes pre-positioned tarpaulins. [Recovery in Fiji after Winston](https://adore.ifrc.org/Download.aspx?FileId=163005#page=4) involved construction materials and local carpenters. These examples inform the sequence. Dates, kit ratios and site sizes are fictional.

The tent symbol represents the 16 m² main floor in the [UNHCR family tent brief](https://emergency.unhcr.org/sites/default/files/Family%20Tent.pdf#page=1). It omits two 3.5 m² vestibules and the full space for guy lines. A sheeted frame occupies a modelled 4 × 5 m pad. Sites use vacant ground off an existing approach, avoid mapped lots and channels, and leave pads clear of mapped walks. The screen checks perimeter samples below 12% grade, a 150 m stream setback and elevations of at least 10 m within 300 m of shore. Coarse terrain cannot establish site safety. Land permission, drainage, full equipment spacing, accessible routes, service capacity and hazards would need field assessment.

## Why a street field can be empty

Solmara's convention uses a building number and street, or a house name or landmark, followed by locality, commune and six-digit postcode, district and SOLMARA. Preserve leading zeros. The postcode is the digits of the commune code. A unit, such as Stall 12, refines the building address.

- [Samoa's street naming working group](https://mpmc.gov.ws/wp-content/uploads/2023/02/Street-Naming-Info-Paper.pdf#page=12) discusses several households on the same land and combining household and geographic information while protecting identity. A parcel, roof, entrance, dwelling and household have separate keys here.
- [Mauritius Post](https://www.mauritiuspost.mu/find-your-post-code/) starts its postcode search with the town or village. Solmara retains both the locality and the commune. Its six digits are fictional.
- [La Poste's account of Mafate on Réunion](https://www.lapostegroupe.com/fr/actualite/cyril-maillot-33-ans-rene-claude-augustine-40-ans-deux-postiers-extraordinaires) describes delivery on foot across isolated settlements. [France's address guidance](https://doc.adresse.data.gouv.fr/docs/mes-adresses/editer-une-base-adresse-locale/cas-d-ecole-numerotation-des-hameaux-et-lieux-dits) distinguishes numbering a hamlet from numbering its streets. In Orvan a useful landmark can stand on its own.
- [Vodafone Fiji's reference form](https://www.vodafone.com.fj/docs/default-source/mpaisa/reference-letter.pdf#page=2) describes a referee's limited role in confirming an address. [Vanuatu's civil registry](https://crim.gov.vu/services/registration-of-births) describes witnesses for a different claim, a birth without medical evidence. Keep evidence attached to the claim it supports.
- [ISO 19160-1](https://www.iso.org/standard/61710.html) provides a conceptual reference for aliases, lifecycle and metadata. This extension makes no standards conformance claim.

## Search across the country

The browser loads one settlement at a time. For a national lookup, use the standard-library Python tool from the Atlas root. If you have only the compressed register, run `xz -dk data/addresses/addresses.gpkg.xz` once. The existing GeoPackage is never overwritten by that command. Keep the unpacked file beside the QGIS project.

```sh
python3 -B scripts/address_search.py data/addresses/addresses.gpkg "MK-001 Stall 12"
python3 -B scripts/address_search.py data/addresses/addresses.gpkg "6 Orchard Lane Marindi" --json
python3 -B scripts/address_search.py data/addresses/addresses.gpkg "7 Customs Lane Navaro"
python3 -B scripts/address_search.py data/addresses/addresses.gpkg --near 301920 8857240 --limit 3
```

Search returns candidate doors and relative map links. Review competing results. Reverse lookup measures straight-line distance to a doorway in WGS 84 / UTM zone 44S (EPSG:32744). It cannot tell which path a visitor can use. The national tool returns no residential match for a PO box.

For a laptop or USB stick, run `python3 -B scripts/address_bundle.py data/addresses` and take just **Solmara-addresses.html** (about 66 MB). It includes all 415 places. Both versions decompress only the selected settlement. In the side panel, expand **Written address** to select the address with its unit and postcode. Preserve unknown numbers when a visit has yet to confirm them.

![Marindi Market Hall with Stall 12 selected and a walk to the perimeter street](data/addresses/Market.png)

## Join the register

The extension uses the [2026.7 national atlas](SIMULATIONS.md). Its `edition` table identifies the parent by SHA-256. Keep `../current/solmara.gpkg` beside the address directory for QGIS context. The project opens at the market. Bookmarks also visit Orchard Lane, Navaro, Orvan, Pyr Village and Pyr Landing. Enable **Walk to network** or the optional case and number layers as needed. The regional lines visible beneath the square in QGIS are generalised. The entrance walks join them outside the hall via the perimeter.

| Record | Key and interpretation |
|---|---|
| `localities` | `id` matches `places.place_id`. Retain the 415 anchors and their commune, district and province codes. The 4/12/66 boundaries remain in the parent. `area_ha` measures residential land only. |
| `lots` | 252,261 building lots. Join `place_id` and keep `neighbourhood` within the settlement. Names describe parts of town with no administrative authority. The parent still supplies all 844 cropland polygons. |
| `structures` | 276,936 footprints, including 24,675 detached stores sharing a yard. Join `parcel_id` to `lots.id`. Year, material, height and use are illustrative. No title follows from a polygon. |
| `doors` | 252,263 physical entrances. Join `building_id` to `structures.id`. `site_id` refers to a parent service. `basis` distinguishes authored premises, the assumed neighbour at number 4, and generated locators. A generated address on an existing service remains illustrative. |
| `gates`, `walks` | Join each by `door_id`. Walks start at the door, pass the gate at vertex two and reach a dry-season public `net_edges.id` at `fraction` of the projected line from its first vertex. |
| `lanes`, `landmarks` | Frontage lanes, paths, steps, inferred walking links, terrace edges and the jetty. The last two are scenery. 1,560 reference points support directions. Do not assign vehicle access from a street name. |
| `address_units` | 309,763 dwellings, 10,360 shops and 16 separately represented premises units. Join `door_id`. Ground level is zero. `premises` preserves all 17 operation IDs. PR-007 uses an existing dwelling. |
| `occupancy` | One current row per household. Join by `unit_id`. Use `valid_to IS NULL` at the baseline. One earlier row illustrates a move. 3,470 dwellings have two current households. |
| `address_cases`, `address_aliases` | 12 dated reports and events, plus historic or disputed wordings. Follow `context_door_id` to the case, `target_door_id` to a specified physical destination, and `door_id` to a label's referent. Validity intervals exclude the end date. A missing start means unknown. A filing date may differ from when a move took effect. |

For a crosswalk, match `lots.source_id`, `structures.source_id` and `doors.source_id` to the parent's `parcels.id`, `buildings.id` and `addresses.id`. All 16,772 original door references remain. For example, MK-001 is `D-0516-10948` and the ATM is `D-0516-10948X`. Keep the unit key for Stall 12. Neither a coordinate nor a rendered street string is a safe join.

IDs are issued once. Existing structures use the parent's fixed feature slots. New slots are reserved before removing obstructed pads, so infill does not renumber the rest of a row. Correct geometry and labels against the issued IDs. Preserve the previous wording with dates, and carry the household ID through a move. A fresh simulation with new parent features, a different layout or changed occupancy is a new allocation. Migrate its crosswalk explicitly before treating it as a successor.

**Comparing A1 with A2.** Both describe the same date. The new geometry keeps the original 16,772 entrance points, all door IDs, street assignments, numbers, units and household links. New houses have square corners, varied setbacks and occasional wings. The model adjusts some yard boundaries around older houses to make space for the lane. The original parent parcel remains available through its source ID. Detached stores are regenerated where they fit. Generated lane and link segments have edition-specific IDs because bends and junctions can join several earlier segments.

Repositioning landmarks and yard gates changes 20,100 generated locators, including [the house near Fern Terrace](data/addresses/Addresses.html#ST-0907/D-0907-16613), now described as 485 m south-west of the net racks. A revised direction in this edition does not imply a household move.

[See the houses and lane beside Fern Terrace](data/addresses/East-Terrace.png).

**Count the population once.** Sum `doors.residents` or count current occupancy. The [weighted national origins](HOMES.md) represent the same people. Never append their weights or repeat door totals across a one-to-many join. To find approaches whose grade needs checking, run this query against the unpacked file.

```sql
SELECT l.name, d.place_id, count(*) AS walks,
       sum(d.households) AS households, sum(d.residents) AS people
FROM doors AS d
JOIN localities AS l ON l.id = d.place_id
JOIN walks AS w ON w.door_id = d.id
WHERE w.max_grade_pct IS NULL
GROUP BY l.name, d.place_id
ORDER BY people DESC, d.place_id;
```

### Join construction and scenarios

Unpack both `.gpkg.xz` files in the address directory. Open **Housing.qgz** to see roof materials and the revised directions. Use its Navaro or Orvan exercise bookmark, enable **Shelter exercise** and switch **Phase** between **Initial shelter** and **Recovery**. Disable the group for baseline or closure. **Addresses.qgz** retains the original A2 view.

| H1 record | How to use it |
|---|---|
| `housing_edition` | Check `parent` against A2's `edition.version` and `sha256` against the unpacked `addresses.gpkg`. The search and export tools check the companion automatically when present. |
| `homes` | Join `homes.id = structures.id` once. All footprints, construction years and storey counts are identical. In H1 use `homes.roof` and `homes.height_m` in place of A2's estimates. The layer includes shops, offices and detached stores. Group by `kind` or join the original use before counting housing. |
| `waymarks`, `directions` | Join by landmark ID and door ID respectively. Use `coalesce(directions.label, doors.label)` with a left join. In 72 cases a coastal name was implausible inland. The 884 revised directions keep their previous wording as an alias. No ID or entrance moved. |
| `shelter_sites`, `shelter_paths`, `shelter_pads`, `phases` | Join by `place_id` for one site per exercise settlement. Use intervals from `valid_from` inclusive to `valid_to` exclusive, with a null end open. For the two active phases use the matching pad column and omit `removed`. Count water and wash facilities separately. Keep this inventory outside occupancy. |

[The model](scripts/address_housing.py) varies roof material by settlement, neighbourhood, construction year, building use and floors. It derives repeatable variations from stable identifiers. The western extension has its own mix. For a fishing locality above or at 100 m elevation or more than 2 km inland, the model uses farm or highland materials. These are assumptions at the settlement anchor. Household income, administrative evidence and tenure never select the roof. The [counts file](data/addresses/housing.csv) groups buildings by settlement, setting, kind, roof, form, wall and base.

The simulation assigns 152,736 roof renewals and 58,893 later wings. For a year before `roof_year`, use `original_roof` only from `built_year` onward. A later `extension_year` describes a possible history of an existing wing. Earlier footprints and prior occupants cannot be reconstructed from that field.

## Assumptions and checks

The pilot build covers 314,800 residents in 84,564 households. Density uses the parent residential envelope. Offices, service sites and the hall can add doors outside it.

| Place | Households per residential hectare | Entrances | Mean approach, metres |
|---|---:|---:|---:|
| Marindi | 23.6 | 10,100 | 412 |
| Navaro | 34.7 | 36,484 | 856 |
| Orvan | 8.7 | 186 | 103 |
| Pyr Village | 8.6 | 752 | 217 |
| Eastmere, a subsequent subdivision example | 17.1 | 15,063 | 515 |

1. Keep all existing footprints. Leave the 17 previously excluded housing roofs unoccupied. Fit additional paired frontages on eligible land within commune boundaries, keeping clear of farms, parks, existing routes and water. Screen new pads on the 100 m terrain model at a maximum grade of 25%. Follow the local slope on Orvan's 25 m grid, face coastal layouts along the shore, bend rural lanes and use a straighter subdivision layout in Eastmere. Navaro has denser central blocks, mixed-use buildings up to nine storeys in the city and a more irregular western fringe.
2. Reserve the nine authored households with their 24 residents. Allocate the remaining households within each settlement by floor-space assumptions, distance and use, then distribute the remaining population. The totals remain 313,233 households and 1,318,200 residents. [Statistics Mauritius, 2022 census atlas, chapter 5](https://statsmauritius.govmu.org/Documents/Census_and_Surveys/Census2022/HPC_AR_Vol4_Atlas_Yr22-041225.pdf#page=22) reports 410,221 housing units and 297,790 wholly or partly residential buildings, about 1.38 units per building. Here the ratio is about 1.23 occupied dwellings per housing or mixed building. Vacancies are not modelled. This is a scale comparison, not a local calibration.
3. Number the two sides of a street separately, retaining the authored numbers. There are 134,104 numbered doors, 3,821 where a number is unknown and 114,338 where numbering is inapplicable. The `missing` in the SCN-03 filing is different again. It describes a blank declaration at a numbered home. A search may return several candidates for the same directions or house name.
4. Reserve a 4 m width for local lanes. Bend around older buildings and join nearby through roads where there is room. Check the centre line against water, farms, parks, unsuitable terrain and commune limits before extending it. Dead ends and walking links remain where a through lane cannot fit. Route over a mesh of yards, lane junctions and open ground, favouring shared paths. Offer a wider search where streams divide the settlement. The checks found paths for every door without crossing buildings or water. These are possible walks. They can cross open yards or fields and need not follow the named street. They establish neither public rights of way nor wheelchair access. The [first-mile study](FIRST-MILE.md) uses different points and costs. Its hospital times remain unchanged.
5. The walk screen samples the 100 m grade grid at intervals up to 25 m. Of the 252,263 walks, 329 serving 412 households and 1,831 people lack a complete grade estimate. The highest complete estimate is 24.8%. Keep missing values unknown. Door flags use the building centre. Low coast means within 300 m of the ocean and below 10 m elevation. Near channel means within 150 m of modelled drainage. Steep ground starts at 12% grade. These thresholds describe screening scenarios. They cannot establish flood depth, building safety or actual step gradients.

## Rebuild and verify

Use the [national GIS environment](NATIONAL.md#rebuild), SciPy and a QGIS Python installation. Start with an absent or empty output directory. Add `--pilot` to the build and model audit for the first four settlements. The Marovel street audit and browser tests need the national build. Use a directory with a sibling `current/solmara.gpkg` to build the QGIS project. The browser test expects the national file and Playwright installed for Node. Set `SOLMARA_PLAYWRIGHT` to the module path when it lives outside this checkout.

```sh
python3 -B scripts/address_build.py output
python3 -B tests/address_footprints.py
python3 -B tests/address_streets.py
python3 -B tests/address_streets.py output/addresses.gpkg
python3 -B tests/address_model.py output
python3 -B tests/address_geography.py output/addresses.gpkg
python3 -B tests/address_paths.py --package output/addresses.gpkg
python3 -B tests/address_register.py --package output/addresses.gpkg
python3 -B tests/address_search.py output/addresses.gpkg
python3 -B scripts/address_project.py output
python3 -B tests/address_housing.py
python3 -B tests/address_sites.py
python3 -B scripts/address_housing.py output
python3 -B tests/address_housing.py output
python3 -B tests/address_search.py output/addresses.gpkg
python3 -B scripts/address_project.py output
python3 -B tests/address_project.py output
python3 -B scripts/address_export.py output
python3 -B tests/address_export.py output
python3 -B scripts/address_bundle.py output
node tests/address_market.mjs
node tests/address_roofs.mjs
node tests/address_details.mjs
node tests/address_elevation.mjs
node tests/addresses.mjs output/Addresses.html
node tests/addresses.mjs output/Solmara-addresses.html
xz -T1 -4 -k output/addresses.gpkg
xz -T1 -4 -k output/housing.gpkg
```

The first project build creates **Addresses.qgz**. Once the housing file exists the same command writes **Housing.qgz**. The site test uses the unpacked national A2 register in `data/addresses`. Use the original national parent for a rebuild. To verify the distributed files run `shasum -a 256 -c SHA256SUMS` from the address directory. The two unpacked GeoPackages and single-file browser copy are regenerable local files.
