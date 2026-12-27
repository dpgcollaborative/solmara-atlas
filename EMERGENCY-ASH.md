# The return list at Pyr Landing

[Play offline](emergency/index.html#ash) · [Read the incident](data/emergency/ash/incident.json) · [Check the map](data/emergency/ash/geography.json) · [Follow the decisions](data/emergency/ash/timeline.csv) · [Compare runs](data/emergency/ash/comparisons.csv) · [Trace groups](data/emergency/ash/ledger.csv)

**Two plans carry the same number of people. Who gets left behind?** In this fictional August 2026 exercise, an offshore eruption interrupts the Pyr ferry. People on both shores want to return. Pyr also relies on freight, and the relief point has only two days of supplies. The exercise lasts ten days. There is no evacuation order and no benefit decision.

## Five minutes with a decision maker

Play **A B B A A** (`01100`). Switch only **Freight** to A (`01000`). Both plans release local supplies, visit hosts, use the longer passenger list and replenish stores on day 9.

| At day 10 | Five days of packs · 01000 | Three days plus transfer equipment · 01100 |
| --- | ---: | ---: |
| People carried on day 6 | 58 | 58 |
| People still waiting | 38 | 38 |
| Assisted pairs still waiting | 13 | 5 |
| Originally missing from the list who crossed | 12 | 16 |
| Days the relief point issued packs | 10 | 9 |
| Days of stock left after day 10 | 3 | 2 |

Ask someone to speak for group **F**, two travellers and their two companions staying on Pyr. With the equipment, all four cross. Four additional people from E cross too. Now speak for group **H**. Eight fewer of those solo travellers cross. At Carrowen, eight additional people from A cross and eight fewer from D. The relief point misses day 8 even though it ends the exercise with stock.

Switch only **Return** from `01100` to `01101`. A second passenger trip carries 20 people, including all five remaining pairs. Eighteen people from D still wait in Carrowen. Nobody in this sample waits on Pyr. The relief point misses days 8, 9 and 10. Ask which team can confirm a further delivery and who will contact D.

## Facilitate a 20-minute exercise

Assign a landing clerk, a traveller staying with hosts, a relief storekeeper and an access coordinator. Give each a chance to challenge one assumption. Read each report only when its round starts. Allow three minutes per round and five for the comparison. The incident file and this guide reveal later information.

| Time in Solmara · UTC+05:00 | Information to release | Decision and handover |
| --- | --- | --- |
| Hour 6, before the first issue | Pyr Nursing Station radios a stock count. The operator has stopped both passenger and cargo movements. Carrowen requests 24 beds for tonight. | The district can fund one order. Release two additional days of local stock or secure the rooms. Record who will check on the other request. |
| Day 2 | The terminal has 76 booking rows. Hosts report omissions and people have rebooked on paper. | Clerks can investigate repeats or visit hosts. Ask who can correct the list without a phone and how they will receive a reply. Give no total for distinct travellers yet. |
| Day 3 | The operator confirms freight only. Local carriers can complete the walk to the relief point before the day 4 issue. | Load five days of packs or three plus transfer equipment. Ask for the receipt at the village, separate from the landing tally. |
| Day 6 | One round trip can carry passengers. Each assisted pair needs two seats and support getting on and off. | Choose 32 seats and two assisted pairs or 24 seats and six assisted pairs **per direction**. Equipment adds capacity for four pairs without adding seats. Ask about the onward journey. |
| Day 8 | Review of both lists identifies six repeated entries and 26 omissions. The operator confirms one day 9 shift. | Send four days of supplies or run a smaller passenger trip. Require a follow-up plan for each shore and the relief point. |

**Challenge at the desk.** “We put our names down twice. My sister travels with me. Which entry will you remove?” Use A. Ask each person privately which trip is still needed. Confirm any repeat with the operator and preserve two distinct seats for a travelling pair. A common address, surname or contact number cannot establish a duplicate. Give a paper acknowledgement, a time for review and a way to receive the answer in the traveller’s preferred language and format. Keep disagreements open for a second clerk. Radio can arrange a visit without broadcasting names or assistance requests. The day 8 resolution of every discrepancy is a deliberate simplification.

**Challenge at the landing.** Ask the traveller what would make the transfer usable, including any device, companion or information needs. If the onward handover cannot be confirmed, pause the exercise. Mark that journey unresolved and ask the receiving team to arrange a new check. The replay assumes successful handovers for every person carried. A seat alone cannot prove one. The paired requests are examples chosen by these travellers. Many people travel independently or need different support.

**Close the exercise.** Ask the terminal to reconcile the two boarding counts with both receiving desks. Ask the local team to check continuing accommodation and to contact anyone missed at the hosts’ addresses. The storekeeper should give the next expected issue date or mark it unknown. The visiting ID team can reschedule a missed appointment independently. No onward arrival, future trip, ID decision or payment is simulated.

## What comes from Solmara

[G2](REFERENCE.md) supplies places, services, ports and links. [Life in Solmara](COUNTRY.md) describes the island’s dependence on the ferry. Use the national GeoPackage in the [sealed reference](data/reference/solmara.gpkg) to inspect these records.

| G2 record | Relevance to this exercise |
| --- | --- |
| Carrowen Harbour `ST-0271` and Pyr Village `ST-0739` | Carrowen has 25,000 residents and patchy mobile coverage. The village has 3,780 residents and no mobile signal in the reference. Its wider commune has 10,218 residents. The exercise group cannot estimate demand for either place. |
| Pyr Ferry `FR-02`, edge `NE-5103ecd993d25040` | The mapped link runs about 45.55 km from Carrowen Harbour port `PT-0271` to Pyr Landing `PT-0739`. The terminal service `TR-001` is a separate stop. Both settlement centres are distinct from the boarding points. |
| Landing access `NE-6c4b9f21449e4007` | A 3,152 m trail segment begins at the Pyr port. It has no modelled vehicle access in either season. This is only part of the trip to the village. The exercise assumes carriers and transfer arrangements. |
| Pyr Nursing Station `HF-012`, Pyr Island School `SC-005`, Pyr National ID Outreach `ID-004` | The station has offline radio and solar battery power. School supplies and visits by the ID team rely on the ferry. The relief point beside the school is fictional. |

[Climate methods](CLIMATE.md) describe separate rainfall and sea-level exercises. The scripted ash advisory uses neither. No eruption source, plume, exposure, tsunami, damage, maritime clearance, accessible route or timetable has been inferred from terrain or climate. No Cyclone Recovery Cash rule applies. This is a discussion exercise with invented capacities and no operational guidance.

## Audit the comparison

The [incident](data/emergency/ash/incident.json) contains eight disjoint groups. `home` is the intended destination and `at` is the starting location. Both join to G2 place IDs. Keep run codes as five characters in screen order. A is `0` and B is `1`. Join the ledger to group `id` within the run.

- **Reconcile the list.** 76 original rows minus six repeated reservations plus 26 absent people gives 96 distinct travellers. Groups A–D account for 58 in Carrowen, E–H for 38 on Pyr. Of the 96, 34 travel in 17 assisted pairs. Every companion counts once. Four extra reservations in Carrowen and two on Pyr hold seats until checked. They never add passengers. Omitted groups enter the day 6 queue only after host visits. Everyone still waiting enters the day 9 queue if it runs.
- **Read the queue.** Use file order separately per leg. Assisted pairs precede solo travellers. Among solo travellers, newly found people precede those already listed. Move past a pair if support or seats run out. No standby list fills late releases. Unused seats on one leg cannot satisfy the opposite queue. These rules favour some groups over others. Invite a different ordering and discuss whose wait would change.
- **Balance each group.** `first + second + waiting = count`. `pairs` counts pairs in the original group. `pairs_waiting` counts remaining pairs, already included as people in `waiting`. `lodged` counts first-night beds confirmed by the district. Zero leaves other sleeping arrangements unknown.
- **Balance the store.** A day of stock covers one issue for a fixed island group separate from the travellers. Count days 1–10. Start with two days, plus two if locally released. Add day 4 and day 9 cargo before those issues. Deduct one on each covered day, never below zero. `stock_days + gap_days = 10`. `stock_days + reserve_days` equals all available supply. A missed issue stays missed. Quantities per pack, household needs, costs and prices are outside the model.

| Further comparison | What changes |
| --- | --- |
| `00000` → `10000` · Tonight | 24 confirmed beds, one missed issue on day 3. No change in boardings. |
| `00000` → `01000` · Lists | Visits bring 12 previously unlisted people aboard. Four more people wait in Carrowen and six fewer wait on Pyr. |
| `01100` → `01110` · Boarding | More transfer time brings the waiting assisted pairs down from five to one. Overall boardings fall from 58 to 42. |

## Evidence behind the choices

| Source and scope | Observation | Use and limits |
| --- | --- | --- |
| Vanuatu National Disaster Management Office, January 2018, [Ambae 2017 operational review, Logistics, p. 19](https://ndmo.gov.vu/resources/downloads/41-past-disaster-events/43-volcanic-activity-ambae-ambrym/55-lessons-learnt-reports?download=180%3A01-ndmo-ambae-response-operational-summary-and-review-report#page=19) and [Evacuation Centre Management, p. 21](https://ndmo.gov.vu/resources/downloads/41-past-disaster-events/43-volcanic-activity-ambae-ambrym/55-lessons-learnt-reports?download=180%3A01-ndmo-ambae-response-operational-summary-and-review-report#page=21) | Organisers sent goods to Ambae ahead of returning evacuees. Port Vila registration identified 1,190 possible returnees. The report records 72 boarding one named ship. In Sanma, some hosts attended registration in place of guests. | Split cargo clearance, attendance and boarding. Ask to hear directly from guests. The Port Vila counts refer to different stages. They establish neither a duplicate rate nor what happened to other returnees. Ambae involved a mass evacuation. Pyr models interrupted travel. |
| Vanuatu Gender and Protection Cluster, April 2018, [Ambae protection monitoring lessons, p. 1](https://ndmo.gov.vu/resources/downloads/106-cluster-materials/31-gender-and-protection-cluster/69-iec-materials-ambae-2018?download=205%3Agpc-key-issues-and-responses-april-2018#page=1) | Following the 2017 evacuation, the cluster raised support at both ends of a trip, mobility devices and keeping people together. | Ask for a confirmed transfer and preserve the chosen party. The report supplies no paired travel rule, seat capacity or transfer rate. |
| UNICEF Pacific, January 2023, [Tonga, one year on, sections 1–2](https://www.unicef.org/pacificislands/media/3786/file/Tonga%3A%20One%20Year%20On.pdf#page=3) | After the January 2022 eruption and tsunami, UNICEF shipped emergency material. The Ministry of Health distributed kits to families with UNICEF support. Schools also received kits. | Count issues at the relief point separately from shipments. Tonga experienced several overlapping shocks. The report cannot isolate ash effects or set Pyr’s daily stock needs. |
| Low and colleagues, 7 December 2023, [Tonga response evaluation for CARE Australia, MORDI Tonga Trust and Talitha Project, p. 17](https://www.careevaluations.org/wp-content/uploads/Hunga-Tonga-Hunga-Haapai-Volcano-and-Tsunami-Response-evaluation-report-FINAL-for-circulation.pdf#page=17) and [pp. 33–34](https://www.careevaluations.org/wp-content/uploads/Hunga-Tonga-Hunga-Haapai-Volcano-and-Tsunami-Response-evaluation-report-FINAL-for-circulation.pdf#page=33) | Unstable phone access hindered interviews in Ha’apai. The evaluation records limited engagement with people with disabilities. Caregivers took part in some discussions, but evaluators did not directly interview people with disabilities. | Offer in-person corrections and check arrangements with travellers themselves. Treat missing responses as unknown. These findings describe an evaluation sample and programme experience. They cannot establish whom a Pyr visit would reach. |

## Verify

From the atlas root, run the focused replay tests and the shared build check. The tests verify the G2 ferry and service joins, exercise all 32 combinations and check that later choices cannot change earlier receipts.

```sh
mise exec -- uv run --no-cache --offline --no-project --python "$(mise which python)" python -B tests/emergency_ash.py
mise exec -- uv run --no-cache --offline --no-project --python "$(mise which python)" python -B scripts/emergency_build.py --check
```

[Solmara licence](LICENSE) · [Map provenance](PROVENANCE.md) · [Azgaar notice](licenses/Azgaar-MIT.txt)
