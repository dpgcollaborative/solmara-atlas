# Emergency exercises in Solmara

[Open all four exercises](emergency/index.html) · [Data catalogue](data/emergency/catalog.json) · [Evidence by decision](data/emergency/evidence.csv)

Choose **[Affordability](emergency/index.html#ash/costs)** to see who can pay before leaving and who faces a deficit at month-end. Try a voucher, refund, free room or paid leave against the same trip. See [four cost demonstrations](EMERGENCY-COSTS.md) and [the comparison table](data/emergency/affordability.csv).

Choose **[Service access](emergency/index.html#cyclone/access)** to test a trip in each emergency. Compare a disruption, local path improvements and a regional response. Change the travel profile and timing, then check arrival, return and the decision that affects the service. Switching between the two views keeps your choices. See the [four demonstrations](EMERGENCY-ACCESS.md) and [64 journey comparisons](data/emergency/access.csv).

Use the four incident buttons to switch exercises. Switching starts a fresh run. Download the comparison first if you need to keep a result. The same file works offline, including the maps, assumptions and source notes. Only opening external reports needs internet.

## Choose a demonstration

Play the first code, then use **Compare with**. Each digit stands for one choice, A = 0 and B = 1. Each pair below changes one decision. Ask participants to predict who gains or loses before they see the result.

| Open the exercise | Try these two runs | What the comparison reveals | Facilitator notes |
| --- | --- | --- | --- |
| [Cyclone in Eastmere](emergency/index.html#cyclone) | `11111` vs `11110` | With 153 payments in both, restocking gives 71 more households a chance to buy locally. Forty roof kits wait. | [Cash and continuity](#the-last-truck-to-olvessa) |
| [Drought in Marindi](emergency/index.html#drought) | `10110` vs `10111` | Twelve more households collect seed before the deadline. The 48 households in Galel lose three water service days each. | [Water and tenant growers](EMERGENCY-DROUGHT.md) |
| [Volcanic ash at Pyr](emergency/index.html#ash) | `01100` vs `01000` | Both boats carry 58 people. Transfer equipment reduces the assisted pairs left waiting from 13 to five. The relief point misses one daily issue. | [Ferry lists and stock](EMERGENCY-ASH.md) |
| [Ground movement above Orvan](emergency/index.html#slope) | `00001` vs `00011` | At the same XSL 36,000 commitment, leases cover 120 more household-nights. Repairs let six more households return by night 90. | [Displacement and housing](EMERGENCY-SLOPE.md) |

These are teaching examples, all on the same January 2026 geography. Each incident starts afresh. Do not combine their populations or interpret a change between runs as a measured programme effect.

## Build another demo from the files

1. Pick an exercise key in the [catalogue](data/emergency/catalog.json). Resolve its file paths relative to the catalogue. Keep the exercise key in every join. Group A in one exercise is unrelated to group A in another.
2. Read the incident’s `rounds` in order. Reveal the report and choices for the current round only. In `timeline.csv`, filter by the five-character `run` and one-based `round`. Show the `update` at `reveal`, after the choice. Runs with the same choices so far give the same update. Only the facilitator should see the whole timeline and the conditionally known facts in `batches`.
3. Join the ledger by `run` and group `id`. Read group size and the meaning of the count from `batches[].count` and `unit`. In Pyr the unit is a traveller, including companions. In Orvan the two garden-only households contribute no shelter nights. The XSL amounts in the cyclone and housing exercises have different meanings.
4. Join `home` and `at` independently to the exercise’s `geography.json` through `places[].id`. The latter is the initial contact or waiting place. Reuse the GeoJSON in `map` for context. Check the service IDs before assigning a role. G2 does not certify capacity, safety or eligibility.
5. Compare the selected `comparisons.csv` rows. Check the guide for denominators, overlapping outcomes and unresolved cases. Use [the evidence index](data/emergency/evidence.csv) to select real reports by exercise and round. A report can inform several rounds. The guides explain the limits of each comparison.

For example, to demonstrate how a booking list changes, take **Pyr**, group F and run `01100`. Show the day 2 report before the host visit. Compare the [timeline](data/emergency/ash/timeline.csv) update with the [boarding ledger](data/emergency/ash/ledger.csv) at the debrief. Ask why four people can cross even though their original booking count was zero. Keep the traveller list distinct from the island stock count.

## The last truck to Olvessa

[Play the exercise](emergency/index.html) · [Read the incident](data/emergency/incident.json) · [Compare 32 runs](data/emergency/comparisons.csv) · [Trace household groups](data/emergency/ledger.csv) · [Inspect the map data](data/emergency/geography.json)

**Can a family spend a transfer if the shop is empty?** In February 2026 a fictional cyclone hits the Eastmere district of Solmara. You have one truck, a generator, two queues of appeals and one payment batch. Decide what to do as reports arrive. The exercise ends three weeks after landfall.

Nothing connects to a registry or initiates a payment. Use the supplied fictional groups. No personal data is needed.

## Five minutes with a decision maker

1. Choose **B** in all five rounds. In the first round, select Fioreta on the map. After landfall, check its hospital trip again. Ask what the missing route tells you about a damaged roof.
2. At the debrief, keep **Switch only · Recovery**. The first four decisions, the storm and the cases are identical. Read across the two columns before comparing the totals.
3. Open **Trace the household groups**. Find group I in Olvessa. All 26 receive food. None receives cash. Ask who should follow up when the registry has no entry.
4. Save the comparison as JSON or print the results. Agree one operational question to investigate before designing a programme.

| Exercise result | Restock shops · 11111 | Deliver roof kits · 11110 |
| --- | ---: | ---: |
| Payments sent · XSL 918,000 | 153 | 153 |
| Households confirming receipt by day 7 | 79 | 79 |
| Households able to buy locally by day 7 | 64 | 64 |
| Households able to buy locally by day 21 | 153 | 82 |
| Households receiving roof kits | 0 | 40 |
| Households receiving neither a food pack nor usable cash by day 21 | 106 | 143 |

Restocking adds **71** households with a possible local purchase. That includes 34 in Olvessa who already received food, so only 37 more households have either form of support. The alternative puts kits in 40 households' hands. A purchase, a completed repair and any welfare effect remain unobserved. The exercise supplies no common value for them.

## Run a 25-minute tabletop

Give the facilitator the incident file. Show participants only the current screen. All outcomes are embedded in the offline file, so the reveal depends on facilitation. Choose someone to speak for families staying with relatives. Assign stores, clinic, commune, Social Protection and Finance roles. One person can cover several roles. Allow three minutes per decision and ten minutes to compare.

| Clock | Read or reveal | Ask for a decision and a reason |
| --- | --- | --- |
| 36 hours before | At Eastmere Emergency Supply Store (EM-001), one load of 60 packs can move. The map shows a reference storm. | Stage supplies in Olvessa or hold them in town. Who can collect without a phone? |
| Day 1 | The National Disaster Management Office declares Eastmere commune affected. Two field teams fall silent. Eastmere Health Centre (HF-005) competes for generator time. | Preserve routine appointments or support radio coordination. Name the missing reports. Leave their counts unknown. |
| Day 3 | Olvessa commune joins the declaration. Families from Galora and Fioreta have moved to hosts in Eastmere. The town desk has 34 appeals. Reveal village counts only if the returns arrived. | Choose one hearing location. Explain how a family can challenge an error privately and receive an answer during an outage. |
| Day 7 | Social Protection has decided the available cases it can settle. Finance can release one batch. Only Eastmere and Merel have stocked shops. | Compare the Solmara National Bank counter (BK-003) with wallet credits. Who cannot use the chosen channel? |
| Day 21 | Household follow-up confirms earlier payments. A separate assessment finds 140 roof-kit needs. Local teams report a checked route for one load. | Restock two markets or deliver kits. Now withdraw the Fioreta carriers and read the last row. Who still has the goods? |

**Appeal drill.** Read this fictional report aloud on day 3. “We came from Fioreta. My sister put us up in Eastmere. The letter lists her house. Do we have to go home to challenge it?” Use group D. Keep the claim tied to the home commune and record the current contact point separately. The team can acknowledge a challenge privately on paper. Use radio only to arrange a sealed handover. Record an unresolved case for the next hearing, give a return appointment and provide the reason for the decision privately. A host and a guest are separate households. A repeated report about D adds no new household.

**Closeout.** For each gap, ask who owns the next step, what evidence they need and how the household will hear back. The commune can refer a missing registration for intake. Social Protection owns benefit review. Finance reconciles the authorised batch with the provider before any retry. The logistics team accounts for stock at the roadhead. No further payment or repair is simulated.

### Pick the comparison for the room

Run codes are five characters in screen order. A is `0` and B is `1`. The selector offers all other runs. Change one decision to isolate its consequence. A comparison that changes several decisions shows the combined result.

| Audience | Hold everything else fixed | What to look for |
| --- | --- | --- |
| Disaster office and local government | `00000` → `10000` | Both distribute 60 packs. Staging moves them to a stop without a mapped hospital trip, including 26 households outside the registry. The 70 payments stay fixed. |
| Clinic and communications team | `00100` → `01100` | Powering the radio room brings 64 files forward from day 10 to day 3. It costs 24 routine slots. Neither slots nor trips measure treatment. |
| Registry and case workers | `01000` → `01100` | A town hearing corrects 26 hosted households' files. A village hearing corrects 21 other files. Which cases remain open and why? |
| Payments team | `00000` → `00010` | The counter reaches 70 households, wallets reach 132. Inspect B and D for the consequences of having no wallet. Distinguish approval, sending, confirmation and possible use. |
| Funders and recovery planners | `11110` → `11111` | Test the trade between repairs and commercial access. A shop restock may help unpaid families too. That benefit is outside this calculation. |

## What is known and what was invented

**Country rules.** In [Life in Solmara](COUNTRY.md), Cyclone Recovery Cash requires registry membership and residence in a declared commune. These are necessary conditions. The Ministry of Social Protection makes a separate decision and the Ministry of Finance authorises payments. The severe-event planning envelope is 15,000 households × XSL 6,000, or XSL 90 million. The replay starts with zero earlier commitments. No selection can exceed the remaining envelope. No route, shelter, address, phone signal or damage report creates an entitlement.

**Reference geography.** [The shared pointer](data/atlas.json) selects [2026.8-G2](REFERENCE.md), dated 1 January 2026, with A4, H3, C3 and S1. The six stops represent 88,950 residents in 22,728 households. Seven other places in those two communes are outside the exercise. The [G2 national GeoPackage](data/reference/solmara.gpkg) supplies commune polygons, stop points, network links and service locations. Lines show the baseline network. They carry no operational clearance.

**Hazard and access.** Compare [C3 hospital trips](data/reference/climate/storms/hospital.csv) for `combined` and `combined_p14`. Both pause ferries and apply the same crossing inspection rule. The latter adds 14% to the storm rainfall. The map uses [local rain](data/reference/climate/storms/places.csv) from `cyclone_p14`. Five stops representing 9,750 residents in 2,420 households lose a mapped trip to Mero Quay District Hospital (HF-003). Eastmere retains its roughly 162-minute trip. These are alternative model runs, shown in sequence for the exercise. They omit the journey to the stop and any queue. The atlas supplies no event probability, observed damage or actual outage. See [climate methods](CLIMATE.md).

**Incident assumptions.** The 285 households in groups A to P are a deliberately selected teaching example. They are disjoint, have no individual identifiers and carry no sampling weights. They cannot estimate district needs. The forecast, damage checks, registrations, decisions, closures, hosting, crews, timing, stock and limits are scripted. No population extension is required. All runs use the same groups and fixed queue order. The order can disadvantage late arrivals. For example, the first two town groups take all 60 food packs before families staying with hosts reach the queue.

**Physical access.** G2 shows a 250 m approach to the depot, a 35 m trail in Galora and a 2.67 km trail at Fioreta without rainy vehicle access. Crews carry goods at these points. The kit run assumes separate clearance and enough local carriers for 28 kits in Galora and 12 in Fioreta. If the Fioreta transfer fails, 28 arrive and 12 stay at the roadhead. The replay makes no vehicle routing or load safety claim.

## Lessons behind the decisions

These sources shape the questions. Their rates, amounts and causal effects are not used to generate Solmara outcomes.

| Experience | Evidence and limit | Design choice |
| --- | --- | --- |
| Fiji after Winston | The [World Bank evaluation, pp. 42–43, figure 8](https://documents1.worldbank.org/curated/en/143591490296944528/pdf/113710-NWP-PUBLIC-P159592-1701.pdf#page=43) reports that surveyed Poverty Benefit Scheme recipients experienced a sharp decline in access to local goods and services before recovery. Electronic receipt and withdrawal were separate observations. | Stage food early. Separate payment from confirmation and the opportunity to spend. |
| Vanuatu after Pam | The [government lessons workshop, Assessment Tools](https://ndmo.gov.vu/resources/downloads/1-about-ndmo/40-lessons-learned-reports?download=122%3Atc-pam-lesson-learned-report-2016#page=42) describes reliance on radio, delays and missed feedback. It does not specify the time a generator could save here. | A missing report stays unknown. Radio can arrange secure physical delivery. |
| Vanuatu after Pam | [Shelter Cluster and REACH, figure 4](https://sheltercluster.s3.eu-central-1.amazonaws.com/public/docs/reach_vut_report_cyclone_pam_shelter_response_monitoring_september2015.pdf#page=15) recorded more surveyed households hosting relatives or friends. The [Australian response evaluation, accountability section](https://www.dfat.gov.au/sites/default/files/cyclone-pam-evaluation.pdf#page=73) records concerns about complaints and whose voices were heard in particular communities. | Take private appeals outside public lists. Separate home, host and delivery location. |
| Mauritius after Belal | The [7 May 2024 National Assembly record, pp. 50–51](https://mauritiusassembly.govmu.org/mauritiusassembly/wp-content/uploads/2024/05/Debate-No-05-of-2024-UNREVISED-Tuesday-07-May-2024.pdf#page=50) describes distinct shelter, damage and power-cut assistance alongside food packs. It reports government action without evaluating effectiveness. | Give each channel its own evidence. A food pack neither proves nor disqualifies a cash claim. |
| Réunion after Garance | The [prefecture’s 3 March 2025 situation report](https://www.reunion.gouv.fr/Actualites/Cyclone-Garance/Phase-de-sauvegarde-point-de-situation-a-19h-3-mars) describes generator deployment for water supply and temporary distribution while networks recovered. This is a point-in-time account. | Ask which service receives scarce backup power. Keep connectivity and service restoration on separate clocks. |

## Reuse the data

- [Incident](data/emergency/incident.json) contains the five timed reports, choices and groups. Join `home` and `at` separately to [geography](data/emergency/geography.json) `places[].id`. `map` is a GeoJSON FeatureCollection in longitude and latitude. A null `storm_minutes` means no mapped trip. `approaches` keys link selected stops to road or trail IDs.
- [Comparisons](data/emergency/comparisons.csv) contains one row per run. Read `run` as text so leading zeroes survive. [Ledger](data/emergency/ledger.csv) has one row per `(run, id)`. Join `id` to `batches[].id`. The browser download includes both selected runs, their ledgers and the inputs.
- `review` records a scripted outcome conditional on review. `approved` is an explicit decision. `corrected` confirms existing registration and home after a hearing. `upheld` keeps a refusal in place. `pending` lacks evidence. `absent` lacks registration. The ledger records the day 7 decision. `late` files arrive on day 10 and wait for another cycle.
- `heard` counts households with files by day 3. The separate `appeal_heard` flag records a hearing. At closeout `approved + outstanding + no_registry + declined = households`. Open appeals are a subset of outstanding cases. `approved = sent + waiting`. XSL covers only the transfer principal. There is no assumption of equal total cost across choices.
- `ready` wallets confirm by day 7, `offline` wallets by day 21, and `none` needs another channel. Counter collection confirms receipt immediately. `usable_week` and `usable` also require a stocked shop at the current location accepting that channel on day 7 or 21. Affordability, prices and individual mobility remain unknown.
- The same within-group queue serves food and payments. `neither` is the group size minus the larger of packs and usable transfers. In this example every overlap has one channel covering the whole group. Do not apply that shortcut to unrelated lists. `roof_need` counts households assessed for a kit. Kits can overlap any outcome.

### Rebuild and verify

Run from the atlas root with Python 3.10 or later. The builder checks the G2 manifest against the pinned digest and reads the GeoPackage in read-only mode. Omit `--check` to regenerate the page, catalogue, evidence index and per-exercise exports after editing a model, incident or template.

```sh
mise exec -- uv run --no-project python -B scripts/emergency_build.py --check
mise exec -- uv run --no-project python -B -m unittest tests/emergency*.py
mise exec -- node tests/emergency.mjs
```

The browser test uses Playwright and Chromium. Set `SOLMARA_PLAYWRIGHT` to an installed Playwright module if needed. Set `SOLMARA_BROWSER_CHANNEL` to `chrome` for installed Chrome. To test a relocated copy, append its HTML path.

[Solmara licence](LICENSE) · [Azgaar notice](licenses/Azgaar-MIT.txt) · [Map provenance](PROVENANCE.md) · [Climate credits](CLIMATE.md#sources-and-reuse)
