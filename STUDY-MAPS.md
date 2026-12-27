# Read the Solmara study maps

Open [Studies.qgz](data/current/Studies.qgz) in QGIS. Choose a **Map Theme** in the Layers panel, then select **Archipelago**, **Marindi** or **Orvan** in the project bookmarks. Themes switch layers and bookmarks change the view. Expand a layer for its key. Use **Identify Features** to read the estimates behind a symbol.

Solmara is fictional. All six themes show simulations. Begin at Orvan and switch between the first two maps. The first shows how much of a day's rain becomes [runoff](RUNOFF.md). The second shows where water collects during a short pulse over the local terrain. The [surface water model](SURFACE.md) tracks the volume entering, remaining in and leaving the grid. The separate GRASS `r.sim.water` run checks flow patterns only.

| Theme | What to read |
| --- | --- |
| 01 · Cyclone runoff | Labels give 24-hour rainfall in mm. Shading gives rainfall excess in mm. Symbols compare three potential river stages with the assumed bank height at 171 stream crossings. A stage above the bank cannot establish whether a bridge fails. |
| 02 · 30-minute surface water | Use the Marindi or Orvan bookmark. The 25 m grids show depth in metres at the end of the pulse. The first two colour steps above zero mark 5 and 15 mm. Darkest blue includes depths from 0.30 m upwards. Crossing symbols refer to the national bank-height comparison. |
| 03 · EPANET water pressure | Compare daily minima below 15 m of pressure head on a peak day and on a day with a grid outage. Grey centres fall outside the piped model. Zoom in to see proposed storage tanks. |
| 04 · ITU outdoor LTE | Compare the [predicted downlink](RADIO.md) at place centres using two terrain profile spacings. Diamonds mark conflicting estimates or an excluded nearby path. Grey triangles indicate voice-only masts excluded from baseline LTE. |
| 05 · AccessMod and capacity | The percentage divides residents allocated a place within an hour by **all residents** of the settlement. [Travel from homes](CARE.md) allows walking and driving in rain, excludes ferries and uses the five named hospitals. The Atlas allocates capacity after the travel calculation. |
| 06 · Suspended links | Compare mixed journeys from **place centres** before and after pausing both ferries and seven crossings for inspection. Squares mark crossings where every stage estimate exceeds the bank in both cyclone soil scenarios. Diamonds mark places losing their entire hospital route. |

For a portable copy, keep these six files in the same relative locations. No online basemap is required.

```text
current/Studies.qgz
current/solmara.gpkg
national/elevation_100m.tif
studies/runoff/cyclone_excess_mm.tif
studies/runoff/marindi_severe_depth.tif
studies/runoff/orvan_severe_depth.tif
```

To rebuild the project on a working copy, use the [QGIS Python environment](NATIONAL.md#rebuild). The first command replaces the project file. The second checks a relocated copy and optionally saves seven views.

```sh
python -B scripts/study_project.py data/current
python -B tests/study_project.py data/current --views PREVIEW_DIRECTORY
```
