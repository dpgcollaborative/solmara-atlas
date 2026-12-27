# Solmara · Work and trade

[Open the offline atlas](data/infrastructure/Infrastructure.html) · [Run a workshop](INFRASTRUCTURE-DEMOS.md) · [Explore the QGIS maps](data/infrastructure/Infrastructure.qgz) · [Read the package inventory](data/infrastructure/infrastructure.json)

**A branch, an ATM and a wallet agent can all be open and still leave someone without cash.** In this fictional exercise, distributing an identical amount to every wallet agent allows 6,607 of 15,661 households to collect during a rainy morning. Reallocating cash to the shops people can most easily reach on local paths raises that count to 8,368. It also leaves a queue of 4,180. For the next decision, investigate staff time as well as cash.

I1 is a reversible scenario for 1 January 2026. G2 remains the national reference, with P1 as the population scenario and M2 as a walking alternative. None of the additional sites changes a village, road, official service record or resident. An example in the original stories is still fictional. Exact hours, service sessions, new commercial hosts, production opportunities and cash stocks are hypotheses.

## Start with a decision

Choose **Workshop** in the atlas. Each of the eight exercises opens with two roles and a question. Choose **Show the evidence**, then **Try it on the map** to explore the records behind it. The full guide is available [in text](INFRASTRUCTURE-DEMOS.md). Use **Save case** to download the selection and its figures as JSON. Copy the address bar to return to a view on the same computer.

