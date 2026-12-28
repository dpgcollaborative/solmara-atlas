# Can the household afford to get home?

[Open the Pyr comparison](emergency/index.html#ash/costs) · [All 3,200 comparisons](data/emergency/affordability.csv) · [Inputs and cash events](data/emergency/affordability.json) · [How the routes work](EMERGENCY-ACCESS.md)

Choose **Affordability** in any emergency. Select a route card, then a form of support and a budget. You can click a row in either table. The first table holds the budget fixed and changes the support. The second holds the support fixed and changes the budget. Open **Follow the cash payments** to see the first payment the traveller cannot cover.

Each example asks two different questions.

1. **Is there enough cash to make the payments in order?** A refund paid at home cannot finance the outward ticket. A shortfall shows the extra cash needed to complete the proposed journey.
2. **Can the household finish the month without a deficit?** Include lost pay as well as net expenses. A family might have money for the fare today and still fall short on regular bills.

**Fits both** means the example passes these two arithmetic tests. Travel, help, accommodation, the service and eligibility remain unconfirmed. The examples apply illustrative January budget assumptions to fictional trips at different times of year. They cannot estimate how many residents can afford a journey.

## Start with the ferry

[Volcanic ash · Pyr Village to the bank](emergency/index.html#ash/costs)

Choose **Walking**, **05:30**, **One person**, **Limited cash** and **Resume sailings**. Give the room XSL 150 in available cash. Ask which of two equally valuable fare subsidies would let the traveller go. Both cover XSL 360 in return fares for the main passenger.

| Support | Cash needed | Cash missing | Total with lost pay | Projected month-end |
| --- | ---: | ---: | ---: | ---: |
| None | 440 | 290 | 740 | 360 |
| Fare voucher | 80 | 0 | 380 | 720 |
| Refund at home | 440 | 290 | 380 | 720 |

The first payment without a voucher is XSL 180 at the Pyr jetty at 07:26. Only 150 is available. The projected month-end balance assumes a way to cover the shortfall. The trip includes lunch and dinner. The clock displays 18:00 for arrival home, about 49 seconds after the dinner charge.

- Choose **With companion** and **Fare voucher**. The ticket for the second person, meals for both and replacement care bring the required cash to 580. The household is 430 short during travel and 80 short for the month. These are two views of the same trip. Do not add the shortfalls.
- Return to **One person** and leave at **10:00**. The bank has closed before arrival. An overnight stay with a later session raises the voucher case to 410 in cash. Ask who could confirm that a room and service are available.
- Choose **Ferry suspended**. There is no costed round trip. The exercise’s limited cargo and passenger permissions do not restore the regular timetable.

The selected door is an example from the [service access exercise](emergency/index.html#ash/access). No withdrawal, pension, emergency payment or household membership follows from this journey. The [K1 collection story](data/journey-costs/index.html#halvi) uses a different door and its own January ledger.

## Three more demonstrations

### [Cyclone · Does a free room solve the problem?](emergency/index.html#cyclone/costs)

**Historical price comparison.** Four wheelchair journeys from Fioreta cannot be completed under the [local walking review](data/baseline-options/index.html#walk). Two walks after the crossing reopens require a different approach. For these six cases, the original K1 prices illustrate budget arithmetic only. No price has been assigned to a revised itinerary.

With the crossing cleared, the 12:45 departure from Fioreta reaches Eastmere Health Centre after closing. A session the next morning and a return require 380 in cash and two lost shifts. The limited-cash budget is 230 short. A free room cuts cash needed to 130 and leaves 370 at month-end. Change departure to 11:00. The same 130 now covers a same-day trip without the room subsidy. One fewer lost shift leaves 670.

Compare the reference storm too. Arrival at 15:40 is before closing but leaves too little time for the assumed 30-minute visit. Ask the group whether the clinic could change its session before assuming a family can stay overnight. The story’s generator decision affects appointment slots independently.

### [Drought · What does walking cost?](emergency/index.html#drought/costs)

From Galel, use **07:00**, **Small cash reserve** and **Restore the ride**. The two bus fares require 32. With only 20 on hand, the gap is 12. A voucher removes it. Reimbursement after returning home does not. Under **No ride** the walk has no ticket charge but still costs a 300 shift. Compare **Paid leave**. The route restriction stays in force.

Try **Wheelchair** and **Improve local paths**. The market approach changes, but the origin still requires help. A solo price excludes a helper. Paying a companion does not confirm that a particular transfer can be made. A 15:00 start can require an overnight stay even when a bus runs. An opening the next day does not guarantee a repeat briefing. This example uses a hypothetical meeting at the market, separate from the seed pickup in Odrena or Galel. The [K1 Galel example](data/journey-costs/index.html#galel) lets you edit the prices and departure independently.

### [Landslide · Where does the price stop?](emergency/index.html#slope/costs)

Select **Walking**, a **10-hour** regional walking limit and **Reopen the trail**. The school hall entrance can be reached in the route model. The gross outward fare is 10. K1 has no confirmed activation or session at that door, so it cannot price a complete visit. The original shelter decision remains in the five-round exercise.

Use **Test a reopened trail to the harbour stop**. This selects a *different destination* at Carrowen Harbour, removes the last leg to the school and assumes a 30-minute stop. It also selects the walking profile and the extended limit. It tests logistics only. A later return requires one night, 380 in cash and 600 of lost pay. A fare voucher saves 10. A free room saves 250. Reapply the eight-hour limit or close the trail and the itinerary disappears. No walking duration is a safety recommendation.

## What the budgets assume

All amounts are whole stelo (XSL). Opening funds of 600 include the available cash. Each budget has 6,500 of planned income. This journey is additional to regular spending.

| Illustrative budget | Cash available | Regular spending | Funds after regular bills |
| --- | ---: | ---: | ---: |
| Small cash reserve | 20 | 6,000 | 1,100 |
| Limited cash | 150 | 6,000 | 1,100 |
| Higher bills | 600 | 6,740 | 360 |
| K1 example | 600 | 6,000 | 1,100 |

The final row uses the [K1 comparison budget](JOURNEY-COSTS.md). The others are authored sensitivity tests. No budget belongs to a named household, incident group or person at a mapped door. Income does not become spendable during the trip. No loan, transfer, bank collection or automatic support is assumed.

- The main traveller risks 300 per missed shift. Any overlap with weekday work from 08:00 to 16:00 costs one shift. Paid leave protects that traveller only.
- The companion option assumes a second full fare and a separate 300 shift loss. Another person provides replacement care at 60 per calendar day. This deliberately tests the combined burden. It does not set a price for unpaid care.
- Meals cost 40 per traveller at noon and 18:00 while away. A shared room costs 250 per night. A free room covers lodging only. The clinic visit costs 50. Other visits have no fee. Fare vouchers and refunds cover one passenger. There is no estimate of total programme costs.
- The [K1 rules and sources](JOURNEY-COST-SOURCES.md) explain the country examples behind the questions. Prices, timing, work patterns, cash availability and the support offers here are assumptions.

## Reuse and verification

The [catalogue](data/emergency/catalog.json) points to the comparison CSV and the detailed JSON. There are **64 original service queries** and **16 separate Orvan stop queries**. Each has two travelling parties, five support options and four budgets. These 3,200 comparisons are repeated tests of the same small set of paths.

- Join on `exercise, target, stage, profile, variant`. Only `target=service` matches the [original access table](data/emergency/access.csv) directly. Within the JSON, select `cases[exercise]["target/stage/profile/variant"]`. The CSV adds `party, policy, budget` to the unique key.
- `access` describes the outward route. `status` comes from K1. It waits for a full session and searches up to three nights at the destination, resuming at 05:00. The R1 view tests a same-day return 30 minutes after arrival, including arrivals outside hours. Both views use the same outward journey. K1 uses an earliest-arrival route and does not optimize fares.
- Of the original 64 queries, 22 have a complete itinerary, 40 have no outward itinerary and two reach a hall with unknown activation. Two additional stop tests complete. A blank cost is unknown. Zero is a calculated amount. `local_help` on complete trips indicates an explicit local assistance requirement in either direction. A false value cannot certify regional transfers.
- `outward` in the CSV and the browser export is the gross one-way fare for the travelling party. The shared JSON trip stores the single-person fare before the party choice. `net` is household spending after relief. `total` adds lost earnings. `need` is the peak cumulative cash spent. `gap` is the unpaid part of that peak. `balance` is opening funds plus income minus regular spending and total trip cost. The `test` values are `fits`, `cash`, `month`, `both` or `unpriced`.
- In each plan, `events[].at` counts seconds from departure-day midnight. Positive amounts are charges and negative amounts are credits. Keep their order. Each traveller’s fare is due on reaching the boarding point. Use exact seconds for meals and session boundaries.
- **Save comparison** includes the selected K1 `input` and `result`, the alternative policies under the same budget, and the parent digests. Pass just `input` to the [K1 runner](JOURNEY-COSTS.md#reuse-the-calculation) to reproduce a case. The CSV and JSON can be reused offline without Node.

From the atlas root, verify the pinned inputs, cost ledger and page with

```sh
mise exec -- uv run --no-project python -B scripts/emergency_cost.py --check
mise exec -- uv run --no-project python -B scripts/emergency_build.py --check
mise exec -- uv run --no-project python -B -m unittest tests/emergency*.py
SOLMARA_ACCESS_LINKS=1 mise exec -- node tests/emergency.mjs
```

The first command needs the installed K1 package. It verifies the package files and the R1 parent, checks the original outward journeys, then uses the K1 ledger for every price comparison. Omit `--check` on the first two commands in order to regenerate the snapshot, table and page. The page builder uses the saved snapshots and G2. The [browser check](EMERGENCY.md#rebuild-and-verify) includes the K1 companion and tests downloaded inputs against its runner.
