# Where the water remains after half an hour

The local grids show water still on the surface at the end of a synthetic rain pulse. In the severe Marindi case, 1.23 million m³ enters the tile. About 20,100 m³ leaves during those 30 minutes. Some of the remaining water is moving and would drain later. These depths describe the end of the pulse. They cannot establish a flood peak, building exposure or whether a road is safe.

## Water budget

The [storm study](RUNOFF.md) applies one sixth of each event's direct runoff in 30 minutes. The local calculation starts dry. The grids already account for initial losses, so every millimetre supplied enters the water budget. Outflow counts only water leaving the calculation. Water moving between cells cancels in the total.

| Tile | Pulse | Input (m³) | Outflow (m³) | Remaining (m³) | Cells at least 10 cm deep |
| --- | --- | ---: | ---: | ---: | ---: |
| Marindi | Light | 106,976 | 982 | 105,993 | 0 |
| Marindi | Severe | 1,231,667 | 20,121 | 1,211,546 | 69 |
| Orvan | Light | 85,634 | 15 | 85,619 | 2 |
| Orvan | Severe | 2,228,662 | 7,421 | 2,221,242 | 147 |

Values use one-second steps and round independently. The [run audit](data/studies/runoff/audit.json) records the budget before rounding and before conversion to single-precision raster values. The 10 cm comparison is a numerical check only.

## How water moves

The [solver](scripts/surface_balance.py) uses a finite-volume approximation on a square grid. It follows the gravity and friction balance in the [US Army Corps of Engineers explanation of diffusive waves](https://www.hec.usace.army.mil/confluence/rasdocs/hecras/latest/technical-reference/hydraulic-equations/diffusive-wave-equation). The Atlas uses its own explicit, face-by-face calculation. It approximates the slope separately along each grid axis, so direction relative to the grid matters.

1. Add the step's effective runoff to each active cell. Compute the free surface as ground elevation plus depth.
2. Across each shared edge, let `D` be the absolute difference in free surfaces and `w` the height of the higher free surface above the higher bed. A dry raised rim blocks transfer until water reaches it. The hydraulic radius is approximated by `w`.
3. Use the arithmetic mean of the neighbouring Manning coefficients `n`. For cell width `L` and step `dt`, the trial depth transfer is `(dt / L) × w^(5/3) × sqrt(D / L) / n`. Flow follows the falling free surface, including across locally level ground.
4. Limit the transfer to `min(w, D) / 8`. A donor has at most four edges and retains at least half its depth. The bound on `D` also limits the combined weight of neighbouring surface levels to one half, damping oscillations on nearly level water. Count each limited face at each step in `limited_faces`. The bound can slow flow, so compare smaller time steps.
5. Apply all transfers together, debiting and crediting each internal transfer exactly once. No diagonal exchange occurs. No water enters across external boundaries.

At an open edge the exterior is dry with the same roughness. Continue the downslope bed difference from the next interior cell for one more cell width. Use a level bed where that neighbour is missing or the bed rises towards the edge. This permits drainage under the water's own head. The audit separates the rectangular grid perimeter (`tile_m3`) from edges facing excluded cells (`nodata_m3`). Excluded cells can represent the sea, a lake or a margin from reprojection. The latter total cannot be interpreted as measured discharge to the sea.

## Checks and limits

For the severe pulse, switching from four seconds to two changed a Marindi cell by 55 mm. Switching from one second to half a second changed no cell by more than 2.7 mm in Marindi or 4.2 mm in Orvan. Both finer runs identified the same cells at or above 10 cm in each tile. That agreement checks the time step. It leaves uncertainty in terrain, roughness, event shape and boundary conditions.

The 25 m terrain cannot resolve individual drains, walls or culverts. Coarser cover and runoff inputs retain their original spatial limits. There is no upstream river inflow, tide, sewer network or initial channel storage. The calculation neglects inertia. Fast, steep flow in Orvan and tidal reaches near Marindi warrant particular caution under the [USACE guidance on choosing flow equations](https://www.hec.usace.army.mil/confluence/rasdocs/r2dum/6.0/running-a-model-with-2d-flow-areas/shallow-water-or-diffusion-wave-equations). No observed record exists for calibration in fictional Solmara.

Run `python -B tests/surface_balance.py` from the extracted Atlas directory with NumPy installed. The [tests](tests/surface_balance.py) check a known Manning transfer, a basin before and after spilling, boundary discharge, dry ground, steep slopes, roughness, input validation and a smaller time step. Follow the [storm study rebuild](RUNOFF.md#run-and-inspect) for the mapped cases.

To try a different tile, pass aligned 2D arrays to `simulate(z, manning, rates, cell=25, seconds=1800, dt=1)`. Use elevation in metres, positive Manning coefficients in SI units and nonnegative effective runoff in mm/h. Match the `-9999` mask exactly and confirm the projected grid alignment before calling. The study uses EPSG:32744. The solver divides the duration into equal steps no longer than `dt` and returns depth in metres with that same mask and a budget dictionary. Check `input_m3 - stored_m3 - outflow_m3` against `residual_m3` and repeat with a shorter step before interpreting results.
