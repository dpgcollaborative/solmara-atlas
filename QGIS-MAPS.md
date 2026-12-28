# Solmara Maps for QGIS

[Download the current QGIS project](https://dpgcollaborative.github.io/solmara-atlas/data/solmara-qgis.zip) or choose **Download for QGIS** in the Maps information panel. Extract the entire ZIP. Keep the GeoPackage and four rasters beside **Solmara Maps.qgz**. Open that project and choose a map theme from the eye menu above Layers. Use the project bookmarks in the Browser panel to move around. No plugin or internet connection is required.

## Three ways to start

1. Choose **01 · Maps** and the **Navaro · Old Olive Road** bookmark. Switch to **02 · Register** without moving the camera. The same doorway IDs let you compare the proposed and registered locations. The register remains the basis for access calculations.
2. Try **Marindi · Market Square**, **Eastmere · The working quay**, **Odrena · Water between the fields** and **Orvan · Terraces**. Zoom closer for entrances and street names. Return to **Solmara** for a country view.
3. Choose **08 · Rainfall history** or **09 · Temperature history**. Open the Temporal Controller, enable animated navigation, select the project time range and set the step to one month. Move from January 1981 through December 2024. Temperature shows the change from that month's 1991–2020 average. Rainfall shows the monthly total in mm. With time navigation off, these themes show January 2024.

## Reading the layers

- **01–03** show streets, the register and terrain. Buildings appear at street scale. Proposed parks, gardens, canopy, fields and colours illustrate the landscape. The 782 Marindi farm plots have their own layer. The register and proposed layouts share `door_id`. Use `map_id` to compare buildings within this edition. The `moved` field compares the geometry itself. Some changes affect only the approach. The map omits three empty or zero-length road fragments. The display lines are unsuitable for routing.
- **04–07 and 17** cover age 65+, access within an hour in dry or rainy weather, services and the extra 15-minute delay at settlement proxies. Zoom from districts to communes to settlements. Each area percentage divides counts of people. Expand the service directory legend to select categories. The `position` and `source` fields distinguish recorded entrances, site points and scenarios. A centre represents an entire settlement. Street landmarks exclude those proxies.
- **08–11 and 16** cover historical and projected climate. Historical colours average modelled settlement centres in each area. National land averages in Maps use a different denominator. The annual view starts at 2024. Normals use 1991–2020. Projection changes compare with 1995–2014. For another period, change the layer filter and rename the filtered layer in your project copy.
- **12–14** cover separate stress tests. Coastal exposure counts residents at building centres reached at +1 m. This does not predict loss. The cyclone view uses 14% more rain with the combined crossing policy. Two ferry pauses have no location in the crossing inventory. The runoff grid uses the separate 130 mm storm.
- **15** shows the six classes of land cover, at 400 m resolution. Relief and runoff use 100 m cells.

The GeoPackage contains all scenarios. In the Browser panel, add an unfiltered copy of a table from **Maps.gpkg** to investigate other values. Tables with repeated locations need one date or scenario selected before drawing.

| Table | Example filter | Available values |
| --- | --- | --- |
| climate_annual | `year = 2000` | 1981–2024 |
| climate_normals | `month = 1` | 0 for annual, 1–12 for months |
| climate_projection | `scenario = 'ssp585_2080'` | baseline or ssp126, ssp245, ssp370, ssp585 with _2040 or _2080 for 2040–2059 or 2080–2099 |
| climate_coast | `level_cm = 100` | 25, 50, 100, 200, 300 |
| climate_storm and storm_crossings | `increase_pct = 14 AND policy = 'combined'` | 0%, 7%, 14% or 28% extra rain. Compare the same policy (combined or expanded) in both layers |

## Updating the project

Maps publishes a fresh ZIP with every release after checking the data and rendering all themes. Each downloaded project is an offline snapshot. Its `atlas.json` records the G2 geography, P2 population and services, A4 addresses, H3 housing, C3 climate, source fingerprint and feature counts. The map uses EPSG:32744 in metres. Keep annotations in a separate project copy. Regenerating the bundle never writes into an earlier one.

From the [Solmara Atlas repository](https://github.com/dpgcollaborative/solmara-atlas), use the Python interpreter supplied with QGIS, with GDAL data available and Node 24 on the path. This build uses the checked-in Maps tiles. It does not require the full research archive. Tested with QGIS 4.4.

```sh
python scripts/maps_qgis.py ../solmara-maps-qgis.zip
unzip ../solmara-maps-qgis.zip -d ../verify-maps
python tests/test_maps_qgis.py --verify "../verify-maps/Solmara Maps"
python tests/maps_qgis_render.py "../verify-maps/Solmara Maps"
```

The checks compare the extracted copy with the current source files. See [climate methods](https://github.com/dpgcollaborative/solmara-atlas/blob/main/CLIMATE.md) and [provenance](https://github.com/dpgcollaborative/solmara-atlas/blob/main/PROVENANCE.md) for interpretation and attribution.
