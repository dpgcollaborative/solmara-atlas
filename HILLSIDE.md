# Hillside homes in Solmara

The S1 terrain supplement applies to 26 homes. The [reference atlas](data/reference/Field.html#terraces/0) shows their setting in the G2 settlement plans. Choose **Hillside homes**, then **Stair section** on a split site. Open the register to trace the outward journey. In QGIS use the Alvindi theme and either the Alvindi or Onvera bookmark in `Field.qgz`.

## Hillside designs

At Onvera, a single horizontal platform would leave an exposed edge of 4.84 m at the far end of the plot. A second platform 2.40 m lower reduces that edge to 2.44 m. Fifteen indoor steps connect the levels. No outdoor step is required on the short approach. At Alvindi a different site has 14 steps inside and 24 outside. Hospital journeys begin at the door.

The 26 original homes have 129 residents. Thirteen homes with 64 residents exceeded a 3 m review threshold in the single-platform design. Each now has two level platforms under its original footprint. The other thirteen keep their existing surfaces. No building, lot, entrance or gate moves in this terrain exercise. The highest single drop across all 26 sites is now 2.90 m.

| Thirteen revised sites | Single platform | Two platforms |
|---|---:|---:|
| Largest exposed edge | 4.84 m | 2.44 m |
| Excavation | 1,610 m³ | 862 m³ |
| Fill | 1,949 m³ | 651 m³ |
| Excavation plus fill | 3,559 m³ | 1,514 m³ |

The [Réunion guide to urban design, p. 36](https://www.reunion.developpement-durable.gouv.fr/IMG/pdf/densite_livret_web.pdf#page=36) describes fitting buildings to slopes and contours. The [Mafate design guidance](https://reunion-parcnational.fr/actualites/un-guide-pour-des-amenagements-durables-mafate) discusses how development can preserve local character. These informed the choice to follow the site, retain access and reduce earthmoving. The dimensions and cutoffs here are Solmara scenario choices.

The model tests divisions parallel to an existing wall at 25 cm intervals. Each platform must occupy at least a fifth of the footprint with its apron and at least 16 m². It ranks candidates by total excavation and fill with penalties for taller edges and larger level changes. A metre-wide interior stair uses 16 cm risers, 28 cm treads, 90 cm end landings and an intermediate landing for flights with more than 12 risers. The search keeps at least 30 cm clear at the façade and 90 cm at the door.

The regional terrain is interpolated from a 100 m elevation grid. Local faces have metre-scale spacing for calculation, with smaller pieces at boundaries. The assessment compares adjacent faces, every exposed edge and both ends of each step. The 3 m threshold is a review rule. Soil stability, drainage, construction methods, headroom and accessible circulation would require separate evidence. Sections represent possible interior connections. They do not assign extra storeys, household units or capacity to a building.

## Reuse

Join layers in `terraces/terraces.gpkg` by `building_id` and use the registered `door_id` and `walk_id` for access. Distances use WGS 84 / UTM zone 44S in metres. Z is fictional mean sea level.

| Layer | Interpretation |
|---|---|
| `terraces` | Local replacement extent. `pad_m` is the entry level. `after_pct` is the largest within-platform grade under the roof. `max_wall_m` includes the internal break. |
| `platforms` | 39 polygons with entry or rear role and level. The two parts of a split site share a full boundary. |
| `surface` | PolygonZ cells for both platforms and the approach. Positive `net_m3` denotes fill. Negative denotes excavation. |
| `retaining` and `breaks` | The perimeter meets the interpolated ground. A break separates two internal levels. |
| `connections` | Thirteen internal stair lines with 164 risers. Treat these separately for mobility studies. |
| `approaches` | Twenty-six door-to-gate lines with 97 outdoor risers. Replace only this part of each registered walk. |

Use the local surface inside the replacement extent and the original elevation grid everywhere else. `terraces/survey.json` contains independent height and volume checks. Use `country.json` to identify the matching national data and layer coordinate systems. Household counts use the records active on 1 January 2026.

The standalone **2026.8-S1** comparison uses 2026.8 with A3, H2 and C2. Its door-to-gate coordinates and lengths are unchanged. Recalculating 252,263 approaches and 32,652 seasonal weighted routes gives the same travel results as the parent. See `walks/hillside.json` and `hillside.json` in that comparison. Run `python3 -B verify_country.py` from its extracted folder to verify file integrity and population joins.

**2026.8-G2** reuses the physical platforms at the same 26 homes. All 26 walks beyond the gate change and twelve meet a different regional edge. Use its own addresses, routes and travel estimates. Never transfer an access time from another edition using the building ID alone.

## Reproduce the comparison

Use a QGIS Python environment with GDAL, PyQGIS, NumPy, SciPy, NetworkX, pyproj and Shapely. Set `QGIS_PYTHON` to its Python executable. Choose fresh paths. The original `data/field` edition is an input.

```sh
uv run --no-project "$QGIS_PYTHON" -B scripts/hillside_release.py build new-comparison
uv run --no-project "$QGIS_PYTHON" -B scripts/hillside_release.py verify new-comparison
uv run --no-project "$QGIS_PYTHON" -B scripts/hillside_release.py bundle new-comparison Solmara-2026.8-S1.zip
```
