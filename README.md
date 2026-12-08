# Solmara Atlas

Solmara is a fictional island country for public-service demonstrations. The DPG Collaborative atlas gives partner teams one geography for a civil-registration event, a patient referral, a household enrolment, a business opening or an emergency response. The baseline is 1 January 2026. Navaro is the capital and main port.

[Explore the web map](https://dpgcollaborative.github.io/solmara-atlas/) · [Read the import guide](DATA.md) · [See the sources and licences](PROVENANCE.md)

| What you want to do | Download |
| --- | --- |
| Browse maps offline in a browser | [Offline HTML map bundle](data/solmara-web-map.zip). Unzip it and open `index.html`. |
| Open layers, inspect attributes or print in QGIS | [QGIS bundle](data/solmara-qgis.zip). Unzip it and open `solmara-context.qgz` while both GeoPackages are alongside it. |
| Load administrative areas or places into a demo | [Excel workbook](data/administrative/solmara-administrative-areas.xlsx), [area CSV](data/administrative/solmara-administrative-areas.csv), [gazetteer CSV](data/administrative/solmara-gazetteer.csv). |
| Import boundaries | GeoJSON [ADM0](data/administrative/solmara-adm0.geojson), [ADM1](data/administrative/solmara-adm1.geojson), [ADM2](data/administrative/solmara-adm2.geojson), [ADM3](data/administrative/solmara-adm3.geojson), or [all four as shapefiles](data/administrative/solmara-administrative-boundaries-shapefile.zip). |
| Build scenarios around facilities, connectivity or travel | [Context datasets](data/context) and [field notes](DATA.md#service-and-access-scenarios). |
| Add a map to a presentation | [Country map](maps/country.png) or [Marindi Valley map](maps/marindi-valley.png). |

The data describes 1 country, 4 provinces, 12 districts, 66 communes, 415 named places and 23 sample public facilities. Start with one CSV or one GIS layer and join on its published code. For example, `XS-0402` identifies Navaro district across the tables and maps.

The map and datasets are synthetic and intended for testing and demonstrations. Their coordinates sit in the Indian Ocean. Treat the codes as local to this fictional country and keep the dataset out of production reference lists.

Atlas and viewer licence [Apache 2.0](LICENSE). Third-party notices for [Azgaar](licenses/Azgaar-MIT.txt) and [Leaflet](licenses/Leaflet-BSD-2-Clause.txt).
