# What Solmara needs next

**Test what happens at the counter, then follow a household across seasons.** [Work and trade](data/infrastructure/Infrastructure.html) now places the wider service network as a scenario. A rainy morning with more than enough cash at some tills can still end with a long queue elsewhere. The next question is who can complete a transaction on a particular day and what a second trip costs them. A short panel of households followed month by month would make the consequences visible.

Use [G2](REFERENCE.md) for geography and [P2](RECONCILED.md) for people, registration and the health network on 1 January 2026. Preserve the country, four provinces, 12 districts, 66 communes and 415 settlement keys across studies. Each study should state the reference edition, the date and which records are authored, calculated, assumed or unknown.

## Where the model has evidence

| Question | What can answer it today | What is still unknown |
| --- | --- | --- |
| Who lives there? | A4 has 313,233 usual households at 251,817 occupied entrances. P2 preserves 1,318,200 people, including 24 named residents. | Most ages are simulated. Kinship, disability, care, individual incomes and migration histories are largely absent. |
| Can someone get there? | [M2](MOBILITY-NATIONAL.md) tests local walking profiles at 415 settlements. [J2](SERVICE-JOURNEYS-RECONCILED.md) includes all 102 health centres. [R1](REGIONAL-ACCESS.md) tests the return timetable at 14 named doors. | An estimate to a stop leaves the walk to an unlinked door unresolved. |
| Is the service available? | The [current directory](INVENTORY-RECONCILED.md) identifies 283 permanent health and registration sites. Of these, 26 have linked entrances. | The other 257 have no mapped door. Eleven of 22 permanent counters have no recorded hours, and the other 11 have example schedules only. |
| What keeps the household going? | The [eight role-plays](INFRASTRUCTURE-DEMOS.md) combine nine budgets, four businesses and cases of lost work, delayed payment and food kept at home. The [setting review](INFRASTRUCTURE-SETTING.md) checks the original zones against terrain and markets. | No national counts by occupation, industry, farm area or informal work exist. The 844 mapped fields are confined to Marindi district. |
| Can the household finish the process? | The [casebook](POPULATION-EVENTS.md) separates 48 dated events, including applications, decisions, payments and expiry. | The 11 staff examples cover a few workplaces. No population-wide evidence shows time to decision, repeated visits, appeal rates or error rates. |
| What if a system fails? | [G2 studies](SIMULATIONS.md) cover rain, roads, hospitals, radio and water. [C3](CLIMATE.md) includes coastal and weather tests. | A weather screen alone cannot establish damage, displacement, eligibility, restoration time or continuity at a particular counter. |

## Recommended order

### 1. Model the working day at a few counters

Start in **Carrowen, Salvet and Ketterin** with [permanent counter access](COUNTERS-RECONCILED.md). Together they test islands, scheduled visits and a district without a permanent civil office. Compare this with Navaro where several counters serve the city. Record real opening assumptions for this exercise before calculating how many families could be served.

