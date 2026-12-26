# A morning in Marindi

Open [the viewer](index.html) in a browser with WebGL 2 and press Play. The
43-second flight starts above Lake Indara and ends at Stall 12 in Marindi
Market Hall. Select the basket of green beans or **Follow the beans** to see
the recorded journey from Osnor to Elvessa Corgan and her customer.

| Action | Control |
|---|---|
| Play or pause | Space or the play button |
| Change speed | Select the speed beside the timeline |
| Jump to a scene | Select its name or number, or scrub the timeline |
| Step one second | Left or right arrow |
| Explore from the current height | Drag to look, scroll to zoom, use W A S D to move |
| Restore the camera | Escape to reset, or **Resume route** to continue |
| Show the view without controls | Press H or select the eye. Tap the view or press H to bring them back |

## Reuse the model

The scripts in [index.html](index.html) run locally in dependency order. The
viewer shares the [miniature's terrain](../miniature/land.js), relief, river
model, field and roof data, Three.js build and the Atlas country records.
[Geography](valley.js) projects coordinates around market site MK-001. One
scene unit equals one metre. X points east, Z points south and Y points up.
The paving is level and distant relief is exaggerated for visibility.

| For another scene | Starting point |
|---|---|
| Build a prop or a sign | [Kit](kit.js) provides primitives, seeded variation and static mesh batching. A prop faces +Z, with feet or foundations at local Y = 0. Keep moving parts in separate groups. |
| Furnish a street | Use [blocks](blocks.js) for repeated facades or [houses](houses.js) for individual shops. [Bridges](bridge.js), [vehicles](vehicles.js) and [palms](palm.js) can be placed separately. |
| Stage a conversation | [People](people.js) returns a group and an update function. A trader, a shopper and Elvessa use separate poses. The [stall](stall.js) and [hall](hall.js) are independent models. |
| Direct another flight | [Flight](flight.js) defines the eye, aim, lens and chapter times. [Scene](scene.js) places props, actors and lights. [Tour](tour.js) handles playback and field notes. |
| Revisit source data | [Streets](streets.js) contains local lines from the [street layer](../data/country/streets.geojson). The flight tests compare these with the source and verify the site, trader, crossing positions and supply events. |

The market and supply events come from SCN-01 and the story in
[Follow a case](../COUNTRY.md#follow-a-case). The buildings, trees,
vehicles, customers, clothing and market layout are illustrations. Traffic
follows mapped lines on the animation clock. Use the Atlas travel data for
journey times. The free camera has no collision detection.

## Check and export

From the repository root, run the model tests with Node. The browser check
uses Playwright with Chromium. Set SOLMARA_PLAYWRIGHT to the absolute path of
the installed Playwright module if it is outside this project. Set
SOLMARA_VIEWS to an existing directory to save each chapter as a PNG.

```sh
node --test tests/test_marindi*.js
node tests/marindi.mjs
```

The bundle includes the data, JavaScript, styles and licence notices. The film
renderer uses Chromium and FFmpeg with libx264. It samples the same viewer at
30 frames per second, including both endpoints. These commands create new
files and leave existing exports in place.

```sh
node marindi/bundle.mjs Marindi.html
node tests/marindi.mjs ../Marindi.html
node marindi/render.mjs Marindi.mp4 Marindi.html
```
