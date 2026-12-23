# Health in Solmara

On 3 February 2026 Elvessa Corgan walks into Marindi Community Health Centre. Midwife Aurela Aldaven measures her blood pressure, and they agree that she will have her second child at the district hospital. Six weeks after the birth she is back, with Nela in her arms. Between those two visits the family meets a health centre, a hospital and a registrar. Each one writes something down.

This page describes the health network and the figures behind such stories. **Everything here is invented.** The rates are planning assumptions for demonstrations. They need review by a health specialist before anyone uses them for training or for advice on care.

## The network

[Facilities](data/health/facilities.csv) lists all 261 permanent facilities in the [district totals](data/country/districts.csv): 14 hospitals, 102 health centres and 145 nursing stations. The 15 that the atlas already named keep their ids, names, points, services and referrals. The other 246 are `HF-014` to `HF-259`.

- **Health centres** stand in the larger towns and villages. **Nursing stations** serve smaller places that are far from a centre.
- **Every commune but one** has a health centre or a nursing station. Nurses walk to Arnyr for a visiting clinic, `HC-003`, which is outside the 261. The records of its 2,898 residents belong to nearby facilities in Vestrel.
- **Ketterin and Brenholm have no hospital.** Ketterin refers patients to Marindi and Brenholm refers them to Mero Quay.
- **Ten health centres more than 15 km from a hospital** have a small delivery room for their commune, marked `planned-delivery`. Two to four midwives share the work and are on call at night.
- **Ridgegate** is the busiest nursing station by far. It is the first stop for 11,022 people.

[Catchments](data/health/catchments.csv) gives each of the 1,318,200 residents one first place to go. It is a planning figure, since people may choose another. Hospitals receive referrals, so their own catchment is zero. [Staffing](data/health/staffing.csv) gives midwives and nurses for each facility. A delivery room or hospital has at least one midwife for each 10,000 people it serves, or about 150 births a year. Hospitals have about one nurse for each bed. [Hospital access](data/health/hospital-access.csv) gives the quickest trip from each commune seat to any of the 14 hospitals, in both seasons.

[Infrastructure](data/health/infrastructure.csv) gives beds, power, water and connection for each facility. The 14 hospitals have 890 beds and the ten delivery rooms have 48, about 0.7 for each 1,000 people. Hospitals and facilities in towns and connected zones have steady internet. Elsewhere the connection follows the [mobile coverage](data/context/mobile-coverage.geojson), where it is mapped. 37 facilities have no internet and report by radio or voice call, among them Fenyr and Pyr. 53 nursing stations have no running water, and 43 facilities depend on a rural grid that often fails. The 13 facilities in the travel examples keep their published power and connection. The rest are design choices.

