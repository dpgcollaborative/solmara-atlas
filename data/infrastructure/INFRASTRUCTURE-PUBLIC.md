# Where should a fixed service go?

**Try the trip from Orvan.** In the geography option a nurse holds sessions in the village. The next stop for a referral is still Carrowen District Hospital. In rain the regional journey takes about 8½ hours. By contrast, Arnyr keeps its visiting clinic. A four-hour session there would require more than an eight-hour day once the team travels from its proposed base and back.

These are two hypothetical ways to locate the **292 unplaced fixed offerings** in six categories in P1 (`POPULATION-INVENTORY.md` in the Atlas source). Each keeps 33 named examples and all 72 district counts, including Ketterin's zero permanent civil offices. The six [visiting stops](public/outreach.csv) remain separate. A missing address tells us nothing about construction needs.

## What changes in rain?

Residents within 60 minutes from their settlement centre, out of 1,318,200. Use one column and one row at a time. Any fixed health facility includes all three health tiers.

| Destination | Named examples | Geography | Concentrated | Geography with 15 more minutes at each proposed destination |
| --- | ---: | ---: | ---: | ---: |
| Any fixed health facility | 969,100 | 1,278,520 | 1,231,010 | 1,265,763 |
| Hospital | 727,433 | 985,636 | 979,428 | 940,136 |
| Health centre | 534,395 | 1,113,608 | 1,061,299 | 1,055,848 |
| Nursing station | 102,009 | 984,568 | 1,203,857 | 670,470 |
| Civil registration | 941,523 | 994,450 | 946,093 | 975,600 |
| ID centre | 724,049 | 1,079,544 | 972,799 | 1,025,940 |
| Welfare | 516,121 | 968,583 | 968,583 | 880,238 |

The geography option reaches 8,190 of 14,299 residents in the remote-highland zone with a fixed health service within an hour, compared with 3,196 under concentration. Concentration gives more people a **second** health destination in another settlement within the hour, 1,109,439 versus 1,063,093. Both leave 18,594 island residents without a route to a hospital, civil office, ID centre or welfare office if both passenger ferries stop. Nursing stations on Nor and Pyr cannot substitute for those services.

The named comparison uses actual G2 stops. Proposed sites use settlement centres, which makes the local leg disappear. A zero in a proxy column means an unresolved local trip. The last column reroutes after adding an illustrative 15 minutes only at proposed destinations. It shows how sensitive nursing-station counts are to a single threshold near a large town. None of these comparisons includes the journey from home, a timetable, fares, capacity, clinical eligibility or a guarantee of service. The hospital alternatives (`PLANNING.md` in the Atlas source) use the same geography and timing rules.

## Placement

1. Keep all existing locations. Use G2's (`REFERENCE.md` in the Atlas source) nine additional hospital candidates selected for one-hour coverage in the geography layout and for minimum mean time in the concentrated layout. Both retain Navaro as national referral hospital. New hospitals, health centres and government counters require piped water, grid power and a main or local road at the centre with vehicle travel in both seasons. The screen says little about indoor radio, capacity, staffing, a site or a safe entrance.
2. Place one welfare office and at least one ID centre at each district seat. Allocate within each district. Use P1 births for civil desks, adults for ID and all residents for health. These weights describe possible catchments. They do not predict attendance. The concentrated option selects the largest local count divided by the number of offerings there after adding one.
3. For the geography option give each centre or counter a working catchment of district demand divided by the district quota, rounded up. Starting with the named sites, draw from the nearest remaining origins within 60 rainy minutes, up to that allowance. For each new offering, prefer the site with the highest sum of people drawn times minutes below 60. Break ties with the concentrated rule, then place ID. Multiple proposed offerings at one centre have separate IDs and unknown premises.
4. Allow at most one new nursing station per village of at least 500 people. Exclude places with another fixed health tier or the Arnyr visiting clinic. The geographical option starts with the national hospital and health centre networks plus named stations. Within each district prefer the station bringing most people within one hour who previously travelled over two hours. Next consider everyone previously outside an hour, then minutes saved for origins within an hour of the candidate, capping old times at two hours. Break ties by local population then ID. Update that district after each choice. All final trips allow crossing district borders. This rule produces possible options without solving for a national optimum.
5. For each layout compute shortest times on G2's bidirectional mixed network in dry weather and rain, then in rain with both ferry edges removed. Costs include the regional boarding waits. A backup means a different destination settlement. It could share the same bridge, ferry or staff.

