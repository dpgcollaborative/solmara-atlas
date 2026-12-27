# How Solmara’s settlements grew

Open the **[national settlement histories](data/reference/Growth.html)** in a recent browser. The single file works offline. Type a place, commune, district or settlement ID and press Enter to open a match. Try **Play**, then **Compare 2026 layouts**. The slider compares the field register on the left with today’s G2 reference on the right. In 2026 use **Open in the address map** for the selected entrance. Choose a roof to inspect it. **Visit a later yard** takes you to a home or other site facing an earlier neighbour, where one exists.

![Odrena’s farm plots, new lanes and earlier buildings](data/growth/national/Odrena.png)

| Start here | What to look for | Preview |
|---|---|---|
| [Luryr, 1949](data/reference/Growth.html#LC-010304-05/1949) | The first modelled site appears by 1979. Three later yards face it by 1999. Seven current households share four sites. | [Hillside paths](data/growth/national/Luryr.png) |
| [Odrena, 1979](data/reference/Growth.html#ST-0692/1979) | Follow the branches between open plots. By 2026, 640 of 1,155 sites face older neighbours. | [Farming town](data/growth/national/Odrena.png) |
| [Vestrel, 1999](data/reference/Growth.html#ST-0272/1999) | Compare older buildings along Island Road with the next 1,376 sites. Switch to roof materials and zoom in to trace a gate. | [Market streets](data/growth/national/Vestrel.png) |
| [Eastmere, 2026](data/reference/Growth.html#ST-0012/2026/B-0012-05456) | Compare the waterfront office against the original tapered plan. The eastern subdivision remains intentionally regular. | [Waterfront](data/growth/BayStreet.png) |
| [Orvan, 2026](data/reference/Growth.html#ST-0904/2026) | Open **When a hamlet moves** to compare seasonal stays with relocation and gardens missing from a register. These are separate exercises specific to Orvan. | [Uplands](UPLANDS.md) |

## What G2 represents

**2026.8-G2** adds 409 settlements to the six G1 pilots. It is the [shared geography for maps and simulations](REFERENCE.md), with addresses A4, housing H3, climate C3 and the S1 terraces. The [field atlas](FIELD.md) on the left preserves the earlier 2026.8, A3 and H2 layout. Both sides keep the same households, building IDs and administrative hierarchy. It changes where many of them fit on the map. A changed location between layouts is no evidence that a household relocated.

| Coverage | Sites | Repositioned yards | Yards facing older sites | Households in 2026 | Residents in 2026 |
|---|---:|---:|---:|---:|---:|
| Original six | 63,408 | 54,316 | 12,901 | 105,711 | 397,942 |
| Additional 409 | 188,853 | 186,610 | 93,418 | 207,522 | 920,258 |
| All 415 | 252,261 | 240,926 | 106,319 | 313,233 | 1,318,200 |

The five snapshots contain 13,110, 84,952, 192,091, 237,929 and 252,261 main sites respectively. In 31 settlements the model has no site yet in 1949. This reflects the model's starting assumptions and the surviving stock. It cannot date a village’s actual foundation or recover past populations. The register supplies present-day construction histories. A purple diamond represents a possible earlier site with no known building plan.

### How the rollout varies by place

- The [growth sequence](#what-changes-over-time) and [reference studies](#evidence-behind-the-choices) below inform the national model. Eleven settings vary street spacing, route density, yard clearance, orientation and the chance of an earlier site. The pilots keep their own designs. The thresholds are fictional scenario choices.
- Shoreline patterns use the direction of the nearest coast. A settlement centre within 2 km of the sea and below 100 m can qualify. This distinguishes 73 shoreline places from 36 inland places in fishing communes, and 14 port approaches from five inland industrial locations. Farm tracks, irrigated plots, urban infill, outer neighbourhoods and market streets use different spacing and rates of early settlement.
- All 47 highland and 12 outer-island settlements retain pedestrian local access. Other settlements can acquire wider lanes as demand grows. An isolated group of proposed streets needs a gate within 55 m to open. In eight small settlements there are only approaches to regional routes. There is no assumption of relocation or unregistered farming across all mountain communities.
- The new plans keep linked stories, services, aliases, exercise sites and all 26 terraced home anchors clear of new development. Existing pilot walks reserve space across settlement boundaries. Sites that compete for scarce land can use smaller whole compounds. The model targets 22% of clear land for trimmed yards where pressure is high, subject to floor space. It moves the doors, gates and outbuildings with each compound. A further 61 inherited angled plans fit whole buildings into existing yards.
- All newly modelled homes meet the scenario target of 48 m² per household across residential floors. The unchanged G1 layouts include [103 smaller Marindi plans](data/growth/national/floor-review.csv) serving 206 households. The smallest provides 32.91 m² per household. This target is a modelling choice, with no legal or eligibility meaning.

## National GIS and simulation guide

Open **[Growth.qgz](data/growth/national/Growth.qgz)** with `growth.gpkg` beside it. To restore a missing database, use `xz -dk data/growth/national/growth.gpkg.xz` from the atlas root. The [country bookmark](data/growth/national/Solmara.png) shows all 415 places against the 12 field districts. Use one of 12 settlement bookmarks or zoom closer than 1:35,000 for the selected year. Enable gates and walks under 2026. The [checksums](data/growth/national/SHA256SUMS) cover the portable files including the compressed database.

- [Settlements](data/growth/national/settlements.csv) contains one row per place. Import the six-digit postcode as text. `foot` applies to local routes. Counts include non-residential sites. [Phases](data/growth/national/phases.csv) contains 2,075 place and year combinations, with local lengths from browser geometry rounded to decimetres.
- The [layer guide](#gis-and-simulation-use) below describes the shared schema. For G2 join `localities.id` to `place_id`, use [A4](data/reference/addresses/addresses.gpkg) for current addresses and active occupancy and [H3](data/reference/addresses/housing.gpkg) for housing attributes. `districts.id` is the field district code. The projected coordinates use EPSG:32744. The four `inputs` rows identify the field, register, housing and original G1 databases by digest. Never sum weighted origins, alternative layouts or multiple snapshots.
- All 276,936 buildings fit inside their yards. All 252,263 walks pass through the correct gate and reach a walkable regional edge. The checks use a 1 mm tolerance for edge contacts and yard interiors. All active local networks connect in each snapshot. A line through a narrow gap does not demonstrate practical access. Use [effective walks](data/reference/walks/effective.csv.gz) for travel. The source database retains the earlier address wording. The current [comparison](data/reference/comparison.csv) uses the revised exposure and travel estimates.
- The 26 terrace plots retain their footprints, doors and gates. Their walks beyond the gate change, with 12 reaching a different regional edge. The 100 m elevation grid flags these same 26 occupied buildings above 25% grade at all three sampling spans. Another 6,469 have incomplete samples. Among walks, 11,171 reach the 12% review threshold and 89 have unknown grade. These figures describe model terrain before any local grading.
- Marindi’s market and Orchard Lane walks and 38 Jade Way remain aligned with the field edition. The pilot Market Square lane shares its 392 m perimeter with nine regional edges. Count that perimeter once when combining networks. Regional geometry can also repeat where settlement views overlap. Use the G2 regional network and its household access overrides for current journeys.

### Rebuild G2

Use the [GIS environment and helper](#rebuild-and-verify) below. Keep the unpacked field edition in `data/field`, the original unpacked G1 in `data/growth`, and the country blocks, built-up zones and national terrain in place. Start in the atlas root with a fresh output directory. These commands reproduce the [archived timeline](data/growth/national/Growth.html) before A4. [Rebuild the linked edition](REFERENCE.md#rebuild-outside-the-checkout) to use current labels. The diagnostic `--places` option builds a subset. The national viewer requires all 415 places.

```sh
out="growth-national-output"
growth_python tests/growth_rollout.py
growth_python scripts/growth_national.py "$out" --workers 6
growth_python tests/growth_geography.py "$out/growth.gpkg" --national
growth_python tests/growth_nation.py "$out/growth.gpkg"
growth_python scripts/growth_export.py "$out"
growth_python tests/growth_export.py "$out" --national
QT_QPA_PLATFORM=offscreen growth_python scripts/growth_project.py "$out"
QT_QPA_PLATFORM=offscreen growth_python tests/growth_project.py "$out"
mise exec -- node tests/growth.mjs "$out/Growth.html"
xz -T1 -5 -k "$out/growth.gpkg"
```

## Original six pilots · G1

Open **[Settlement histories](data/growth/Growth.html)** in a recent browser. The file works offline. In Marovel, choose **Compare 2026 layouts** and slide the divider across Island Road. On the left the register puts nearly every new house along a planned street. On the right narrow approaches lead to later yards behind older houses. Both sides account for the same people.

![The register and the growth model at the same scale in Marovel](data/growth/Compare.png)

Close the comparison and press **Play**. Look for an early cluster, the first path into it, and gaps that fill a generation later. Zoom in, choose **Visit a later yard**, then **Earlier neighbour** or **Show walk**. Use the last map tool to switch from construction dates to roof materials. An earlier site is a purple diamond. It marks a possible predecessor whose building plan is unknown.

**2026.7-G1 is a fictional alternative to the [address atlas](ADDRESSES.md).** It uses the national 2026.7, address A2 and housing H1 editions. G1 relocates 54,316 of 63,408 yards in six places. The comparison shows two possible layouts in 2026. It is not a record of 54,316 families moving. Use the original register for issued addresses, the national edition for population and G1 to explore another pattern of growth.

## Six walks

| Open the map | What to look for | Main sites in 1949 → 2026 | Preview |
|---|---|---:|---|
| [Marovel](data/growth/Growth.html#ST-0907/1949) | Small centres gradually coalesce. A gate can face a neighbour across a court. | 45 → 824 | [Village](data/growth/Marovel.png) |
| [Orvan](data/growth/Growth.html#ST-0904/2026) | Follow the hillside paths. Open **When a hamlet moves** for [two residence scenarios and an incomplete garden register](UPLANDS.md). | 14 → 186 | [Terraces](data/growth/Orvan.png) |
| [Pyr Village](data/growth/Growth.html#ST-0739/1979) | Compare the older cluster with branching paths and later infill. The jetty is beyond the village view. | 63 → 752 | [Island](data/growth/Pyr.png) |
| [Marindi](data/growth/Growth.html#ST-0516/2014) | The market site precedes its current hall. Search for 6 Orchard Lane to return to the 2026 walk. | 535 → 10,099 | [Market](data/growth/Marindi.png) |
| [Navaro](data/growth/Growth.html#ST-0649/1999) | Compare a dense centre with newer frontages at the edge. Select a roof to check its storeys. | 1,245 → 36,484 | [Port city](data/growth/Navaro.png) |
| [Eastmere](data/growth/Growth.html#ST-0012/1999) | Switch to 2014. The planned eastern subdivision opens in 2007. It has 1,690 sites by 2014 and 4,436 by 2026. | 286 → 15,063 | [Subdivision](data/growth/Eastmere.png) |

![Door approaches and an earlier neighbour in Marovel](data/growth/Yard.png)

### An angled plot on Island Road

Open [the first waterfront office](data/growth/Growth.html#ST-0012/2026/B-0012-05456), zoom out twice and choose **Compare 2026 layouts**. The original subdivision model used the shape left over after cutting a building rectangle at the site boundary. That left two offices tapering to narrow tips. G1 fits a complete building inside each yard. The extra space remains outside the walls. [See the revised block](data/growth/BayStreet.png).

Across the pilots, 236 inherited plans now use rectangular blocks or joined wings. The fit checks for corners more than six degrees from square after simplifying small kinks. It keeps generated dwellings above the allocation of 48 m² per household across residential floors. The door moves to a visible wall and the walk rejoins its original gate. The yard and the rest of the walk stay fixed. Authored locations, linked cases and aliases, named service sites and the immediate Orchard Lane scene keep their existing footprints. Some of those outlines remain irregular.

## What changes over time

1. **Find room for settlement.** Retain the administrative boundaries, protected services, authored cases, market square, shelter exercises, the immediate Orchard Lane scene and the eastern plan. Screen against terrain, water, parks and cropland. Reserve regional approaches and keep their lines outside the market perimeter. The regional routes, landscape and landmarks are undated present-day references throughout.
2. **Trace possible routes.** Bend an irregular network of junctions around obstacles. Give travel across steep ground a higher cost. Favour terraces in Orvan and routes from small centres elsewhere. Keep paths in both Orvan and Pyr. Eastmere deliberately retains a regular street plan in New Gardens. Future corridors influence early choices, so this is a constrained reconstruction with a known end state.
3. **Settle in waves.** Start some early homes on hypothetical older sites dated 1910–49. The housing edition supplies construction years from 1950. Place sites in five cohorts ending in 1949, 1979, 1999, 2014 and 2026. First occupation favours the centres. Later offers compete for remaining space near paths and older neighbours. Keep a single yard clear of all other yards. A neighbouring yard link records the direction that influenced placement. It says nothing about kinship, tenure or a shared gate.
4. **Fit the buildings.** Move and rotate each plan with its door, gate and stores. Recut some gardens. Replace long sampling strips with smaller house plans at 439 anonymous housing sites on Pyr and 1,225 in Marindi, retaining the units and storeys. Some long civic buildings and straight regional roads remain. Detached stores cannot precede the main site. An assumed earlier roof material can change, while the footprint represents the final plan. No demolished stock or historical population is inferred.
5. **Open local paths.** Split generated routes at junctions and into sections up to 120 m. Use the first adjacent site within 34 m, bringing forward any links needed to reach an older route. A section with five distinct nearby plots can become a lane five years after the fifth appears, subject to the 2026 cutoff and the pedestrian-only exceptions. Retained streets have their own opening dates. New Gardens cannot open before 2007. Sections with no nearby demand default to 2025 unless needed to connect earlier paths. These dates, thresholds and distances are scenario choices.
6. **Walk out in 2026.** A door connects to its own gate. From there, favour shared paths to a walkable regional edge. Where the mesh misses a connection, test visible gates and turns around obstacle corners. Thin lines near a door show the approach up to its first route vertex. **Show walk** continues to the regional network. The walking lines assume that open space between yards is passable. Very narrow gaps can pass the centre-line test. No clearance, safety, year-round availability, rights of way or wheelchair access is established.

## Evidence behind the choices

The sources suggest different ways settlements grow. They supply no dates, densities or thresholds for Solmara.

- **Samoa.** [Van der Ryn, figure 5 and discussion](https://lir.byuh.edu/index.php/pacific/article/download/3234/3170/6383#page=26) describes fronts oriented towards communal space and the competing pull of roads. That suggests looking for two orientations within one village. The [Aleipata Itupa i Luga district plan, pp. 13 and 28](https://www.mnre.gov.ws/wp-content/uploads/2025/03/Aleipata-Itupa-i-Luga_SIGNED_Formatted_WITH-MAPS_August-2018.pdf#page=13) also distinguishes facilities that moved inland from proposed improvements. The pilots do not assign this event to Pyr.
- **Comoros.** [CNES satellite interpretation of Grande Comore](https://cnes.fr/geoimage/comores-grande-comore-une-ile-peripherique-position-strategique-face-developpement-0) distinguishes the denser centres of Itsandra, Moroni and Iconi in a connected coastal settlement. Marovel explores how smaller centres could meet along an axis.
- **Mauritius.** The [Camp Bouvet assessment, pp. 12–13](https://environment.govmu.org/Documents/eia/eiareports/campbouvet/c2.pdf#page=13) describes planning policy for clustering and filling gaps. It informed the contrast between infill and an explicitly released subdivision. A policy cannot establish what was actually built.
- **Fiji.** [UN-Habitat’s Greater Suva profile, p. 26](https://unhabitat.org/sites/default/files/download-manager-files/FijiGreater%20Suva%20Urban%20Profile.pdf#page=26) describes pressure on inner-city land alongside newer settlements on connecting roads. Navaro combines intensification and outward growth. [Vunidogoloa, figure 15.2](https://www.usp.ac.fj/discipline-of-law/wp-content/uploads/sites/80/2024/11/Chapter-15.pdf#page=8) illustrates a different process, the relocation of a community. This calls for dated changes of residence, as in the separate Orvan exercise.
- **Vanuatu.** [The 2002 settlement study, figure 3.2 and paragraphs 26–34](https://mjcs.gov.vu/images/research_database/Vanuatu_Squatter_Settlement_Study_2002.pdf#page=22) compares established Seaside and faster-growing outer areas of Port Vila. A [later project proposal, note 70](https://documents1.worldbank.org/curated/en/941521648046668260/pdf/Vanuatu-Affordable-and-ResilientSettlements-Project.pdf#page=57) sets out a main crescent with branches and pedestrian access. These support testing both incremental building and a planned extension.
- **Réunion.** The [Bas Mafate route sheet, pp. 1–3](https://randotectec.reunion-parcnational.fr/data/api/fr/treks/6540/boucle-des-ilets-du-bas-mafate.pdf) follows paths past inhabited places, turnoffs and a footbridge. This informed Orvan’s branches and foot-only access. The [terrain model](TERRAIN.md) supplies the slope here.

## GIS and simulation use

Open [Growth.qgz](data/growth/Growth.qgz) with **growth.gpkg** beside it. If needed, extract [growth.gpkg.xz](data/growth/growth.gpkg.xz) with `xz -dk data/growth/growth.gpkg.xz`. Choose a settlement bookmark and one year group. Gates and walks are optional under 2026. [phases.csv](data/growth/phases.csv) reports cumulative sites, standing main buildings, later yards, planned sites and kilometres of local paths and lanes. Lengths use the browser’s 0.1 m rounding and exclude regional lines and the jetty.

| Layer | Join and interpretation |
|---|---|
| `lots` | `id` matches A2. Filter `first_year <= year`. For `process='court'`, `parent_id` points to an earlier site in the same settlement. There are 12,901 such links. |
| `structures` | `parcel_id → lots.id`. A building stands from `built_year`. Use H1 `homes.id` for the roof sequence. `locked=1` preserves the A2 geometry. A refitted building has `locked=0` on an `anchor` lot. Recompute any world coordinates or orientation from G1. |
| `doors` | `building_id → structures.id`. Use `id` for A2 units. `reference_label` is the old lookup string. Directions and numbers can point elsewhere after a move. |
| `gates`, `walks` | Join each to `doors.id` via `door_id`. Use `edge_id` for the national edge. `distance_m` includes the door and gate. |
| `lanes`, `axes` | Local IDs are specific to G1. Filter on `first_year` and use path symbology until `upgrade_year`. The `axes` layer clips regional lines to the study area, with multiple parts possible per edge. |
| `inputs` | Three input edition names and SHA-256 digests. All geometry is in metres, EPSG:32744. |

The six settlements contain 105,711 current households and 397,942 residents, already included in the national totals. Join only active A2 occupancies. Do not add weighted national origins, the alternative scenarios or past snapshots. The 63,408 main sites include non-residential uses. There are 64,454 footprints including 1,046 stores. The market has two doors. The Orchard Lane pair, 38 Jade Way and both market walks keep the original geometry.

The checks cover the six pilot populations, ID sets, 4/12/66 administrative hierarchy, non-overlapping lots, roofs within lots, protected locations, gate connections and all 30 local networks. All 63,409 walks reach eligible regional edges within 1 mm in model coordinates. Walks avoid other yard interiors and local lines avoid all yard interiors at a 1 mm tolerance.

The terrain grade is the maximum sampled ground slope. Sampling uses intervals up to 25 m on the 100 m model and 12.5 m on Orvan’s 25 m tile. Of the walks, 5,039 reach the 12% review threshold. Grades remain unknown for 10 walks in Navaro, two in Eastmere and the Pyr Landing jetty. No national travel times or hazard assignments have been recalculated for moved sites.

## Rebuild and verify

Use the [national GIS environment](NATIONAL.md#rebuild), SciPy and the [unpacked A2 and H1 files](ADDRESSES.md#rebuild-and-verify). Point `QGIS_PYTHON` to QGIS Python with matching PROJ and GDAL data. Set `SOLMARA_PLAYWRIGHT` to the installed Playwright module if needed. Start from the atlas root with a fresh output directory.

```sh
growth_python() {
  mise exec -- uv run --no-project "$QGIS_PYTHON" -B "$@"
}
out="growth-output"
growth_python tests/growth_model.py
growth_python tests/growth_refit.py
growth_python tests/growth_spines.py
growth_python tests/growth_uplands.py
growth_python scripts/growth_build.py "$out"
growth_python tests/growth_geography.py "$out/growth.gpkg"
growth_python tests/growth_history.py "$out/growth.gpkg"
growth_python scripts/growth_export.py "$out"
growth_python tests/growth_export.py "$out"
QT_QPA_PLATFORM=offscreen growth_python scripts/growth_project.py "$out"
QT_QPA_PLATFORM=offscreen growth_python tests/growth_project.py "$out"
mise exec -- node tests/growth.mjs "$out/Growth.html"
xz -T1 -4 -k "$out/growth.gpkg"
```

[Checksums for the packaged files](data/growth/SHA256SUMS) cover the compressed GeoPackage, viewer, project, previews and CSVs. The browser reads no external files. Only the GIS project needs the unpacked GeoPackage.
