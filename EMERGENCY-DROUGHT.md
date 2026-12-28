# Before the planting window closes

[Play the drought](emergency/index.html#drought) · [Facilitator inputs](data/emergency/drought/incident.json) · [Compare runs](data/emergency/drought/comparisons.csv) · [Group ledger](data/emergency/drought/ledger.csv) · [Round reports](data/emergency/drought/timeline.csv) · [Map data](data/emergency/drought/geography.json)

**Would you send the driver to refill Galel’s water point or deliver seed to Odrena?** By 20 November the same driver can still do either job. Casaro has already missed its collection deadline. Ask the room which earlier choice put Casaro in that position.

This is a fictional three-week exercise in Marindi district. A district team has to sustain domestic water service while growers prepare for the rains. No real household records, field instructions or benefit decisions are involved.

## Five minutes with a programme director

Choose **B, A, B, B, A** (`10110`). At the end change only **Return** to B (`10111`). Keep the same seed stock, weather, households and panel decisions. Read group C in Odrena and groups B, F, G and I in Galel.

| By 22 November 2026 | Refill Galel · 10110 | Deliver seed · 10111 |
| --- | ---: | ---: |
| Household-days with water service | 1,808 | 1,664 |
| Vouchers issued | 46 | 46 |
| Seed packs in hand by local deadline | 24 | 36 |
| Of those, packs with tenant growers | 14 | 14 |
| Vouchers expired without collection | 22 | 10 |
| Unresolved tenant households | 16 | 16 |

All 12 extra packs go to Odrena. All 48 tracked Galel households lose three available days each. That includes 20 households in group I who never sought farm inputs. Casaro’s ten approved growers in A still have expired vouchers. Neither outcome tells us how much water families obtained or whether growers harvested a crop.

## Run a 20-minute tabletop

Give the water operator, growers’ representative, review panel and storekeeper three minutes per round. Keep the final five minutes for comparison. Reveal the next report only after the group commits. The files include every outcome, so keep the ledger for the debrief.

| Date | What changes | Ask the team |
| --- | --- | --- |
| 2 Nov | At Marindi Market Hall (`MK-001`), a gauge report and a water-point check arrive separately. The first list names 32 growers. The store already has 36 packs. | What would make you doubt the list is complete? Spend the reserve on five days of water at Casaro or ten more packs. |
| 9 Nov | A technician finds separate local faults. Galel can gain four days for 48 households. Odrena can gain five for 32. | Which point starts with less service? Compare `10110` with `11110`. Who gains even as total service falls by 32 household-days? |
| 12 Nov | Marindi welfare staff (`SW-001`) refer a second roster. Thirty tenant households were absent from the ownership list. One panel can visit one village. | Hear Casaro or Galel. Explain the decision privately to a grower with no written lease. |
| 16 Nov | Odrena Irrigation Store (`AG-002`) can open locally on the 17th or run a mobile counter in Galel on the 19th. Galel growers report unaffordable transport. | Which approved households cannot collect? Compare `10100` and `10110`. Moving the counter increases total timely collections by two but tenant collections by fourteen. |
| 20 Nov | The driver can arrange three days of water for Galel or complete up to 12 outstanding collections where time remains. | Try the director’s comparison. Identify which cases should stay open after the truck returns. |

**A private challenge.** Read this fictional report from group G. “The land is in someone else’s name. I grew the beans. Can I speak without the owner present?” In the Galel hearing, take the claim privately and issue a paper receipt. An independent field check can support a cultivation finding. Four Galel cases still lack sufficient evidence. Offer a private return appointment and a reasoned response. Record only the case reference and next action on the follow-up sheet. Keep tenancy details off public lists. No hearing changes title or creates a right to cash.

**Test the queue.** Compare `00110` with `10110`. The extra stock costs 200 Casaro household-days and puts ten more packs in tenant hands. Now compare `00100` with `10100`. The same expenditure adds zero timely collections because Galel cannot reach the counter. Ask whether holding some packs for corrections would change the distribution. That alternative allocation rule is outside these 32 runs.

**Close the exercise.** The storekeeper separates never-assigned packs from expired reservations and reconciles returns before any new issue. The panel sets appointments for unheard tenants and evidence checks for heard cases. The water operator asks about missed collections and verifies the next service schedule. At the next seasonal visit, the growers’ representative asks separately about irrigation, sowing, repeat sowing and crop survival. These follow-ups are questions for the team. The model ends on 22 November.

## What the atlas establishes

The [G2 reference](data/atlas.json) preserves 1 January 2026 geography. [C3 place centres](data/reference/climate/places.csv) supply modelled May–October rain for the 1995–2014 comparison period. [G2 utilities](data/reference/current_places.csv) identify each water system. The [service directory](data/reference/climate/service_sites.csv) supplies the three named sites. Their roles in this event are invented.

| Stop | G2 water | Reference rain | Exercise households | Scheduled days before choices, 2–8 / 9–15 / 16–22 Nov | Seed deadline |
| --- | --- | ---: | ---: | --- | --- |
| Marindi · ST-0516 | Piped | 184.128 mm | Briefing only | n/a | n/a |
| Casaro · LC-020207-01 | Local source | 183.333 mm | 40 | 2 / 5 / 5 | 18 Nov |
| Galel · LC-020207-02 | Piped | 175.971 mm | 48 | 5 / 3 / 4 | 21 Nov |
| Odrena · ST-0692 | Piped | 189.362 mm | 32 | 6 / 1 / 6 | 22 Nov |

[Life in Solmara](COUNTRY.md) places the rainy season in November–April. The fictional 98 mm gauge reading covers May–October 2026. A seasonal total cannot establish a dry spell, damaged equipment, a depleted water source or a household’s need. The faults are scripted at local distribution points. No hydraulic model, irrigation supply or vehicle clearance is inferred. See [climate methods and credits](CLIMATE.md#sources-and-reuse).

## How to audit a run

The 120 households are disjoint teaching groups. They have no sampling weights. Every household uses one assigned point. One household-day means that point offered service for that household on one day. Multiply each ledger row’s `days` by its group count. Across all rows, `service_days + gap_days = 2,520`. Days do not measure quantity, safety, queues, affordability or service to individual people.

The exercise creates a district seed panel with separate authority to approve cultivators. It has no connection to Cyclone Recovery Cash. A–C are 32 previously reviewed growers. D–G are 30 additional tenant claims. H–J are 58 households seeking water only. In the visited village the panel approves D or F after verification and requests more evidence from E or G. In the other village both groups await review. The terms `verified` and `pending` in the input describe what would happen **if heard**.

The queue follows file order, first A–C then approved corrections. One voucher reserves one pack. The mobile counter serves Galel alone. The fixed store serves Casaro and Odrena. The driver can complete at most 12 outstanding collections on 20 November, including any with a deadline that day. Unused reservations expire locally and never re-enter this queue. The original list therefore has an advantage even when reviewers bring omitted growers back in.

Read `run` as five text digits, A = 0 and B = 1. Join the ledger to the incident by group `id` and to comparisons by `run`. Each row satisfies `issued = first + retry + expired`. Across groups, `approved + open_tenants = 62`, `approved = issued + unfunded`, `stock = issued + unused` and `issued = timely + expired`. Unfunded approvals and expired vouchers are distinct gaps.

## Evidence behind the choices

- **Southern Madagascar.** [UNICEF, WASH Technical Paper TP/15/2021, p. 15](https://www.unicef.org/madagascar/media/5661/file/Simplified%20Drought%20Monitoring.pdf#page=15) describes a monthly bulletin combining groundwater, precipitation, vegetation and water cost. It records water trucking after marked water-level falls. Ask for the caretaker’s report alongside rainfall. The paper describes practice and does not establish a transferable trigger or days gained.
- **Androy, Madagascar.** [FAO project UNJP/MAG/088/UNJ, March 2017 to September 2018, opening rationale and result 1](https://www.fao.org/uploads/media/Livret_Japon-OK.pdf#page=3) describes repeated sowing depleting seed stocks and irrigation constraints even where water reserves existed. It reports distributing inputs over two cropping seasons. Track collection and ask about irrigation separately. The project account cannot establish the effect of vouchers or set Marindi’s planting dates.
- **Southern Madagascar, early action.** A separate [FAO account of the response to the 2017 warning](https://www.fao.org/newsroom/story/Acting-early-to-ensure-food-security-for-farmers-in-southern-Madagascar/) describes short-cycle seed alongside pumps, storage and micro-irrigation. At the debrief, ask what else an Odrena grower would need after collecting seed. The account describes a combined intervention. It cannot isolate the effect of one pack.
- **Nukulaelae, Tuvalu.** [Tuvalu Red Cross Society’s July 2012 review of the 2011 drought, pp. 2 and 5, and “Fair water distribution”](https://www.preventionweb.net/files/27081_120703trcsdroughtresponsereviewrepo.pdf) distinguishes Red Cross water production from local council allocation by household size and need. Its feedback includes 24 surveyed households on Nukulaelae. Ask who can collect when a point opens. The evaluation concerns an atoll using desalination. Its satisfaction results cannot estimate access in Marindi.
- **Odisha, India.** [Department of Agriculture and Farmers’ Empowerment, BALARAM notification 11207, 16 July 2020, Background, point 9 and Annexure I](https://agri.odisha.gov.in/sites/default/files/2021-05/BALARAM_NOTIFICATION.pdf#page=2) describes barriers facing sharecroppers and field verification for a cultivation certificate. That distinction motivates the second roster. The notification sets out a credit programme. It supplies no drought exclusion rate and no evaluation of hearings.

Run the model checks from the atlas root with `mise exec -- uv run --no-project python -B tests/emergency_drought.py`. See [the emergency guide](EMERGENCY.md) for rebuilding the portable exercise and exports.