Hospitals in Eastmere, Lydessa, Salvet Quay and Vestrel are new to the list. The older health centre in each of those towns still shows the referral used in the [travel examples](DATA.md#service-and-access-scenarios).

## The assumptions

| File | What it says |
| --- | --- |
| [Coverage](data/health/coverage.csv) | Percent of women and children reached, by zone and year from 2024 to 2026 |
| [Conditions](data/health/conditions.csv) and [rates](data/health/condition-rates.csv) | Six common reasons for a visit and yearly cases per 1,000 residents in each zone |
| [Seasonality](data/health/seasonality.csv) | Monthly factors. A factor of 1.5 means half as many cases again as an average month |
| [Reporting](data/health/reporting.csv) | Share of monthly reports that arrive on time, late or not at all, by zone and season |
| [Vaccine supply](data/health/vaccine-supply.csv) | Weeks of stock after a delivery, when to reorder, and how often a delivery is missed |

**Births and deaths come first.** The country has 23,728 births a year. Infant mortality is 18 and under-five mortality 23 per 1,000 live births, which gives about 427 infant deaths and 546 deaths under five. A facility cannot deliver more babies than are born, and no health figure here should replace the civil registration figures.

**Coverage falls with distance.** In 2026 an estimated 96% of births in Navaro city take place in a facility, against 46% in the highlands. The zone averages hide good and bad facilities. For comparison, the [2016 survey in Timor-Leste](https://dhsprogram.com/pubs/pdf/SR244/SR244.pdf) found that 77% of women made four or more antenatal visits, 49% of births took place in a facility, and 49% of children aged 12 to 23 months had all basic vaccines. Solmara is set higher because nearly half of its people live in towns.

**Malaria is low and local.** About a third of the people live where there is none. It continues around Lake Indara and the irrigated fields, and peaks from January to April. The seasonal pattern follows the [Comoros](https://www.frontiersin.org/articles/10.3389/fpubh.2025.1470021/full), where transmission peaks in the rainy season from November to April. The rate is a scenario choice.

**Vaccines follow a simple schedule.** BCG at birth, three doses of a combined vaccine from six weeks with four weeks between doses, and measles at nine months. This is a simplified version of the [WHO summary](https://cdn.who.int/media/docs/default-source/immunization/tables/immunization-routine-table1.pdf). A facility orders when it is down to about a month of stock. Outer islands and highland stations hold more, because porters and ferries cannot always get through.

**Late is not the same as missing.** Remote facilities send fewer reports on time, above all in the rainy months. No published source supports the exact percentages. They are design choices.

## Eight stories

Each [story](data/health/stories.csv) starts with a person and a question. The [health timeline](data/health/timeline.csv) gives the dates and adds to the [main timeline](data/country/timeline.csv). New [health staff](data/health/staff.csv) appear only here. Patients other than the named residents are anonymous.

**SCN-31 · Nela’s first weeks.** Elvessa has an antenatal visit at `HC-001` and gives birth at `HF-002` on 12 March. The registrar registers the birth on 17 March. On 23 April Aurela vaccinates Nela and sees that the birth is registered. *The surprise:* four events, three offices, and none of them alone knows the whole story.

**SCN-32 · A record from abroad.** Casimo Peravel was born overseas and arrives with a foreign vaccination card. Favina fears that he must start again. *The surprise:* the card counts. He needs measles vaccine twice, four weeks apart, and nothing else.

**SCN-33 · The children the ferry missed.** Rough seas stop supplies for Pyr from January to March. Fewer children are vaccinated, although the nurse is at her post every day. *The surprise:* one April visit reaches many of them, and the list shows exactly who is still waiting.

**SCN-34 · Fever after the rains.** In the week of 9 March malaria cases in Talmera pass the alert level. *The surprise:* the whole district line rises, yet the rest of the valley has an ordinary season. You see that only when you look commune by commune.

**SCN-35 · The storm.** After the cyclone of 11 February 2025 many facilities fall silent in five districts. *The surprise:* most were open and could not send a report. A missing report is a question.

**SCN-36 · The empty fridge.** Fenyr is reached on foot. Its measles vaccine arrives in early September and is gone by the end of December. *The surprise:* the fall in vaccinations comes in January, but the stock record gave the warning in October.

**SCN-37 · Too good to be true.** Odrena reports 130 first antenatal visits in September 2025. A place that size has about 14 a month. *The surprise:* the paper form says 13. One extra zero moved the whole district.

**SCN-38 · Where to put the next midwife.** Three districts ask for the post. Among them, Brenholm has the most births for each midwife, and Carrowen has the most births. Orivale has the longest mapped trip to a hospital, from Murek in the hills. Corga in Carrowen has no mapped route at all. *The surprise:* the data does not choose. It shows what each choice leaves unsolved.

Keep health details out of the other stories. The registrar needs the facts of a birth, never a test result. The welfare office needs no health record at all.

## Change it

Edit the CSV files for the assumptions and stories. Facilities, catchments, staffing, infrastructure and hospital access come from the first two scripts. The first uses a fixed seed, so it writes the same files every time. The next two refresh the maps and the nearest-hospital trips:

```sh
python3 -B scripts/build_health_facilities.py
python3 -B scripts/build_hospital_access.py
python3 -B scripts/build_hospital_travel.py
python3 -B scripts/build_health_map.py
python3 -B -m unittest discover -s tests
```

Then run `build_qgis.py` and `package_maps.py` as described in [the data guide](DATA.md#facility-trips-and-land-use) to refresh the QGIS files and the offline downloads. The home and town trips in `facility-travel.csv` still go to the 70 service points only, because the other facilities have no mapped street or path to their door.