Use current IDs in the combined directory. The [crosswalk](data/reconciled/directory/i1_crosswalk.csv) reconciles earlier I1 slots to the register at district level. A paired slot has no claim to the same staff or building. Check a candidate with the fictional operator before allocating a door. Record active dates, dated opening exceptions, staff shifts by role, shared staff moving between counters, appointment limits, referral office and a fallback for power or connectivity failure. Track cash deliveries, withdrawals and closing cash separately. A visiting team needs a base and a schedule. Its visits do not create a permanent office. This builds on the [WHO approach to health facility master lists](https://www.who.int/news-room/questions-and-answers/item/global-health-facilities-database) and extends it for the exercise.

**Acceptance test.** Close one counter and cancel one sailing. Every affected case must either have a feasible alternative with enough staff time or remain visibly waiting. No site should serve more people than it has slots. Keep an unlocated offering visible in the inventory and out of door-level routing.

### 2. Follow an income season

Select households in Osnor, Eastmere, Varen, Marindi, Carrowen Harbour, a second inland fishing zone and a foot-access upland settlement. Include a landless worker and a household that sells some of its catch and keeps the rest. Preserve the nine worked January budgets as controls. For every month, record days offered and worked, unpaid family work, own-use output, market prices, buyer payment dates, input costs, stock on hand, loan principal and care responsibilities. Keep work location, home address and household membership distinct.

For agriculture, add a holding register before assigning national production. Link plots and area to a holder and crop season. Record tenure, water source, constraints, harvest, losses, use at home and sale location. Begin with a field outside Marindi to test the missing coverage. A named landing site, season and first-sale point serve a similar purpose for fishing. A local packing shift may still depend on a harvest several settlements away.

**Acceptance test.** Move a buyer payment over month end without changing the harvest. Two households can have the same annual production and face different shortfalls. Removing a shift must affect wages once. Selling household food must reduce the amount left for meals. Where an activity is only a possibility, leave the number of workers unknown.

### 3. Make changing records part of ordinary life

Use [Nela, Halvi and Orra](journeys/index.html) and the [dated case examples](data/reconciled/population/events/timeline.csv) to develop a year of births, moves, deaths and changes of household. Keep separate dates for the event, notification, registration, effective change and later correction. Add agency knowledge as of each date. Give one unnumbered settlement a landmark and local directions, a second a street with an unknown number and a third a valid number omitted on a form. Test a late registration without backdating what another agency could know.

In P2, **550,572 people** live at homes for which a number does not apply. Another **21,193** live where it is unknown. A countrywide form requiring a street and house number would need another route for these cases. A credible demonstration should support local description, verification and correction without assigning a made-up number. Keep the existing numbered-house case as a control.

**Acceptance test.** Replaying 16 March must show the hospital notification for Nela without a civil registration. On 17 March the register has a new entry. On 24 March child support is still pending. Replaying a move must not double-count the old and new home.

### 4. Price a journey and measure the service outcome

Use the [regional timetable](data/regional-access/index.html) and [journey costs](data/journey-costs/index.html#retry) as a starting point. Link fares, lost work time and service queues to completed transactions. Begin with the Pyr ferry, the clinic on Arnyr’s ridge, the market in Marindi and the referral hospital in Navaro. Record the trip out, wait, service, return, time off work, childcare and repeat visits separately. In the payment exercise, separate treasury authorisation, credit to the account, cash withdrawal and failed collection.

The [nine household budgets](HOUSEHOLD-ECONOMY.md) are worked examples. They cannot establish a national income distribution. Before simulating targeting, construct independent income, consumption, seasonality and price controls with documented joint distributions and validate them by geography. The [World Bank delivery systems sourcebook](https://www.worldbank.org/en/topic/socialprotectionandjobs/publication/sourcebook-on-the-foundations-of-social-protection-delivery-systems) is useful for tracking where people leave a process.

**Acceptance test.** Two households making the same outbound trip can face different costs and completion dates. Explain the difference in terms of actual events. Reconcile amounts due, paid, collected, outstanding and reversed without counting a withdrawal as new income.

### 5. Exercise a shock against a stable baseline

Start with [The last truck to Olvessa](emergency/index.html), the [Eastmere cyclone exercise](EMERGENCY.md). Its [32 runs](data/emergency/comparisons.csv) use the same incident and 285 exercise households. Compare runs `11111` and `11110`. Both send 153 payments. Sending the truck to restock shops raises households able to spend locally by day 21 from 82 to 153. Using it for shelter delivers 40 roof kits instead. The scenario cannot tell a decision maker which need matters more.

[Drought](emergency/index.html#drought), [ash](emergency/index.html#ash) and [slope failure](emergency/index.html#slope) provide three other exercises. The [64 journey comparisons](EMERGENCY-ACCESS.md) connect service doors to the regional timetable. Within each incident, reuse the same clock, declarations, affected areas and recovery stages to compare reopening a route, moving intake and supplying water. Preserve a no-extra-intervention comparison. Keep people staying elsewhere separate from their usual residence. A shelter door and a school door can be on the same roof.

[Fiji’s post-Winston evaluation](https://documents1.worldbank.org/curated/en/213691549909250766/pdf/Fiji-Fiji-Post-Cyclone-Winston-Emergency-DPO.pdf#page=5) motivates testing how quickly existing payment channels reach enrolled households. Also count those absent from an existing register. The Solmara recovery budget is an authored exercise of 15,000 households at XSL 6,000 per event. Being inside a coastal or storm polygon does not meet the programme conditions by itself.

**Acceptance test.** Count unique households reached, unresolved and awaiting review, by commune and day. Track service interruption and restoration. Reconcile the spending envelope. Verify exactly which differences come from the intervention.

## What could change the order?

A demonstration focused on a large urban payment run should start with the busiest districts and provider limits. A disaster exercise needs a common incident and a small set of working facilities immediately. It can proceed alongside the operating calendar. Broadly adding more building or terrain detail would be my first choice only where a documented geometry problem changes an outcome.

For example, the Marindi 3D study flagged 18 approach walks near two bridges. Thirteen meet Island Road on the banks, beyond the assumed channel section but within the wider channel drawn in the scene. The remaining five join directly at crossing nodes. The road graph connects. Safe sideways entry onto a deck is unverified. Keep the street location available and withhold a claim of independent passage. Any permanent change must update the full entrance walks, the weighted paths and the 3D scene together.

## Keep the studies comparable

- Start from the [selected geography](data/atlas.json). A new experiment records its parent manifest and stays separate from the reference. Sign off on changes to an identifier or route before regenerating dependent studies.
- Use one place code at a time and sum disjoint records. The same 1,318,200 people appear at different resolutions. Never add a weighted sample to the full register, an alternative population to P2 or a mobile stop to the permanent office count.
- Public maps should use the least detailed geography needed. Keep aggregate counts separate from an exercise’s individual records. This follows the [UN Global Statistical Geospatial Framework](https://ggim.un.org/documents/GSGF_v2%20GGIM.pdf#page=27) approach of geocoded records, common reporting areas and interoperable outputs.
- Make the result easy to challenge. Change a capacity, a route, an age assumption or a review delay while holding other inputs fixed. Explain where the preferred intervention changes and what additional evidence would settle it.
