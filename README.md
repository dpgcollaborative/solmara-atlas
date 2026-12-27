# Solmara Atlas

Solmara is a fictional island country for public-service demonstrations. The DPG Collaborative atlas gives partner teams one geography for a civil-registration event, a patient referral, a household enrolment, a business opening or an emergency response. The baseline is 1 January 2026. Navaro is the capital and main port.

[Explore the web map](https://dpgcollaborative.github.io/solmara-atlas/) · [Read the import guide](DATA.md) · [See the sources and licences](PROVENANCE.md)

| What you want to do | Download |
| --- | --- |
| Pick a family, school, bank or public service | [Life in Solmara](COUNTRY.md) · [District figures, institutions, sites, residents and stories](DATA.md#country-and-people) |
| Set up civil registration: codes, formats, offices, staff and population | [Civil registration tables](DATA.md#civil-registration) |
| Follow an application from both desks | [Ten service stories](COUNTRY.md#follow-a-case) · [Starting cases](data/country/scenarios.csv) · [Businesses, staff, addresses and rules](DATA.md#service-stories) |
| Explore how families earn and spend | [January household budgets](HOUSEHOLD-ECONOMY.md) · [Income, spending and resources CSVs](DATA.md#household-economy) |
| Compare dry and rainy journeys to all 70 sites | [Facility trips CSV](data/country/facility-travel.csv) · [Routes and land use](DATA.md#facility-trips-and-land-use) |
| Browse maps offline in a browser | [Offline HTML map bundle](data/solmara-web-map.zip). Unzip it and open `index.html`. |
| Open layers, inspect attributes or print in QGIS | [QGIS bundle](data/solmara-qgis.zip). Unzip it and open `solmara-context.qgz` with the three GeoPackages alongside it. |
| Load administrative areas or places into a demo | [Excel workbook](data/administrative/solmara-administrative-areas.xlsx), [area CSV](data/administrative/solmara-administrative-areas.csv), [gazetteer CSV](data/administrative/solmara-gazetteer.csv). |
| Import boundaries | GeoJSON [ADM0](data/administrative/solmara-adm0.geojson), [ADM1](data/administrative/solmara-adm1.geojson), [ADM2](data/administrative/solmara-adm2.geojson), [ADM3](data/administrative/solmara-adm3.geojson), or [all four as shapefiles](data/administrative/solmara-administrative-boundaries-shapefile.zip). |
| Build scenarios around facilities, connectivity or travel | [Context datasets](data/context) and [field notes](DATA.md#service-and-access-scenarios). |
| Add a map to a presentation | [Country map](maps/country.png) or [Marindi Valley map](maps/marindi-valley.png). |

The data describes 1 country, 4 provinces, 12 districts, 66 communes, 415 named places and 70 example service locations. Start with one CSV or one GIS layer and join on its published code. For example, `XS-0402` identifies Navaro district across the tables and maps.

## Try the map

Open [Marindi Valley](https://dpgcollaborative.github.io/solmara-atlas/?view=marindi#map) to see the town between Lake Indara and the fields. A numbered marker groups nearby places. Select it to zoom in. The **Built-up areas** and **Farmland** controls let you inspect town blocks, parks and roofs separately from fields.

Choose **Explore a service story** in [the local viewer](index.html). Follow Marindi Santos from her company registration to her first premises permit. Compare the company registrar’s question with the answer and the final entry. The map also works offline. To open a particular case, append `?scenario=SCN-04#map` to the address of `index.html`.

To compare travel times, choose Elvessa Corgan for the walk to Marindi District Hospital or Lina Corgan for the walk to school. Select a season to draw its route in blue. Try Marindi Market Hall to see how the route itself changes in the rain. Choose **Show all story links** to see the family’s other stops. English, Esperanto, French and Arabic are available. The language menu keeps the current trip.

The [service directory](data/country/services.csv) includes schools, banks, market and transport sites, welfare and identity offices, health services, civil registration and emergency support. District figures include the wider network. Turn on **All 261 health facilities** under **Map layers** to see every hospital, health centre and nursing station. Select one for its beds, staff, electricity, water and internet. **All 22 civil registration offices** adds the places that register births and deaths. **Nearest hospital or office** compares settlement centres, using all 14 hospitals and the civil registration offices. **Same settlement** means the service is in town. Choose a resident or place above to see the journey to the facility itself.

In QGIS use the **Marindi services** project bookmark. Open **Demo context → Facility trips** and turn on a walk for either season. Under **People and services**, enable households to see the starting points, or **All health facilities** and **All civil registration offices** for the full networks. Try the **Pyr services** bookmark for island outreach. The **Timeline** table separates past events from demo scenarios. Under **Area shading**, compare account access, livelihoods, poverty and cyclone exposure.

The map and datasets are synthetic and intended for testing and demonstrations. Their coordinates sit in the Indian Ocean. Treat the codes as local to this fictional country and keep the dataset out of production reference lists.

Atlas and viewer licence [Apache 2.0](LICENSE). Third-party notices for [Azgaar](licenses/Azgaar-MIT.txt) and [Leaflet](licenses/Leaflet-BSD-2-Clause.txt).
