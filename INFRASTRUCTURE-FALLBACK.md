# Who has only one market within an hour?

In the rainy season, **353,565 residents** have exactly one of the 44 proposed or existing markets within an hour. Removing Navaro Central Market affects the largest number. Removing Orvan’s local exchange affects fewer people but adds about seven hours to their next trip.

[Compare the 44 closures](data/infrastructure/fallback/markets.csv) · [See which settlements lose access](data/infrastructure/fallback/places.csv) · [Check trading days](INFRASTRUCTURE-MARKETS.md)

## Choose a place to investigate

- **Navaro** loses one-hour access for 58,908 residents across seven places in rain. Of these, 53,291 live in Navaro itself. Another 157,414 residents whose first choice was the central market can reach a different market within the hour. For 57,100 of those pushed beyond the hour, the next closest is Torreval’s Saturday fair. Check how much the fair can handle before planning a diversion.
- **Pyr** loses one-hour access for 3,780 people in Pyr Village and 267 in Dolur. The next journey to Carrowen Harbour adds about 364 minutes on average with ferries operating. A simultaneous cancellation would be a separate exercise.
- **Orvan** loses one-hour access for all 1,020 village residents. Their next option, Corga, adds about 424 minutes each way in rain. Both exchanges run on Saturday. Travel time alone cannot guarantee a visit during trading hours.
- **Marindi** illustrates the effect of uncertain locations. Closing the hall pushes 77 people beyond an hour in rain when each proposed alternative sits at its settlement centre. Allow 15 extra minutes to reach each such alternative and that loss rises to 8,539. Check the candidate locations before relying on the smaller result.

## Read the national comparison

We remove **one market at a time** and reroute from every occupied G2 home entrance using its resident count. Include a trip of exactly 60 minutes. No travel time is rounded before this comparison. The all-week network lets residents choose any trading day. A weekly fair can therefore substitute for a town market. For a particular day, use the [opening-hour comparisons](data/infrastructure/access/national.csv).

| Season and destination assumption | At least one within 60 min | Exactly one | Two or more |
| --- | ---: | ---: | ---: |
| Dry, mapped point or centre | 1,185,981 | 150,225 | 1,035,756 |
| Rainy, mapped point or centre | 1,041,909 | 353,565 | 688,344 |
| Dry, add 15 min at centre proxies | 1,105,676 | 295,626 | 810,050 |
| Rainy, add 15 min at centre proxies | 894,894 | 438,266 | 456,628 |

The `plus15` case adds 15 minutes to each settlement-centre destination before **both** searches. The known hall entrance retains its original approach. No single closure disconnects a home from every market. Some homes already lie beyond the hour with all markets open. They cannot count as losing an option within the hour.

Filter both files by `case` and `season`. In `markets.csv`, `served60` and `after60` count national coverage before and after that closure. The difference, `lost60`, counts residents with that market as their only one-hour option. These groups are disjoint within one case and season, so their sum gives the middle column. Never add the repeated national baseline.

`nearest60` counts residents assigned to that market within an hour, breaking equal-time ties by site ID. `alternative60` counts those still within an hour after it closes. `cut` counts newly disconnected residents at any distance and `cut60` restricts that count to the initially served. Among those losing one-hour access but retaining a route, `mean_extra_min` is the resident-weighted increase in one-way time. `main_fallback` identifies their most frequent next market. It carries no guarantee of spare stalls, stock or purchasing power.

In `places.csv`, `place_id` identifies the affected **home settlement**. In `markets.csv` it identifies the **host settlement**. Join the two on `site_id`, `case` and `season`. The place file includes only positive losses.

## Reproduce the comparison

Use the GIS Python environment with NumPy and GDAL. Set `WORK` to the I1 staging directory containing `sites.csv` and `access/national.csv` before generating `fallback/`. The [independent check](tests/infrastructure_fallback.py) computes one journey array per market and counts how many options each entrance has.

```sh
mise exec -- uv run --no-project "$QGIS_PYTHON" -B scripts/infrastructure_fallback.py data/reference data/population "$WORK"
mise exec -- uv run --no-project "$QGIS_PYTHON" -B tests/infrastructure_fallback.py "$WORK"
```
