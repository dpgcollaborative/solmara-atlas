# Explore Marindi

[Open the explorer](index.html) in a browser with WebGL 2. Choose **Fly to Stall 12** to cross the Marindi River, descend into Market Square and visit Elvessa Corgan. The 30-second camera move follows the last part of the [market film](../marindi/README.md). You can leave the flight at any time.

## Three visits

- Find [4 Orchard Lane](index.html#ST-0516/HH-0000001). **View approach** shows how to reach the door from School Lane. A separate point marks the start of the journey to the market. The house number is a model assumption. Compare the [rented home at 6 Orchard Lane](index.html#ST-0516/PR-007).
- Visit the south entrance of [Marindi Market Hall](index.html#ST-0516/MK-001), [Stall 12](index.html#ST-0516/MK-001/Stall%2012) and the [exterior ATM](index.html#ST-0516/AT-002). They occupy one building. The ATM has its own entrance. A local checkout links to the matching door in the [address register](../ADDRESSES.md). The single-file version includes its own approach maps.
- Go to **Island Road**, open **Journeys**, then close the bridge. Watch the barrier appear, compare the two roads from Varen and ride the local part of the detour. Switch to rain and check how the walk from Orchard Lane changes.

| Action | Controls |
|---|---|
| Look around | Drag, or use the left and right arrows. In a car the camera returns behind the car after a drag. |
| Walk or fly | W and S move, A and D turn, Q and E sidestep. Arrow keys also work. Hold Shift to run. Use the touch arrows on a phone. |
| Drive | W accelerates, S reverses, A and D steer, Space brakes. Hold Shift for extra speed. Entry places the car on a nearby road. |
| Change height or zoom | Scroll, pinch, or choose + or −. |
| Find a building | Search by name, address, Atlas key or door ID. Tap a roof in the model or the district map. |
| Open a map | Choose the small map or press M. Pick an empty spot to fly there. |
| See a panorama | Street view opens the nearest of three scenes. Use the arrows alongside the panorama caption to change locations. Walk returns to the 3D street. |
| Control a trip | Pause, seek or change speed. Take over with the movement controls. Escape closes a panel, leaves playback or returns to the overview. |
| Clear the screen | Press H or choose the eye. Press H again or tap the view to return. |

## How to read the model

The square extends 500 m each way from market site MK-001. One scene unit is one metre. X increases east, Z south and Y up. The surrounding 100 m strip keeps houses and bridges visible near the boundary. The **898 entrances** refer to doors inside the square in the 2026.7-A1 build. The number of entrances differs from the number of structures and says nothing about occupancy.

The [national Atlas](../NATIONAL.md) provides the 25 m terrain, road network, river reaches and bridge positions. The 400 m outdoor mobile grid assigns the same reliable 4G class throughout this district. It cannot resolve signal strength at a door. The square is levelled for the existing market set. Beyond the detailed area the skyline uses a 200 m sample of national elevations, with vertical exaggeration up to 2.14 times. Street widths, the 28 m channel, banks, bridge construction, plants, materials, interiors and weather effects are illustrations.

The [address model](../ADDRESSES.md) adds neighbourhood lanes, gates, entrances, walking approaches, building uses, floors and roof types. Number 4 keeps the red metal roof of the original visual study, where the generated register says concrete. The exterior door mesh may sit a few metres along a wall to fit the architecture. The approach plan uses the registered point. Some approaches continue outside the playable boundary. A line on the plan does not certify passability in the illustrated terrain.

The [routing model](../TRANSPORT.md) supplies six complete estimates. Each comes from a separate run of the Atlas router. These estimates include the journey beyond the playable square. The viewer switches among the saved results. It does not calculate arbitrary new trips or infer travel times from animated traffic.

| To the market | Dry | Rainy |
|---|---:|---:|
| Walk from the Orchard Lane meeting point | 574 m · 9.5 min | 654 m · 13.1 min |
| Drive from Varen | 8.3 km · 10 min | 8.3 km · 13 min |
| Drive from Varen with the Island Road bridge closed | 51.5 km · 74 min | 51.5 km · 109 min |

Playback ends the drive on the perimeter street. The camera walk continues along the perimeter to the public entrance. The regional graph ends at the hall centre. Playback percentages refer to the animated portion. Modelled traffic follows the street lines and avoids a closed bridge. Cars and pedestrians can overlap the player. There is no live traffic feed or traffic simulation.

The three dry morning panoramas are separate AI interpretations of the same locations. They can differ from the 3D street, particularly at the image seam. The buildings and lighting in these images do not change with the Atlas.

## Rebuild or adapt

Use the [national GIS Python environment](../NATIONAL.md#rebuild). Expand the [address package](../ADDRESSES.md) if only the compressed version is present. From the Atlas root, create a candidate file, verify it, then replace the generated snapshot.

```sh
python -B explorer/bake.py --addresses data/addresses/addresses.gpkg > explorer/district.next.js
python -B tests/explorer_bake.py --addresses data/addresses/addresses.gpkg --snapshot explorer/district.next.js
mv explorer/district.next.js explorer/district.js
node --test tests/explorer*.js tests/test_marindi*.js
node tests/explorer.mjs
node explorer/bundle.mjs Marindi-Explorer.html
node tests/explorer.mjs ../Marindi-Explorer.html
```

The browser tests use Playwright with Chromium. Set SOLMARA_PLAYWRIGHT to the absolute path of its module if installed elsewhere. The bundle command requires a new output file. No web server or remote assets are needed.

- [Bake](bake.py) reads the current GeoPackage and the national grids. The optional address export checks the parent edition and checksum, then joins source building and address IDs. Moved footprints or doors fail the join. Retain the original household and site keys when refreshing. Door IDs, crossing IDs and artwork can change with an edition.
- [Navigation](navigation.js) merges the national and address layers for the scene. The national snapshot alone can be built by omitting the address argument. This is a reduced model without the extra homes and approach panels. The address-specific browser checks require the enriched snapshot.
- [Terrain](surface.js), [frontages](frontage.js), [planting](groves.js) and [maps](chart.js) use the local coordinates. Regenerating the snapshot refreshes all four. Static scenery is batched, with simpler distant palm geometry and a moving shadow map. [Market activity](life.js) reuses the original models.
- [Journeys](journeys.js), [places](app.js), market collisions, the river section and map labels contain Marindi-specific decisions. For another settlement, supply a new centre, local river and road context, travel cases, landmarks and camera positions. Check the collision tests and replace the [panoramas](panoramas.js) for the new locations. This prototype loads one district at a time.

The [Atlas licence](../LICENSE), [Azgaar notice](../licenses/Azgaar-MIT.txt) and [Three.js licence](../miniature/vendor/three/LICENSE) are included in the offline export.
