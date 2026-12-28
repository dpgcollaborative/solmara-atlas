# Orchard Lane, Marindi

[Walk the current G2 street](../world/index.html#orchard) or [start at number 4](../world/index.html#ST-0516/D-0516-10584). Choose **Routes** and **Orchard Lane** for the 200 m walk on the current Atlas. The [district guide](../world/README.md) explains how the G2 geometry stays aligned with the register. The study below preserves the earlier A2 street and its A1 comparison.

[Open the walk](index.html) in a browser with WebGL 2. At the mango tree, choose **Compare** and move the divider. This shows a fixed view from [Marindi Explorer](../explorer/README.md) beside the new street from the same camera position. Both sides use daylight. Closing the comparison restores your position and weather.

Choose **Walk 200 m** to start west of the tree and finish at the gate of number 6. Pause, drag the distance slider or change speed. Move or turn to leave the guided walk. The speaker switches on the sound of the street or rain. The map shows north at the top.

| Action | Controls |
|---|---|
| Look and zoom | Drag to turn. Scroll or pinch to zoom. |
| Walk | W and S move, A and D turn, Q and E sidestep. Hold Shift to run. Use the touch arrows on a phone. |
| Jump | Choose the map or press M. Pick one of six views or tap the gold line. The title returns to the mango tree. |
| Hide controls | Press H or choose the frame icon. Press H again or tap the view to return. |
| Check editions | Open the information panel. The last line names the source layers. |

## Read the street against the register

The [national Atlas](../NATIONAL.md) provides the terrain and street network. The [address and housing packages](../ADDRESSES.md) provide the footprints, entrances, gates, approaches and building profiles. The walk uses an offline snapshot. It makes no network requests and writes nothing back to the register.

| Visit in the address map | In the walk | Principal roof |
|---|---|---|
| [4 Orchard Lane](../data/addresses/Addresses.html#ST-0516/HH-0000001) | The veranda with the bicycle at the second stop. The house number is a model assumption. | Red metal over the front rooms, with a flat section behind |
| [6 Orchard Lane](../data/addresses/Addresses.html#ST-0516/PR-007) | The rented home at the end of the walk | Clay tile |
| [38 Jade Way](../data/addresses/Addresses.html#ST-0516/D-0516-134805) | Across the forecourt from number 4, with a separate entrance around the corner | Clay tile |

Both registered branches of Orchard Lane are footpaths. The opening stretch crosses an illustrated paved forecourt, then follows School Lane, Market Street and the registered path to number 6. The 200 m describes the camera route. It carries no travel-time estimate or claim of public vehicle access. Free movement extends 23 m from the route. The pedestrians and courier follow animated paths and can overlap a visitor.

One unit is one metre. X increases east and Z increases south from Marindi Market Hall. Y increases upwards. The local terrain uses the 25 m grid. The distant skyline uses the Explorer's coarser elevations and vertical exaggeration. Paving, street furniture, gardens, occupants, lighting and weather are artistic choices. The roofs of the three featured houses use the profile finish and ridge height. Surrounding buildings use simplified geometry and roof materials. Individual home details depend on this edition's walls, entrances and orientation.

## Check for changes

Use the [national GIS Python environment](../NATIONAL.md#rebuild) with the matching unpacked GeoPackages. Run from the Atlas root.

```sh
python -B orchard/bake.py --addresses data/addresses/addresses.gpkg --housing data/addresses/housing.gpkg |
  node orchard/refresh.mjs --check -
```

A successful check prints the national, address and housing editions. The exporter checks both parent editions and file checksums. It joins buildings by source or assigned ID and checks footprints, place and floors before attaching the separate housing fields. Omitting `--housing` gives the address-only Explorer input for comparison.

The read-only check lists changed records, even if the version string is unchanged. For an existing district export, give its filename in place of `-`. Check changed features against the register before replacing the snapshot. A moved entrance, reordered principal footprint, changed roof type, lost junction or blocked route needs review. Preserve the address keys when adapting a model. Recheck the neighbouring facades and path clearances in the browser.

For a separate national edition, use that edition's district exporter to verify its own national package and addresses first. Pass the resulting dictionary and the two companion file paths to `orchard.bake.with_housing(data, addresses, housing, expected_version=edition)`. Supply the housing edition declared by that release. This function updates and returns the dictionary in memory. Pipe its JSON to the same `--check -` command. An edition change alone produces a difference. A failed geometry check identifies a place to review before adopting the new edition.

## Rebuild and verify

```sh
python -B tests/orchard_bake.py --housing data/addresses/housing.gpkg
python -B orchard/bake.py --addresses data/addresses/addresses.gpkg --housing data/addresses/housing.gpkg |
  node orchard/refresh.mjs --write -
node --test tests/orchard*.js
node tests/orchard.mjs
node orchard/bundle.mjs Orchard-Lane.html
node tests/orchard.mjs Orchard-Lane.html
node orchard/render.mjs Orchard-Lane.mp4 Orchard-Lane.png
```

Only `orchard/district.js` is replaced by the refresh. The bundle and film commands each expect new output names. Set `SOLMARA_PLAYWRIGHT` to an absolute module path if Playwright is installed elsewhere. The browser checks use Chromium. The optional 24-second film uses FFmpeg and the same scene at 30 frames per second. Its PNG argument is optional.

- [Export](bake.py) reuses the [district exporter](../explorer/bake.py). [Refresh](refresh.mjs) crops it to the neighbourhood. [Route](route.js) validates the featured houses and constructs the path in metres.
- [Street](street.js), [public works](public.js), [houses](houses.js), [neighbours](neighbours.js), [planting](gardens.js) and [people](life.js) share the same ground and lot geometry. [World](world.js) combines them with the existing building kit, frontages and skyline. [Finish](finish.js) adds material textures, shadows at contact points and approximate wet reflections.
- [Walking controls](walk.js) and the [map](map.js) use the same path. For a different neighbourhood, change the crop, local anchors, planting and traffic paths, then review the camera stops and [film](render.mjs). The comparison image is a fixed capture of the original A1 Explorer. Recapture it if the reference view changes.

Use the speaker control to hear the street. The two background loops, the passing bike and two groups of indistinct voices were generated with Sound for this scene. The [mixer](sound.js) follows the rider and the people relative to the listener. The film uses the same mix. There is no music. The single-file export includes the [Atlas licence](../LICENSE), [Azgaar notice](../licenses/Azgaar-MIT.txt) and [Three.js licence](../miniature/vendor/three/LICENSE).
