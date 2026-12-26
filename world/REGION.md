# Marindi Valley

The 3 × 3 km scene centres on Marindi Market Hall. It uses the [G2 reference](../data/reference/index.html) with A4 addresses and H3 housing. The [one-square-kilometre page](index.html) remains available. Making this larger scene leaves the reference data intact.

## Try three views

- **From above** open the standalone `Marindi-Valley.html` in a WebGL 2 browser. In Fly mode, select a roof. Inspect the address, storeys, roof covering, signal and entrance ID. Choose **Visit** for the street view. Dragging rotates the camera. Use [the same controls](README.md) to move.
- **From the river** select **Take the tour** for the descent to Stall 12. Under **Routes**, follow the valley road across the bridge, or ride from Orchard Lane to Marindi District Hospital and dismount. The hospital is HF-002 in Marindi. The desk, people and moving traffic illustrate the scene.
- **From a door** find 4 Orchard Lane and visit it. Search for the hospital and select **Directions**. Switch between walking, biking and driving. Walking may include either gate approach. A street endpoint means that the route stops on the local network. The trip shown by Directions can differ from a preset tour. Distances describe the selected path. Playback compresses time.

The G2 dry-season walk measures 709 m from the meeting point near 4 Orchard Lane to the **south entrance** of the hall. The meeting point is 9.64 m from the door in plan. The east entrance serves the cash machine. Keep Market Square motor traffic on the perimeter. The separate mobility study can choose a different path.

## Rebuild outside the release

Use the [GIS environment](../NATIONAL.md#rebuild), Node and Playwright as in the [district instructions](README.md). Run from the Atlas root and choose fresh output names. The bake reads the active Atlas pointer and checks the sealed inputs, versions and parent records. Revisit these checks and the fixed G2 expectations when adopting a successor.

```sh
python -B world/test_bake_region.py
python -B world/bake_region.py Marindi-Region.js
MARINDI_REGION=Marindi-Region.js mise exec -- node --test world/*.test.mjs tests/orchard*.js
mise exec -- node world/check-region.mjs Marindi-Region.js Marindi-Locations.json
mise exec -- node world/bundle.mjs --region Marindi-Region.js Marindi-Valley.html
mise exec -- node world/check.mjs Marindi-Valley.html --region
mise exec -- node world/reel.mjs --region Marindi-Region.js Marindi-Valley.mp4
mise exec -- node world/export.mjs --region Marindi-Region.js Marindi-Valley-Data
```

The optional final argument to `check-region.mjs` writes an engine-independent [door and planting index](locations.mjs) after the scene checks. The optional [veranda kit](README.md#build-and-verify) also works with the valley bundle. Set `SOLMARA_KIT=1` for its viewer check. The 30-second film uses FFmpeg and the local scene sounds without the crowd voices. The playable scene still has its sound control.

## What travels between engines

Use the [Blender workflow](BLENDER.md) for a simplified GLB and the market walk scene. Crop ownership follows entrances. A structure can sit across a tile or crop boundary. Look up a door in `Marindi-Locations.json`, then use its `tile` to open `tiles/<tile>.json` under the data directory. Locate the structure by `structureId` and use the exact door ID to choose a gate and approach. The same building can have several doors. The tree triples are illustrative X, Z and collision radius in metres.

The current crop contains 8,566 structure centres and 8,449 playable doors. There are 9,487 buildings including edge context, 1,498 links including lanes and two bridges. Eighteen playable entrances belong to structures in outer tiles. Ten entrances in core tiles fall outside the playable boundary. The location index checks all tiles.

The gate-to-street check samples the registered approach against the rendered scene. Of the 8,449 approaches, 8,395 are clear, 36 leave the crop and 18 meet the illustrated river width beside a bridge. Those last two cases are tagged `outside` and `water`. Neither changes a registered path. The navigation layer uses a street endpoint where possible. The scene omits 244 decorative entrance flights that would conflict with the surroundings. Use the register and the accessibility study for decisions about access.

## Compare pedestrian scenarios

The optional [access comparison](access_links.py) joins the location index to the A4 register and either [the six pilots](../MOBILITY.md) or [the national study](../data/mobility-national/index.html). It checks the study package, parent, site, address, structure and door IDs. Run from the Atlas root with the corresponding study installed.

```sh
python -B world/test_access_links.py
python -B world/access_links.py Marindi-Locations.json Marindi-M1-Links.json
python -B world/access_links.py --national Marindi-Locations.json Marindi-M2-Links.json
```

In the current G2 crop 8,448 doors belong to ST-0516. Golden Cedar Cottage belongs to ST-0486, outside the six pilots. The national join covers both settlements. Each output row is keyed by door ID. Use `place` to select the study file. `scene` describes the rendered gate-to-street check. `entry` describes only the study’s gate-to-door assumption. M2 models 43 hypothetical entrance flights and marks 125 entries unknown. A missing flight specification gives no assurance of level access. These comparisons leave the geometry, stair illustrations and route solver unchanged.

## Limits of this scale test

The 125 m grid has 576 core tiles and 125 context tiles, including structures whose footprints reach into the border. The renderer keeps an overview, loads detailed buildings nearby and releases them on departure. The three-route sweep in `check-region.mjs` checks the working set, including eviction. The full compressed crop, obstacles and local network still load together. A national client needs indexed downloads and routing across adjoining regions. A phone-sized browser check cannot establish memory use or frame rate on a handset.
