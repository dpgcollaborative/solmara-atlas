# Marindi, one square kilometre

[Explore Marindi](index.html) · [Start under the mango tree](index.html#orchard) · [Go to 4 Orchard Lane](index.html#ST-0516/D-0516-10584) · [Visit Stall 12](index.html#stall)

The [9 km² valley build](REGION.md) extends the same square to Marindi District Hospital, both river crossings and the valley road. It adds aerial roof selection, walking, cycling and driving directions and an editable Blender study of the market walk.

Open the page in a WebGL 2 browser. **Take the tour** descends from the valley to Elvessa Corgan's stall. **Routes** includes the 200 m Orchard walk, a ride to the far bank, two drives and the trip from the Orchard access point to the market. Pause, scrub or take over. Select the speaker to hear the street, rain and the sounds of the bike, car and plane.

Use the map to find a door, choose a landmark or place a marker. **Fly here** goes above the marker. **Walk here** follows a connected path between nearby points on the mapped network. The marked location can be away from a path. Water and gaps in the cropped graph can make a walk unavailable. Searching for an address places the camera near the door. The address register retains authority over entrances and the complete approaches.

| Action | Controls |
|---|---|
| Look around | Drag the view |
| Fly, walk, cycle or drive | 1, 2, 3 or 4 |
| Restart the current trail approach | R |
| Move and steer | W A S D, arrow keys or touch arrows and drag |
| Sidestep | Q or E on foot or in flight |
| Change altitude or zoom | Scroll, or use + and − in flight |
| Accelerate or brake | Shift or Space |
| Hide the interface | H or the frame icon |
| Leave the tour or a panel | Escape |

## Play the Marindi trail

Choose **Play the trail** and hold ↑ or W to fly the Sunbird through the river ring. Select **Next stop** to begin each approach. Cross Island Road by car, pedal to the Orchard turn, walk to the house under the mango tree, find the south market doors and finish at Stall 12. The six stamps last until the page closes or reloads. Pause with the × button to roam and choose **Resume trail** to continue. There is no timer.

Keep moving forward to bring the plane into view. It banks as you turn and glides away as you slow. Reduced motion keeps the map camera. The car follows bends and slows for corners. Tap left or right just before a junction to pick the next road. Brake with Space, then use ↓ or S to reverse. Switching to a vehicle over water finds a nearby street. Decorative traffic has no collision response.

The [trail](discovery.js), [driving](driving.js) and [flight](flying.js) controls work in the district and valley builds. A local scene can supply detailed vehicle and market models through the optional [fleet](fleet.js) and [market](market-fit.js) adapters. The base page uses its original models.

A local [scenery pack](scenery.js) can supply static models at street, district and aerial detail. When present it fits [windows and doors](homes.js), [open gates](yards.js), [paving finishes](road-detail.js), [street trees and lighting](streets.js), [planting](groves.js) and [market pitches](pitches.js) to the current plan. [Neighbourhood walkers](neighbours.js) use the rendered footways. Their short loops are illustrative. Registered doors, journey lengths and address searches still come from the Atlas. The default page loads no external models.

## What the district represents

The current [Atlas pointer](../data/atlas.json) identifies the [G2 reference](../data/reference/index.html). Its [Explorer](../data/reference/explorer/index.html) and this scene share the exported geography. The 1 km² boundary is centred on MK-001. In this edition 1,056 structure centres lie in the square. A further 522 structures give context across its edges. There are 1,050 searchable doors inside the boundary. Structures, doors and household counts have distinct meanings.

The map uses local metres relative to the market, with X east, Y up and Z south. The registered graph carries streets, walks, bridges, doors, the river and journey estimates. The terrain grid and coarser elevations supply the land. Distant relief is exaggerated. The river section, crops, trees, surface finishes, overhead lines, street furniture, detailed facades, people, lighting and weather are visual interpretations. The signal readout samples the Atlas coverage grid.

The playable trips compress time. The 709 m walk reaches the south entrance, then continues inside for a short visit. The [reference Explorer](../data/reference/explorer/index.html) gives the dry and wet estimates and the effect of closing Island Road. Traffic outside the hall follows illustrative circuits. These actors can overlap a visitor. The scene does not estimate congestion. Use the [national access study](../data/reference/Access.html) for travel beyond the district.

## Updating the scene

Preserve each release. For an incoming G2 package use the [GIS environment](../NATIONAL.md#rebuild) and a fresh directory with the matching national, address and housing GeoPackages, plus the register viewer. Run from the atlas root. Use the first command on the staged copy before its first seal. It refuses to overwrite an existing explorer.

```sh
python -B world/bake_reference.py path/to/new/reference
python -B world/test_bake_reference.py --national path/to/new/reference/solmara.gpkg --addresses path/to/new/reference/addresses/addresses.gpkg
```

[The exporter](bake_reference.py) checks national, address and housing versions and parent checksums. It builds six route alternatives, keeps the road IDs for closures, drops superseded private approaches and clips local walks at the first public kerb. It verifies the Orchard anchors and preserves the nine street segments around the hall. The current pair is A4 and H3 on G2. The field edition A3 and H2 stays available to regression tests. For a successor review edition checks, moved entrances, route continuity, the stage and map bookmarks before changing the pointer.

The browser reads the reference district directly and derives Orchard Lane from it in memory. Open `#orchard` or `#ST-0516/D-0516-10584` relative to the world page. Links use door IDs independently of the visible names. The [historical study](../orchard/index.html) keeps its A2 snapshot and visual comparison.

## Build and verify

Use Node with Playwright and its Chromium channel available. If installed outside the project, point `SOLMARA_PLAYWRIGHT` to the Playwright module. The browser checks run entirely over `file://`. For a short local frame sample set `SOLMARA_PROFILE=1`. For stills set `SOLMARA_VIEWS` to an existing output folder. The film needs FFmpeg.

```sh
mise exec -- node --test world/*.test.mjs tests/orchard*.js
mise exec -- node world/check-classic.mjs
mise exec -- node world/check.mjs
mise exec -- node world/bundle.mjs Marindi.html
mise exec -- node world/check.mjs Marindi.html
mise exec -- node world/reel.mjs Marindi.mp4
mise exec -- node world/export.mjs --reference --check
mise exec -- node world/export.mjs --reference Marindi-Data
```

Choose fresh output names. The standalone build checks the current pointer and the checksum inventory. An optional final argument to `bundle.mjs` selects a trusted local kit directory with a reviewed `pilot-veranda` model and variants. Its script is executable code and becomes part of the local HTML. The default build needs no separate asset library. [Plan](plan.js) checks clearance and reserves attachment locations by structure ID.

## Portability and scale

[Export](export.mjs) creates a manifest, 64 core building tiles of 125 m, 36 neighbouring tiles, terrain and a network file with six reference journeys. The data includes structural IDs, footprints, profiles, door and gate geometry, walked approaches and attachment points. Tile digests let a consumer identify changes. Network and terrain update independently. [Blender](BLENDER.md) builds a GLB from these data without a browser. The GLB is a simplified model for checking transfer, scale and orientation.

[Architecture](architecture.js) batches distant buildings and creates close trim within 73 m of a tile. The extra geometry is released past 89 m. [Landscape](landscape.js) and [street furniture](verges.js) use separate detail levels. [Movement](mobility.js) works against the map, independent of which meshes are visible. [Travel](travel.js) supplies camera poses. [Scene](scene.js) and [film](film.js) own the renderer.

The whole district currently fits in memory. For a national view, use a shared projected grid with unique tile ownership across place boundaries, an indexed regional graph, an overview terrain layer and a bounded cache of nearby tiles. The next useful test is crossing between two adjacent districts on a physical phone, checking duplicate doors, road and river continuity, loading stalls and memory after leaving. Three.js is replaceable. A new renderer still needs camera controls, material and lighting equivalents, animation playback and streaming.

## Character fitting

Build a seller-local GLB from the current stall with a local installation of Three.js r174. Use the directory containing `build/three.module.js` and `examples/jsm/`.

```sh
mise exec -- node world/stall.mjs path/to/node_modules/three Stall-12-Fitting.glb
```

The fixture separates the pan, needle, scale and baskets before the static scene is batched. The empty Seller marker is the origin. Measure reach with a posed character and planted feet. Countertop marks the 0.870 m timber surface. The pan top is at (1.412, 1.396, 0.720) m in X, Y, Z. The calibration pose needs a lateral step, a prop adjustment or both. The fitting export excludes lettering, the actor and animation.

The [Atlas licence](../LICENSE), [Azgaar notice](../licenses/Azgaar-MIT.txt) and [Three.js licence](../miniature/vendor/three/LICENSE) accompany the offline scene. The ambient recordings and positional sounds come from the [Orchard study](../orchard/README.md).