## Who can complete the next step?

- **Referrals and mobile teams.** [Links](public/links.csv) keeps every explicit directory referral. The Marindi clinic, Ketterin civil team and Pyr ID team use their story links in this table only. Remaining links are scenarios. Additional hospitals report to Navaro, health centres to the nearest rainy hospital, and nursing stations to a health centre or hospital. Arnyr uses the same nearest-base rule. Turga uses its district welfare office. Check the origin and destination stops before interpreting a zero or blank. A missing time means the route is broken. For visiting teams the day flag allows a four-hour session plus both journeys within eight hours. Only Ketterin and Turga pass in dry weather, and only Ketterin in rain. The Pyr ID team needs about 237 minutes each way even in the dry case. Check overnight arrangements, special transport or a different session length before scheduling.
- **Birth notification.** [Handoffs](public/notifications.csv) pairs each hospital with the nearest fixed civil office in rain and a second settlement. It does not assert an electronic exchange, a civil counter in a hospital, or a required family trip.
- **Counter hours.** Public sessions are illustrative. Days 1 to 5 are Monday to Friday. Hours are local, opening inclusive and closing exclusive. Reserve four hours a day for appointments. Hospitals use three desks, health centres and welfare two, and other services one. Allow 20 minutes for a health-centre or civil appointment and 30 elsewhere. These are assumptions about front desks only. They say nothing about shifts, emergency provision or beds.
- **Appointment pressure.** Try one request for each of P1's 23,728 annual births. Reserve half the civil slots, six per staffed day, for birth intake over 48 weeks. In each run offer slots within 60 minutes in the nearest settlement first, then in another eligible settlement. In each pass shorter trips take priority, then origin and office ID. In the rainy geography option, 16,790 fit at their first destination, 332 elsewhere, 169 lack a slot and 6,437 are beyond an hour. Losing one staffed day each week raises reassignments to 602 and leaves 187 without a slot. The concentrated option fits 16,326 with five or four days but leaves 7,402 beyond an hour. This annual allocation omits daily peaks, schedules, repeat visits, residence rules and visiting sessions (`POPULATION-REGISTRATION.md` in the Atlas source). It cannot predict completion or registration rates.

## What transfers from other islands?

[Fiji's facility guidance, annex 6](https://www.health.gov.fj/wp-content/uploads/2021/03/Guide-for-CRESHCF.pdf#page=64) distinguishes rural catchments, isolation and utilities. Its [mapping caveat](https://www.health.gov.fj/tc-winston/fiji-health-nutrition-cluster/maps-for-geographic-reference/) is why proposed facilities retain settlement precision. [Timor-Leste's public-health strategy](https://cdn.who.int/media/docs/default-source/2021-dha-docs/7_sbcc-strategy-for-por--timor-leste_final_04-may-2023.pdf#page=14) distinguishes health posts, community centres and outreach. [Mauritius's primary care network](https://health.govmu.org/health/?page_id=5527) shows the value of more local tiers. Its 3 km aim does not transfer directly to Solmara's channels and trails.

[Samoa's national ID policy](https://www.sbs.gov.ws/nid_docs/SamoaNationalIDPolicy_v21.0FinalFinal.pdf#page=34) proposes community access and mobile registration. [Vanuatu's civil registry](https://crim.gov.vu/faqs) describes the hospital role in notification and registration assistance. These examples prompted the return-trip and handoff tests. Solmara retains its own agencies and fictional district counts. The appointment rates, session lengths, site screens and travel thresholds are scenario assumptions.

## Reproduce the comparison

Use a fresh staging directory with the builder (`scripts/infrastructure_public.py` in the Atlas source). The checks (`tests/infrastructure_public.py` in the Atlas source) compare every relevant named dry and rainy trip against G2 and both hospital layouts against its planning table.

```sh
mise exec -- uv run --no-project python -B scripts/infrastructure_public.py "$STAGE"
mise exec -- uv run --no-project python -B tests/infrastructure_public.py
```

Under `public/` read `sites.csv` for geography or `concentrated.csv` for the alternative. Use `source=authored` for the G2 subset. Join on `site_id` within one layout. `access.csv` and `appointments.csv` repeat population and birth counts across options. Filter by layout and scenario before selecting a service or staffing level. `summary.json` includes the parent manifest digests. The experiment changes neither parent.