| Start here | Change one condition | What to check |
| --- | --- | --- |
| [Beans in Osnor](data/infrastructure/Infrastructure.html#view=markets&shipment=osnor-hall&season=rainy) | Try the dry season and then the local fair | A 01:00 consignment can be ready for Marindi at 05:39 in the dry run. In rain it misses the 06:00 auction. The fastest mixed trip involves 21.2 km on foot. There is no supported through-road itinerary for that load. |
| [Navaro market closes](data/infrastructure/Infrastructure.html#view=markets&market=I1-MK-ST-0649&closed=yes&season=rainy) | Add 15 minutes for unlocated sites | The initial rainy closure costs 58,908 residents their one-hour option. Check the opening days of the next market before counting it as a substitute. |
| [Marindi Market Hall](data/infrastructure/Infrastructure.html#view=services&service=atms&site=AT-002&place=ST-0516&detail=yes) | Select the hall door or zoom out to the two crossings | One roof has a public market entrance and an ATM entrance with different hours. The market maps do not establish bridge width or safe passage. |
| [Rainy payday](data/infrastructure/Infrastructure.html#view=payday&paths=lanes&weather=rainy&plan=local) | Try each cash plan, then a second morning | Compare people served with the cash still in tills. The budget is unchanged across plans. |
| [The Rask household](data/infrastructure/Infrastructure.html#view=accounts&shock=fish_sunk&place=ST-0271) | Cancel fishing before or after paying trip costs | Replace fish kept for household meals. Reconcile operating costs and the boat loan separately. The teacher’s salary continues. |

## What is actually located

Use [sites](data/infrastructure/sites.csv) for the directory and [offerings](data/infrastructure/offerings.csv) for services. The directory has 2,393 records. It contains 70 authored examples, 1,136 financial offers at 1,029 possible commercial entrances and 1,187 records at settlement centres. Location quality is in `position`.

| Position | How to use it |
| --- | --- |
| `entrance` | The 70 examples retain their G2 site, national address, building and A4 door IDs. A second shelter entrance is recorded separately for SC-006. |
| `office`, `shop` | An existing A4 entrance is a candidate for a transaction. Only shop units in mixed buildings are used. The dwelling is excluded. A candidate vacancy, tenancy, permission or operator needs separate confirmation. |
| `centre` | A settlement is the best available location. No building or gate is assigned. Regional timing is optimistic, so a separate run adds 15 minutes. |

The 2,394 offering rows include **2,334 district-controlled services** across 11 categories. The 60 others are six visiting stops, ten further examples outside the district quotas and 44 markets including the named hall. Pyr Island School counts once as a site and twice as school provision. A branch with a wall ATM makes two offers at one entrance. Never sum catchments for different transactions or plans. The directory preserves roles at all 70 named examples, including 16 without a timetable.

Keep the [door and stop comparison](data/infrastructure/alignment.csv) when joining journeys. The regional engine routes named examples to their G2 stop to preserve named trips. For 68 of 70 examples the distance from that point to the A4 entrance exceeds one metre. The largest offset is about 47 m. An offset is a straight-line discrepancy, not an extra legal path. The local walking exercise uses the actual entrance. [J1 service journeys](SERVICE-JOURNEYS.md) uses the same I1 directory and retains the distinct shelter door.

## How a place earns a living

Read [places](data/infrastructure/economy/places.csv) with the [21 profiles](data/infrastructure/economy/profiles.csv), [activity options](data/infrastructure/economy/activities.csv) and [setting review](INFRASTRUCTURE-SETTING.md). Keep the original zone at the place level. Four communes have more than one zone. The profile selects a demonstration question for each settlement. Its resident count refers to where people live, never to the number employed in that activity.

1. Begin with the original nine descriptions in `data/country/indicators.json`. Keep the published words and the place and commune codes.
2. Give specific stories priority. A bean cooperative in Osnor, the irrigation store in Odrena, packing in Varen, shifts in Eastmere, the hall in Marindi, the Rask boat in Carrowen Harbour, services in Navaro and the proposed pharmacy in Lydessa guide eight examples. The [accounts](INFRASTRUCTURE-ACCOUNTS.md) keep a proposed business separate from an existing job.
3. Compare physical setting and trade. Review the distinction between a fishing settlement within 2 km of the sea and an inland seller, an upland centre above or below 300 m, a field strip within 2 km, and a 30-minute rainy journey to town. Smallholder areas with under 150 mm of May to October rain suggest a dry-season exercise. These are transparent choices for constructing stories. [Vary the cutoffs](data/infrastructure/economy/sensitivity.csv) and retain ambiguous cases.
4. Use the [annual and monthly context](data/infrastructure/economy/seasonality.csv) to compare C3 baseline and eight climate cases. The road-season column assigns the same G2 rainy costs in November to April and dry costs in May to October. It makes no future road, crop, storm or income prediction.

All 844 illustrated field polygons lie in the Marindi district sample. A zero elsewhere says nothing about local production. The 2 km relief screen uses the projected 100 m G2 grid, central differences and valid inland cells. `slope_cells` counts cells with grade from 5% up to 25% to check for a plausible hillside setting. It measures neither suitability nor cultivated hectares. Osnor’s 10.6 m settlement centre can coexist with a hillside holding. Its surrounding terrain spans about 740 m vertically. No parcel is assigned to the family.

The method follows the [FEWS NET household economy guide](https://fews.net/sites/default/files/2024-10/The-Practitioners-Guide-to-HEA.pdf#page=48) in looking at market links alongside production systems. [Statistics Mauritius on Rodrigues](https://statsmauritius.govmu.org/Documents/Census_and_Surveys/CA2014/CA_Rodrigues_Yr14.pdf#page=8) describes the gaps that arise when household farms have partial coverage. [Fiji’s agricultural census](https://agriculture.gov.fj/documents/census/2020FACINFOGRAPHICSOFMAJORFINDINGS.pdf#page=8) supports allowing different activities to coexist. [Samoa’s agriculture census](https://sbs.gov.ws/images/sbs-documents/Economics/SAMOA-AGRICULTURE-CENSUS/SAMOA_AGRICULTURE_CENSUS_2019.pdf#page=152) separates fishing for home consumption from sales. No foreign participation rates were applied.

Each activity has an `evidence_scope`. A story receipt, a household example, a facility and a proposed activity have different meanings. A collection shed confirms a place in the story but cannot establish the employment arrangement. Optional two-character [ISIC Rev.4 division hints](https://unstats.un.org/unsd/classifications/Econ/Download/In%20Text/ISIC_Rev_4_publication_English.pdf) help search by activity. Preserve leading zeros. An occupation alone cannot determine an employer’s industry. Own-use food and transfers stay outside the paid-job examples, following the distinction in [ILO forms of work](https://ilostat.ilo.org/methods/concepts-and-definitions/forms-of-work/).

## Routes, hours and appointments

The [market guide](INFRASTRUCTURE-MARKETS.md) covers 121 weekly sessions and ten seasonal supply comparisons. [Remove one market](INFRASTRUCTURE-FALLBACK.md) to distinguish the nearest destination from the only one within an hour. The 15 regular markets give 875,137 residents a one-hour option in rain. Including the less frequent sessions gives 1,041,909, with 353,565 depending on one option. A market across the trading week is not necessarily open on a particular day.

The [bank guide](INFRASTRUCTURE-BANKS.md) gives four location plans. The balanced directory preserves 113 branches, 398 ATMs and 636 wallet agents. Candidate machines and counters use a road-linked entrance within 150 m along its approach. All 396 new machines have vehicle contact in the two seasons. That does not guarantee a full delivery route. A short walk, a lower grade, closeness to the centre and separation from already selected locations guide the deterministic host choice. Where possible a branch uses an office. Each of the 289 standalone machines uses a shop. The other 107 share a proposed branch.

The [public-service guide](INFRASTRUCTURE-PUBLIC.md) compares two layouts for 325 offerings with six separate outreach stops. It screens a round trip for a visiting team and tests staffed sessions for 23,728 hypothetical births. The tables in `public/` start at settlement stops. For the same geography and rain, the hospital estimate falls from 985,636 residents within an hour at the centre scale to 860,125 using inhabited entrances. An additional 15 minutes at centre-only destinations brings that to 767,766. Use the matching geography and origin scale throughout a comparison.

The [national access runs](data/infrastructure/access/national.csv) and [settlement results](data/infrastructure/access/places.csv) start at 251,817 occupied entrances weighted to 1,318,200 residents. Each edge is searched in both directions. A same-edge shortcut and the zero-distance case of a household above a shop prevent unnecessary travel. Both approaches use the effective G2 walks at 3 km/h in dry conditions and 2 km/h in rain. Regional waits are already included. Ties go to the first site ID, so a counter and ATM at the same door can have unequal attributed catchments. Hours at 10:00 are a filter on destinations. The model does not book a time or promise the traveller will arrive before closing. The public hospital clock refers to administrative intake, never emergency department availability.

## A payment exercise that changes the decision

Use [the local walk comparison](INFRASTRUCTURE-LOCAL.md) to test a common modelling error. A household and an agent may share a lane before reaching a regional road. The local alternative takes the faster of the regional itinerary and an M2 walk within the same settlement. It uses existing public links and permits private links only to leave the origin or reach the destination. A route remains hypothetical. Neither known steps, a missing width, a household’s functional needs nor the 18 uncertain Marindi bridge approaches can be resolved by a uniform walking speed.

[UNCDF’s Fiji experience](https://www.uncdf.org/article/6203) and [GSMA guidance on agent liquidity](https://www.gsma.com/mobilefordevelopment/wp-content/uploads/2019/04/Essential_Considerations_for_Using_Mobile_Money.pdf#page=20) motivate the distinction between a successful credit, an active agent, actual cash in the till and enough staff time. The inputs below are authored stress assumptions.

- Draw 15,661 households without replacement from 313,224 modelled households, excluding the nine scripted households. Every selected household has a compatible pre-credited wallet with 600 XSL. They make one attempt at the closest available withdrawing agent if the journey takes up to an hour. MM-003 accepts deposits and transfers only. Branches and ATMs do not enter this exercise.
- Depart between 08:00 and 08:59. Round arrivals up to a whole minute and break simultaneous arrivals by draw order. Allow four minutes for a successful transaction to finish by 11:00. If a till has no cash, the attempt is classified as empty before checking time. Refusals take no time. No repeat, fee, borrowing or top-up is modelled.
- Give each of 635 agents 24 payments or reallocate the same total of 15,240 payment units, worth 9,144,000 XSL. Allocate six per agent first. Award each successive unit to the highest dry reachable household count divided by one plus units already allocated, to a maximum of 48. Break ties by lower allocation then site ID. A split uses two staffed mornings and the same opening stock across both. A second morning needs extra staff time.
- The signal stress keeps 574 agents with stronger simulated outdoor signal. Their site-level service or indoor signal remains uncertain. This screen differs from the stricter bank comparison that also requires reliable 4G. Cash at a closed agent remains in that till.

| Rainy morning, same draw | Equal cash | Regional forecast | Forecast with local walks |
| --- | ---: | ---: | ---: |
| Force every journey through the regional join | 4,443 | 5,980 | Outside this comparison |
| Allow shorter local walks | 6,607 | 6,422 | 8,368 |

With local walks, the regional plan performs worse than equal stock in all nine draws. Reallocating against the local walks yields 1,730 to 1,800 more collections than equal stock. Under the main draw, two mornings bring the local plan to 8,824. Changing service time alone from four to six minutes drops the single-morning local plan to 7,064. The result calls for a check of routing, observed demand, staffing and cash custody before expansion. It cannot establish actual uptake, customer compatibility or a cost-effective policy.

Start with [regional runs](data/infrastructure/payday/national.csv), [unchanged stocks with local routes](data/infrastructure/sensitivity/payday.csv) and [matched trials](data/infrastructure/refit/trials.csv). In `payday/` and `sensitivity/`, the tables separate the household’s settlement from the agent’s settlement. In `refit/`, `local` and `local_split` use the revised plan. The nine seed numbers label draws, not calendar years. Use one weather, allocation, travel option, draw and transaction duration at a time. The conservation checks count every credit once and every till unit as paid or still present.

## Reuse and verify

The [QGIS guide](INFRASTRUCTURE-GIS.md) covers the four map themes. Keep the GeoPackage and project together. The HTML itself works as a single file, without a server. `infrastructure.json` pins all three input editions, source hashes and package contents. The independent verifier needs only Python. Its checksums detect inconsistent copies and do not authenticate a publisher.

From the Atlas checkout, use a fresh destination outside the repository and a Python runtime with the project’s GDAL, Shapely, NumPy and PyQGIS dependencies. The build writes an `infrastructure/` child. It refuses to overwrite an existing workspace. The following commands assume the bundled QGIS Python is selected in the first command and standard Python is selected for the second.

```sh
python -B scripts/infrastructure_release.py build /path/to/new-workspace
python -I /path/to/new-workspace/infrastructure/verify_infrastructure.py /path/to/new-workspace/infrastructure
```

The independent G2, P1 and M2 packages are required for a rebuild. The I1 archive is sufficient to inspect and verify a delivered exercise. Replace inputs only as a new scenario after checking the site inventory shared with the journey study.
