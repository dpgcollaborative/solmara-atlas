# Streets of Navaro and other settlements

[Compare Old Olive Road](../../index.html#navaro/1?block=olive&layout=compare) · [See the port](../../index.html#navaro/1?block=quay) · [Open the civic quarter](../../index.html#navaro/1?block=civic) · [Visit the garden streets](../../index.html#navaro/1?block=garden) · [Step into a shared court](../../index.html#navaro/1?block=court) · [Climb the western hills](../../index.html#navaro/1?block=hill)

## Show one street two ways

Start at Old Olive Road. Move the handle across the map, or focus it and use the arrow keys, Home and End. The camera, base map, original street names and scale stay fixed. Toggle **Street plan** to compare the ground footprints. Pick a roof on either side. **Register** and **Proposal** follow the same entrance ID between positions. **Back to entrance** brings a selected building back after a long pan.

The street plan rearranges 30,588 buildings in the city, rotating each with its lot, entrance and gate. It keeps all 247,200 residents, 68,667 households, building identities and floor counts. It protects service doors, the walk to the bank, the shelter exercise, sensitive sites and neighbouring settlements. The proposed city has 46 extra short street links, 56 footways and 28 paved courts, plus 100 outer links and 33 further connections in the street design. The trees, gardens, yards, façade details and wall heights illustrate a possible streetscape.

**Explore** opens an address in the street design. Select **Show registered position** to compare locations or **Show registered approach** where only the path has changed. A saved address link keeps the selected layout. Access, demographics, services, Delmira’s walk and the shelter exercise use the registered position. A building may be set back from the street named in its registered address. A nearby street in the guide helps the reader find an unnumbered building. It does not assign a new address. Each proposed gate has a geometric link to the street network. A line on the map gives no evidence of a legal right of way, a ramp, a particular width or travel time.

## From a city centre to open country

Open [7 Old Sparrow Way](../../index.html#explore/1?pick=ST-0649.22840) and zoom out until Rivara comes into view. The first streets have short runs of houses on both sides. Farther west, the houses follow a few lanes, with open ground between them. The design redistributes existing low-rise homes. It keeps the building count and each building's number of floors. A second storey does not imply a block of flats. Compare the house on Old Sparrow Way with [the apartment building in the port](../../index.html#navaro/2).

The [Réunion Landscape Atlas](https://portaildupaysage-lareunion.re/les-processus-enjeux-et-orientations-thematiques/les-paysages-agricoles/) shows both ribbons of development on hillside roads and clusters separated by farmland. [CNES on Saint-Denis](https://cnes.fr/geoimage/reunion-saint-denis-entre-mer-montagne-defis-dune-urbanisation-contrainte) shows how relief constrains expansion. In [Greater Suva](https://www.theprif.org/sites/theprif.org/files/2020-08/Fiji%20Greater%20Suva%20Transport%20Strategy%202015-2030.pdf#page=21), main roads organise much of the growth. Those places suggest testing the gradient in strips across individual edges. A circle around the city centre would average together an open hillside, the shore and a busy corridor.

Across the 415 settlements, the design moves 119,318 buildings, including Navaro's 30,588. Each moves once with its gate and lot. Eleven street settings vary the space left for gardens and how closely walls follow the road. Compare [a market town](../../index.html#explore/1?pick=ST-0516), [the coast](../../index.html#explore/1?pick=ST-0012), [irrigated fields](../../index.html#explore/1?pick=ST-0692) and [the highlands](../../index.html#explore/1?pick=ST-0904). The planting curves inside existing park boundaries. Façade openings, screens and roof details vary by building type.

The first pass fits plots to streets, with gate movements limited to 38 m outside Navaro. The second pass looks for an existing road with homes to one side and open ground beyond. It considers settlements with at least 160 entrances and 24 first-pass moves. In 257 settlements it replaces 23,988 earlier moves, each with one farther out, up to 415 m from the registered gate in the largest cities. The chance of a gap increases along each lane. Nearby lanes can join. The test uses the 100 m terrain grid, commune, coastline, water, mapped fields and existing development. It preserves the Old Olive sample and protects approaches from neighbouring places. No density or buildability survey is implied.

Local block plans complete the street layout in ten towns. They connect 260 short street sections and place 1,004 existing low-rise homes along them, including 238 from the second pass. Each change starts from the registered plot, so a revised gate never rotates a building twice. The new streets and gates appear in the district map, the detailed view and the proposed QGIS layers. They leave recorded addresses, paths and journey times unchanged.

## What we learned from real places

The [Saint-Denis urban study, page 14](https://www.agorah.com/upload/urbanisme/cahiers_urbains/2015_CahiersUrbains_SaintDenis_Centre.pdf#page=14) shows how a street can have a continuous edge and a mixture of gardens, storage space and infill behind it. [Page 38](https://www.agorah.com/upload/urbanisme/cahiers_urbains/2015_CahiersUrbains_SaintDenis_Centre.pdf#page=38) contrasts the grid in the historic core with streets that change direction beyond it. Navaro borrows this distinction. The port has tighter rows and working yards. Side streets connect the civic buildings. Tree-lined residential streets give way to shared courts and a looser pattern on the slopes. The [Greater Suva transport strategy](https://www.theprif.org/sites/theprif.org/files/2020-08/Fiji%20Greater%20Suva%20Transport%20Strategy%202015-2030.pdf#page=20) gives another example of a city where terrain shapes movement.

The comparison uses four 1.4 km by 1.4 km street samples from [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the Open Database License, retrieved 27 December 2026. All Navaro geometry comes from Solmara and the design rules. No other city’s footprints or street traces are in Maps.

| Sample | Buildings | Within 12 m | Aligned among those nearby | Median street gap | Median block |
| --- | ---: | ---: | ---: | ---: | ---: |
| Old Olive, register | 2,679 | 1,523 | 64.4% | 10.4 m | 0.46 ha |
| Old Olive, proposal | 2,679 | 2,214 | 92.3% | 7.4 m | 0.43 ha |
| Port Louis | 1,400 | 1,071 | 94.2% | 5.0 m | 0.53 ha |
| Saint-Denis | 3,878 | 2,036 | 93.9% | 11.1 m | 1.22 ha |
| Suva | 653 | 341 | 80.4% | 11.4 m | 1.09 ha |
| Moroni | 3,322 | 1,063 | 70.6% | 22.0 m | 0.68 ha |

For each building whose centroid falls inside the square, find the street centreline nearest that centroid. The street gap is the distance from the footprint to this line. Among buildings with a gap up to 12 m, count those with either axis of their minimum-area rectangle within 10° of the street direction. Estimate the direction using up to 8 m on either side of the nearest point. The measure captures wall alignment. A front door can face another way. Block area uses closed street polygons from 650 to 55,000 m². Footways are excluded from the new street count in this comparison.

These are neighbourhood samples with different building coverage, water, street classifications and slopes. Old Olive has smaller blocks than the four reference samples. The figures help diagnose a particular view rather than set a standard for the whole capital.

## Rebuild or update

The regular Maps build checks the design against its G2, P2, M2 and city inputs. The proposal is compact and sits inside the Navaro tile. Other tiles and stories share no transformed objects. After a reference update, review the anchor IDs, sensitive locations, render extents, minimum clearances and six camera positions before regenerating. Follow the [map build prerequisites](README.md#build-the-map). For the additional geometry pass, use Python 3.11 or newer with NumPy, Shapely 2.1 or newer, SciPy and pyproj.

```sh
node maps/explore/urban-source.mjs > ../navaro-source.json
python3 -B -W error scripts/navaro_plan.py ../navaro-source.json maps/explore/navaro-plan.json.gz
python3 -B -W error tests/navaro_city.py ../navaro-source.json
node --test maps/explore/urban*.test.mjs
```

The Python integration test compares the decoded file to a fresh export and checks the proposed lots, clearance and gate paths. Run the focused tests in `tests/navaro_*.py` individually. Only `navaro_city.py` needs the source argument. Rebuild Maps and run `node tests/maps_urban.mjs index.html` on the installed site and the equivalent check on the portable map.

### Rebuild the settlement plans

An ordinary build reads the saved designs. If it reports a source mismatch, first refresh Navaro if needed. Export the unmodified tiles into a new folder. Use a fresh output name for each generation. The Python steps below use NumPy, SciPy and Shapely.

```sh
node maps/explore/build.mjs --street-inputs ../street-inputs
uv run --no-project --with numpy --with scipy --with shapely python scripts/settlement_plan.py ../street-inputs/maps/tiles ../settlement-plans.json.gz
uv run --no-project --with numpy --with scipy --with shapely python scripts/settlement_edges.py ../street-inputs/maps/tiles ../settlement-plans.json.gz ../settlement-edges.json.gz
```

Review the counts and replace the two matching gzip files under `maps/explore/` together. The edge file checks the digest of the first pass. Both passes check their source tiles at build time. Use `--only` for local inspection only. Always generate both complete files for a release.

The local alignments in `street-blocks.json` use centimetres relative to each settlement origin. Each block pins the SHA-256 of its parent edge record as serialised by JavaScript. If it changes, check gate indices, lot clearance and street contacts before updating the plan. The `thin` list removes conflicting trees from the first pass and `prune` removes them from the second. The `plant` list adds trees beside the new streets. Bounds use national metres. Build and install the [site and tiles](README.md#build-the-map), then check the resulting geography.

```sh
for check in tests/settlement_*.py; do
  uv run --no-project --with numpy --with scipy --with shapely python -W error "$check" || exit 1
done
node --test maps/explore/{arterials,junctions,street-plan,parks,urban-architecture}.test.mjs
node tests/maps_settlements.mjs index.html --all
node tests/maps_urban.mjs index.html
```

To repeat the street benchmark, see [the sample centres and filters](../../scripts/navaro_comparison.py). For each key in `WINDOWS`, take an Overpass JSON extract with highway and building ways including full geometry across the square and a margin. Save as `KEY.json`. Use `python3 -B scripts/navaro_comparison.py --source ../navaro-source.json ../samples` to measure the register and the four local extracts. The proposal's measurement is in the output of the design build. OpenStreetMap edits and differences in extract boundaries can change the reference numbers.
