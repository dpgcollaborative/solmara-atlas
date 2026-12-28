# Inspect the relief of Solmara

Open `Relief.html` from the national analysis package in a current browser with WebGL 2 and built-in decompression. The file includes its own terrain, place index and Three.js renderer. You can open it offline without a server.

## Compare three views

- **Solmara** opens at the 3,000 m central summit. Select **Top** for a north-up view of the three islands. Follow the channels from the volcanic highlands to the sea on the 100 m grid.
- **Marindi valley** opens at the market hall, MK-001. Compare the low ground beside Lake Indara with the slopes to the east.
- **Orvan highlands** opens at Orvan, ST-0904. Rotate the scene to see the ridge and the descent towards Vesca and Nera.

Both local tiles span 12 km at 25 m spacing. The pale lines on the cut faces mark 250 m elevation intervals. Drag or use the arrow keys to orbit, hold Shift while dragging or using the arrows to pan, and scroll, pinch or use + and − to zoom. **Reset** or Home restores the initial camera. Tap the terrain or choose a place to inspect its nearest grid centre.

## Read the measurements

Select **1×** for true proportions. The initial views exaggerate height by 4× nationally and 2× locally. The scale bar measures horizontal distance across the screen. The elevation tint and northwest hillshade are independent of the camera and exaggeration. The mesh uses a coarser triangle spacing while moving and restores every native grid sample when the view settles.

The file retains the original floating-point elevations. Readouts round to 0.1 m above fictional mean sea level and show the coordinates of the sampled cell centre. The extra digits describe the simulation. They imply no survey accuracy.

Upstream area includes the selected 100 m cell and all national cells draining to it. On a local tile the viewer uses the nearest national cell, with ties going east or south. A short move across a channel can change the contributing area sharply. Blue lines follow the national drainage grid, including seasonal reaches, with symbolic widths. The local view connects these same centres across the finer surface. Use the [terrain grids](TERRAIN.md) for catchment analysis and the [river register](RIVERS.md) for seasonal classes.

## Rebuild the viewer

The national build generates and checks the viewer. To regenerate it separately, use a working copy of the matching `national.gpkg` and terrain GeoTIFFs in one directory. Run from the Atlas checkout with Python, NumPy and GDAL including its Python bindings.

```sh
python -B scripts/national_relief.py OUT_DIRECTORY
python -B tests/national_relief.py OUT_DIRECTORY
```

The first command replaces only `Relief.html` there. The second reads the embedded grids back, compares the heights and drainage data with the rasters, and checks the positions of place, service and summit anchors.
