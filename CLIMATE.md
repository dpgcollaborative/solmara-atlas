# Solmara's climate and where people live

[Explore the offline climate atlas](data/climate/Climate.html) · [Open the QGIS project](data/climate/Climate.qgz) · [Use the GeoPackage](data/climate/climate.gpkg) · [Read national results](data/climate/national.csv)

**Climate 1** uses the 2026.7 national geography and the 2026.7-A2 address register. Solmara is fictional. Real climate records supply the sequence of wetter and drier months and the range of possible changes. The terrain, settlements, local weather and consequences for services are simulated. All scenarios keep the 1 January 2026 population, homes, roads, ferries and service locations fixed.

## Try three comparisons

1. **[Seasons](data/climate/Climate.html)** opens on rainfall from May through October. Compare all of Solmara with Marindi and upland Orvan. The first number describes the land or the selected place centre. The smaller number weights occupied cells by residents. Reference and Scenario change the map. The figures keep both periods in view. Select a month to read its range.
2. **[Coast](data/climate/Climate.html#coast)** opens at +1 m. Select Navaro. Its centre is outside the connected low ground, yet 8,384 residents live in buildings inside it. Zoom in to distinguish those occupied cells in red from the other occupied cells in green. The count from neighbourhood samples is 7,055. Both estimates describe the same population.
3. **[Hospital routes](data/climate/Climate.html#storms)** opens on a storm with 14% more rain. Change the crossing inspection rule. The number of residents without a mapped hospital route changes from 89,064 to 395,360 for the same storm. Neither exercise assigns a year or probability to the event.

In QGIS, keep the files together and switch map themes or open one of the five print layouts. In the coastal theme, zoom to the coastal bookmark to see individual occupied cells and service points. Layers use WGS 84 longitude and latitude. The project uses UTM zone 44S for display and measurement.

## The seasonal signal

| Solmara measure | Reference 1995–2014 | SSP2-4.5 in 2040–2059 | SSP5-8.5 in 2080–2099 |
| --- | ---: | ---: | ---: |
| Land mean temperature | 23.23 °C | 24.14 °C | 26.06 °C |
| Temperature weighted by residents | 26.28 °C | 27.18 °C | 29.10 °C |
| Land mean annual rainfall | 2,053 mm | 2,042 mm | 2,024 mm |
| Annual rainfall weighted by residents | 1,465 mm | 1,457 mm | 1,445 mm |
| May to October, land mean | 338 mm | 316 mm | 284 mm |
| May to October, weighted by residents | 232 mm | 217 mm | 195 mm |
| May to October, Marindi centre | 184 mm | 172 mm | 155 mm |
| May to October, Orvan centre | 597 mm | 559 mm | 502 mm |

Annual rain changes little in the middle column, down 0.6%. May through October loses 6.5%. Thirteen of 16 models give less dry-season rain, with a 10th to 90th percentile range of 296–346 mm. Seven give more annual rain. Under the high-emissions pathway at the end of the century, all 16 give less dry-season rain. These are counts of model responses. Related models share assumptions, and the spread excludes uncertainty in local terrain and settlement placement.

**Why the national numbers differ.** Uplands receive much more rain and contain comparatively few homes. A water catchment study needs the climate surface. A study of living conditions needs the distribution of people. The home figure is outdoor air temperature or rain at a dwelling's location. It gives no information about indoor temperature, daytime mobility, water supply or adaptation.

## What comes from real islands

| Source | How it informs the simulation |
| --- | --- |
| [Comoros national communication, figures 21](https://unfccc.int/sites/default/files/resource/troisi%C3%A8me%20communication%20nationale%20des%20Comores.pdf#page=67) [and 26](https://unfccc.int/sites/default/files/resource/troisi%C3%A8me%20communication%20nationale%20des%20Comores.pdf#page=73) | The nearby latitude, volcanic relief and seasonal cycle make the Comoros archipelago the principal analogue. The 1981–2010 monthly bars provide the lowland calendar. The rainfall bars sum to 1,556 mm. Their role is to set the monthly pattern. |
| [World Bank climate profile for Comoros](https://climateknowledgeportal.worldbank.org/sites/default/files/country-profiles/17192-WB_Comoros%20Country%20Profile-WEB.pdf#page=10) and [Statistics Mauritius](https://statsmauritius.govmu.org/Documents/Statistics/By_Subject/Energy_Water/Water_Yr20_301122.pdf#page=6) | The reported 2,098 mm archipelago average sets a rounded target of 2,100 mm for Solmara in 1981–2010. The Mauritian long-term mean of 2,003 mm is a second scale check. The target period and area weighting are modelling choices. |
| [Karthala site description](https://rsis.ramsar.org/RISapp/files/RISrep/KM1649RIS.pdf#page=6) and [Météo-France on Réunion](https://meteofrance.re/fr/climat/pluviometrie-et-temperatures-la-reunion) | The Karthala temperature gradient supports cooling of 6.5 °C per kilometre of elevation. Réunion illustrates mid-slope rainfall maxima and strong windward contrasts. Solmara retains its own rivers and southeast exposure. The very permeable lava of Grande Comore and the northeast wet-season maximum in Comoros would give different drainage or rainfall patterns. |
| [NASA POWER monthly data](https://power.larc.nasa.gov/docs/services/api/temporal/monthly/) | Four MERRA-2 cells near Moroni, Fomboni, Ouani and Dzaoudzi supply monthly variations from 1981 through 2024. The last lies in Mayotte. These are gridded regional estimates. No Solmara station observations exist. |
| [World Bank Climate Change Knowledge Portal](https://climateknowledgeportal.worldbank.org/index.php/download-data) and [CMIP6 collection](https://worldbank.github.io/climateknowledgeportal/docs/collections/cmip6-x0.25.html) | Monthly climatologies for country code COM in the 0.25° product supply changes in temperature and precipitation under four pathways. Only changes transfer. The unmodified Comoros annual indicators remain separate in [comoros.csv](data/climate/comoros.csv). |

### From a regional signal to a local scenario

1. Convert monthly mean precipitation rates from mm/day with the actual number of days. Align Moroni's 1981–2010 monthly means with the national report using temperature differences and rainfall ratios. Align the other cells to the same 1995–2014 cycle. Blend variations around four fictional centres using Gaussian weights with a 35 km scale. The [source inventory](data/climate/sources/sources.json) records original queries, checksums and monthly calendar values. The [summary](data/climate/summary.json) gives the fictional centres and source model names.
2. Smooth the 100 m terrain over about 2 km. Vary rain with ascent, elevation and upwind shelter at about 5 and 11 km. The cloud belt weakens above 1,700 m. Reduce the windward contrast from November to April and scale the land mean to the calibration target. The output grid contains 762,649 active cells, including lakes for hydrological use. National land averages exclude lakes and use latitude-dependent cell areas. The 100 m spacing describes terrain detail. Weather systems remain regional.
3. Keep the [1991–2020 climate normals](data/climate/normals.csv) separate from the model comparison period of 1995–2014, following the [WMO normal period](https://community.wmo.int/site/knowledge-hub/programmes-and-initiatives/climate-services/wmo-climatological-normals). The replay preserves unusual months. October 2020 alone accounts for about one fifth of the rain in the 30 Octobers used for the normal. Inspect individual years before fitting a trend.
4. Match one run per model (`r1i1p1f1`) for both variables, all months, all four pathways and both horizons. Of 26 requested models, 18 returned historical precipitation and 16 match throughout. For each, add the change in monthly mean temperature and multiply local rainfall by the future-to-reference monthly ratio. All places share these changes. The scenarios cannot resolve future differences in storm tracks or neighbourhood-scale warming.
5. Calculate the spatial average, annual temperature weighted by calendar days, and seasonal or annual rain totals **within each model**. Then take the median and linearly interpolated 10th and 90th percentiles. Medians of the two seasons need not add to the annual median. Use one named model throughout a multi-variable simulation. For SSP2-4.5 in 2080–2099 the portal's full Comoros ensemble gives −4.68% annual rain, while this matched transfer to Solmara gives +2.78%. Retain both results when discussing uncertainty.

## Check positions before interpreting exposure

The 415 gazetteer locations remain in their registered communes. All are dry on the national surface. Positions remain useful for the transport network and the existing journeys. A single point can poorly represent the homes of a coastal town. The atlas therefore distinguishes three kinds of location.

| Question | Use | Important fields |
| --- | --- | --- |
| Where is the centre? | [places.csv](data/climate/places.csv) or `places` | `place_id` joins to the administrative hierarchy. `elevation_m` is the gazetteer height and `sampled_m` comes from the 100 m model. `sea_m` excludes lake banks and `river_m` measures straight-line distance to a mapped channel. `centre_grade_pct` is percent slope. The livelihood zone describes economic activity. Use physical distances and elevations to decide whether a place is coastal. |
| Where do people live? | `home_grid` in the GeoPackage and [home_cells.csv](data/climate/coast/home_cells.csv) | 251,817 occupied entrances represent 313,233 households and 1,318,200 residents. Each of the 25,604 occupied grid cells has one polygon. The CSV splits the population of shared cells between places, giving 25,725 rows. Join on zero-based `row` and `col` from the northwest. Sum the CSV counts when grouping by place. Repeating the polygon totals on that join would count people twice. |
| Where is the service? | [service_sites.csv](data/climate/service_sites.csv) or `service_sites` | 70 meeting points. `dry_vehicle` and `rainy_vehicle` indicate a vehicle leg touching the stop itself. In 53 cases a walk links a local-road stop to a drivable leg. The longest is 409 m at Varen's packing house. Its freight instructions do not grant vehicle access on the public approach. The nursing stations in Nor and Pyr use the landing trails. |

The home elevations in `places` are weighted percentiles of building-centre elevations. Three entrances representing 71 people lie in nominal ocean cells despite being on land. The model uses each building centre throughout. All occupied building centres have dry cells and match their registered elevation to 0.05 m rounding. For two concave roofs the mathematical centroid falls outside the footprint. A point inside each footprint gives the same coastal classification. The [shoreline checks](data/climate/coast/shoreline_checks.csv) identify the three entrance cases.

The [terrain review](data/climate/terrain_review.csv) lists 26 occupied buildings representing 129 residents where slopes exceed 25% using all three measurement spans. The test interpolates the 100 m terrain at 10, 20 and 30 m in each direction from each building centre. It cannot resolve a terrace. A further 36,411 residents lack at least one complete span, mostly around the coast. `terrain_review_people` and `terrain_unknown_people` keep those groups separate. Neither finding alone justifies moving a home.

## Two independent stress tests

### Still water connected to the ocean

| Height above fictional mean sea level | Residents at buildings | Households | Places with reached homes | Place centres reached | Mapped services |
| --- | ---: | ---: | ---: | ---: | ---: |
| +0.25 m | 2,194 | 482 | 11 | 0 | 0 |
| +0.50 m | 6,169 | 1,413 | 21 | 0 | 0 |
| +1 m | 35,083 | 8,500 | 31 | 5 | 2 |
| +2 m | 180,081 | 44,885 | 57 | 30 | 14 |
| +3 m | 252,187 | 62,202 | 74 | 47 | 20 |

The [IPCC global ranges](https://www.ipcc.ch/report/ar6/wg1/chapter/summary-for-policymakers/) inform the lower levels. The top two levels stress the model further. [Mauritius's ocean observations](https://ode.govmu.org/oceanic-data) illustrate why tides and waves need separate treatment. Each level here is undated. The calculation omits tides, surge, wave run-up, defences, erosion, drainage and land movement. It does not estimate flood depth, building damage or relocation needs.

A dry cell must connect to the sea along shared edges at or below the selected level. Low channels may pass water. Lakes and internal gaps block the path. Threshold codes 1–5 indicate the first tested level, 0 stays unreached, 252 is channel, 253 lake, 254 ocean and 255 missing. See the [threshold raster](data/climate/coast/threshold_100m.tif) and [legend](data/climate/coast/summary.json).

Filter the [place table](data/climate/coast/places.csv) and [service table](data/climate/coast/services.csv) by one `level_cm` before summing. The levels are cumulative. At +1 m, `home_residents` gives 35,083 versus 30,927 from `screened_residents` at 16,326 weighted neighbourhood samples. Allowing diagonal water connections raises the building result to 35,339. Testing all nearby dry positions in each 3 × 3 window gives extremes of 8,864 and 75,611. These extremes show sensitivity to location. They have no confidence level. The two service points in Eastmere also change classification within that window.

### Rain, runoff and access to hospital

| 24-hour mean rainfall | Crossings paused under both soils | Residents without a route | Crossings paused under slower infiltration alone | Residents without a route |
| --- | ---: | ---: | ---: | ---: |
| 130 mm | 7 | 22,598 | 16 | 226,848 |
| 139.1 mm | 9 | 22,598 | 20 | 354,862 |
| 148.2 mm | 11 | 89,064 | 23 | 395,360 |
| 166.4 mm | 16 | 227,727 | 29 | 614,907 |

[NOAA's assessment](https://www.gfdl.noaa.gov/global-warming-and-hurricanes/) reports about 14% more near-storm rainfall intensity in a global 2 °C warming experiment. A [Réunion cyclone experiment](https://www.mdpi.com/2073-4433/12/2/232) considers changes in heavy rain rates. Those studies motivate a sensitivity test. They cannot convert a storm's local rain rate to a national daily total. Here 7% and 28% simply halve and double the 14% perturbation.

The calculation holds the original storm's spatial pattern and duration fixed. It repeats runoff and flow routing on the 100 m terrain for soils B and C. At +14%, modelled direct runoff increases by 30.3% on B and 23.8% on C. At 171 crossings, all three channel tests must exceed the assumed bank under the specified soil rule to pause travel. Two causeways lack channel sections. Both ferries pause in every run. Water passing a threshold triggers an inspection exercise. It establishes no damage.

Use [storm totals](data/climate/storms/events.csv), [sections](data/climate/storms/crossings.csv), [local runoff](data/climate/storms/places.csv) and [hospital trips](data/climate/storms/hospital.csv) together. The hospital simulation starts at each place centre and follows rainy-season mixed-mode costs. Missing minutes mean no mapped route. It omits travel to the centre, queues, treatment capacity and repairs. Compare `combined_p14` with `combined` for the extra 66,466 residents without routes. Always retain the same inspection rule on both sides.

## Use the data in another simulation

- [Monthly replay](data/climate/history.csv.gz) contains 219,120 rows keyed by `place_id`, year and month. [National replay](data/climate/national_history.csv) contains 528 land averages. Temperature is in °C and rain is in mm per month. There is no daily sequence from which to infer heatwaves, consecutive dry days or short-duration storm peaks.
- [Annual](data/climate/annual.csv) and [monthly](data/climate/monthly.csv) scenarios contain 415 place centres × nine cases. Join by `place_id`, `case` and, for monthly values, `month`. The identifiers use `baseline` or the pathway and first year, such as `ssp245_2040`. Unsuffixed future values are medians. `_p10` and `_p90` describe spread across the 16 models.
- [Residential climate](data/climate/residential.csv) uses the occupied cells, weighted by residents. `area_id` is the place ID or `XS` for the whole country. Exclude the country row before aggregating places. [District estimates](data/climate/districts.csv) weight the same cells by residents and [national estimates](data/climate/national.csv) weight by land area. The GeoPackage includes all five tables and [per-model monthly changes](data/climate/model_changes.csv).
- The three baseline GeoTIFFs and four examples under `projections` are aligned with the national grid. Sea is −9999. The offline Python tool supports annual temperature, annual rain, May–October rain and November–April rain. For consistent drought scenarios run it with each model's name, then summarise the resulting impacts across models. A cellwise percentile rarely represents a single model.

From the extracted folder with Python, NumPy and GDAL installed, generate paired rasters outside the original directory.

```sh
python -B data/climate/climate_grid.py data/climate ssp245_2040 dry_mm dry-access.tif --model access-cm2
python -B data/climate/climate_grid.py data/climate ssp245_2040 temp_c air-access.tif --model access-cm2
python -B data/climate/climate_grid.py data/climate ssp585_2080 rain_mm rain-p90.tif --stat p90
```

A sample SQLite query compares where people live to each place centre. Limit it to one case at a time.

```sql
SELECT p.place_id, p.name, p.residents,
       a.dry_mm AS centre_mm, h.dry_mm AS home_mm,
       p.coast_1m, p.coast_samples_1m
FROM places p
JOIN annual a ON a.place_id=p.place_id
JOIN residential h ON h.area_id=p.place_id AND h."case"=a."case"
WHERE a."case"='ssp245_2040'
ORDER BY abs(h.dry_mm - a.dry_mm) DESC, p.place_id
LIMIT 10;
```

## Rebuild and verify

The [catalogue](data/climate/catalog.json) identifies the source edition, input hashes, model and products. [SHA256SUMS](data/climate/SHA256SUMS) checks file integrity. From the atlas checkout, use the verified national and study inputs, the unpacked A2 register and the saved climate responses. A build uses no network. Use a new directory and a QGIS Python environment with GDAL and its GeoPackage validator, PROJ data, pyproj, NumPy, Shapely 2.1 or later, SciPy, Pillow and NetworkX. The browser test uses Playwright Chromium.

```sh
python -B scripts/climate_atlas.py build NEW_DIRECTORY
python -B scripts/climate_atlas.py verify NEW_DIRECTORY
python -B tests/place_setting.py
python -B tests/climate_model.py NEW_DIRECTORY
python -B tests/climate_coast.py NEW_DIRECTORY
python -B tests/climate_event.py
python -B tests/climate_grid.py NEW_DIRECTORY
python -B tests/climate_project.py NEW_DIRECTORY --views PREVIEWS
python -B tests/climate_release.py NEW_DIRECTORY
mise exec -- node tests/climate.mjs NEW_DIRECTORY/Climate.html
```

The grid test compares 96 rasters with 39,840 place values. Other checks reconstruct occupied cells, compare model results before rounding, reconcile both inspection policies with the national reference, independently route the high-stress case and render all five layouts from a relocated project. These tests establish internal consistency. Observed local weather, survey heights and calibrated channel sections would be needed for estimates in a real country.

## Sources and reuse

[Solmara licence](LICENSE) · [Azgaar notice](licenses/Azgaar-MIT.txt). Preserve the following credits with the source data and derivatives.

- NASA Langley Research Center POWER Project, funded through the NASA Earth Science Division Applied Sciences Program. Meteorology from NASA GMAO MERRA-2, accessed through [POWER](https://power.larc.nasa.gov/).
- The World Bank: Climate Change Knowledge Portal, CMIP6 monthly climatologies and annual indicators: World Climate Research Programme and the participating CMIP6 modelling centres. See the [provider terms](https://climateknowledgeportal.worldbank.org/index.php/download-data) and [CC BY 4.0 licence](https://creativecommons.org/licenses/by/4.0/). The original query responses are included. Model selection, adjustment, transfer, spatial allocation, derived statistics and simulations are Solmara's own. The providers have not endorsed this exercise.
