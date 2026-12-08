# Solmara data guide

Use snapshot `2026.4` when several teams need the same geography. The underlying profile revision is `solmara-context-2026.4` and the population reference date is 1 January 2026.

## Import administrative areas

| Level | Unit | Rows | Example code |
| --- | --- | ---: | --- |
| ADM0 | Country | 1 | `XS` |
| ADM1 | Province | 4 | `XS-04` (Corvala) |
| ADM2 | District | 12 | `XS-0402` (Navaro) |
| ADM3 | Commune | 66 | `XS-020205` (Marindi) |

- **Workbook.** The `ADM0` through `ADM3` sheets carry one administrative level per tab; headers are on row 1. `Gazetteer` has 415 named settlements and localities. Its `place_id` keys a point and `commune_code`, `district_code` and `province_code` join it to the hierarchy.
- **Flat CSV.** Read `admin_code` and `parent_code` as text and import in ascending `adm_level`. The country has a blank parent. Read the P-codes exactly, including the hyphen. `XS` is a Solmara demo namespace and has no assigned country or official humanitarian identifier here.
- **GeoJSON and shapefiles.** Import WGS 84 (EPSG:4326) in country-to-commune order. Use `admN_pcode` and `admN_name` for the code and name at that level. Each feature also carries ancestor P-codes and names. The shapefile DBF shortens `parent_code` to `parent_cod`; its P-code fields retain their full names. Keep each `.shp`, `.shx`, `.dbf`, `.prj` and `.cpg` together. GeoJSON coordinates are longitude, latitude.
- **QGIS.** Open `solmara-context.qgz` with `solmara.gpkg` and `solmara-context.gpkg` in the same folder. For the physical geography alone, open `solmara.qgz` with `solmara.gpkg`. Paths are relative, and both projects include the Country and Marindi Valley print layouts. QGIS uses WGS 84 / UTM zone 44S (EPSG:32744) for local measurements. The published projects were saved with QGIS 4.4.
- **Population.** `residents` is an authored scenario count. The country total is 1,318,200 across each level. Sum one level at a time. `valid_on` is the boundary baseline and blank `valid_to` indicates an active area in this snapshot.

The exchange layout follows the COD-AB pattern of one boundary resource per level, a gazetteer workbook, and P-code joins. Solmara is a standalone fictional dataset. Tools that only accept an HDX dataset URL need a file-import path or an adapter. For systems with a field mapping screen, use the `admN_pcode` and `admN_name` fields and test a small import in a demo environment first. [OCHA COD formats](https://knowledge.base.unocha.org/wiki/spaces/imtoolbox/pages/2493153411) · [OCHA boundary field conventions](https://github.com/OCHA-DAP/hdx-cod-ab-spec/tree/main/specs/boundaries) · [OpenSPP field mapping](https://docs.openspp.org/config_guide/area_management/hdx_integration)

## Service and access scenarios

- **Health:** use `facilities.geojson` or `facilities.csv`. Facility `id` is stable; `settlementId` links to `place_id` in the gazetteer, `districtCode` links to ADM2 and `refersTo` links to another facility. Try Marindi District Hospital and its referral to Navaro National Referral Hospital.
- **Civil registration and government:** use the office facilities and `responsibleOfficeId` where present. The same point and area identifiers can anchor a birth notification, a district office follow-up and an offline visit.
- **Connectivity:** `mobile-coverage.geojson` holds authored coverage polygons. Use `communities.geojson` for settlement-level access and household internet, and the facilities' `connection` field for facility connectivity. Unshaded land has no defined coverage scenario.
- **Seasonal travel:** `travel-times.csv` gives 33 communities × 2 service destinations × 3 travel modes × 2 seasons. Join `travelId` to the matching route geometry, where available, in `travel-routes.geojson`. Some trips are off-network, unreachable or use an inapplicable mode. Their minutes are blank. The scenarios use mapped routes and assumed speeds, crossing waits and seasonal closures. A useful test is Orvan on foot to a hospital in the dry and rainy seasons.
- **Development zones:** `commune-profiles.geojson` links each commune's zone, residents, households and density to its area code. The view spans the capital, industrial port, farming valley, remote highlands and ferry islands.

All counts, services and travel conditions describe fictional scenarios. The atlas provides use cases and shared geography for partner demos. Each product still needs its own import mapping and integration test.
