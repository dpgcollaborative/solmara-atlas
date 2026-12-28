# Marindi massing in Blender

The schema 1 district directory is the input. The Blender 5.2 importer uses
Blender's own Python, with no browser or game engine. Run from the atlas root
with a new destination. Keep the GLB outside the data directory.

```sh
blender --background --factory-startup --python-exit-code 1 --python world/blender.py -- Marindi-Data Marindi-Massing.glb
mise exec -- node world/check-blender.mjs Marindi-Data Marindi-Massing.glb
```

The check reads the binary GLB directly. It verifies source digests, triangle
ownership, registered corners, terrain-relative roof heights and both crossings.
It takes the list of structures and road segments from the supplied edition.

The GLB uses metres, X east, Y up and Z south around the manifest origin.
Blender maps this to X east, Y north and Z up. Each occupied tile has a mesh.
Other meshes hold terrain, water, roads and bridges. Each vertex has a
zero-based `_OWNER` local to its mesh. Parse the node's `extras.ids` JSON string
and use that index to recover a structure, road or bridge ID. Keep the neutral
directory for the associated doors, paths and source records.

This is a geometry transfer example. Roof ridges, street finishes, bridge
details and the cut riverbanks are illustrative. Irregular pitched roofs
use a single crown. The file omits interiors, planting, actors and simulation.

## Reopen the valley in Blender

The [valley build](REGION.md) produces a matched directory and location index.
The first two commands below create and check a GLB from that directory.
The last two import it into Blender 5.2, build an editable illustration, render
it in Cycles and reopen it to check the original doors and route. Run in a new
output location. Append `--preview` to the illustration command for a smaller
render while adjusting the composition.

```sh
blender --background --factory-startup --python-exit-code 1 --python world/blender.py -- Marindi-Valley-Data Marindi-Valley.glb
mise exec -- node world/check-blender.mjs Marindi-Valley-Data Marindi-Valley.glb
blender --background --factory-startup --python-exit-code 1 --python world/relief.py -- Marindi-Valley-Data Marindi-Valley.glb Marindi-Locations.json Marindi-Market-Walk.blend Marindi-Market-Walk.png
blender --background --factory-startup --python-exit-code 1 Marindi-Market-Walk.blend --python world/check_relief.py -- Marindi-Valley-Data Marindi-Locations.json
```

The Blender file opens on the complete dry-season walk. Jump to frame 1
and play at 24 fps. The amber line draws over ten seconds with a short hold
at either end. The full distance and estimated minutes are custom properties
of the **Market walk** curve. Select a camera view and render a frame to see
the finished colours and focus. In the layout, hide the glazing, trees,
markers and curves separately to inspect the original massing.

The amber line is an annotation lifted above the ground. Its width represents
no sidewalk or access standard. The camera, signs, windows and simplified
crowns are choices for this picture. The selected tree positions come from
the playable scene. The extra detail covers the shot. Use the original GLB
and tile data to adapt other areas.
