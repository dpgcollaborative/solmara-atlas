# The price of getting home

Open [Journey costs](data/journey-costs/index.html#halvi) in a modern browser. The fictional 2026.8-K1 exercise works offline. Start with Halvi on Pyr. Try a second collection, a companion and the dry crossing. Select **415 places** for the same clinic exercise across Solmara. Choose a row to inspect its timetable or change the costs. **All legs** shows waits. Save a calculation as JSON to keep the exact inputs.

## Can Halvi pay before she gets paid?

Halvi starts January with 600 stelo (XSL). Her household expects 1,600 in pension payments and 1,800 from family. Her 3,220 of planned spending already includes 360 in ferry tickets. The rainy Tuesday journey starts at her own front door, D-0739-16230. She reaches the bank at 13:16. A 30-minute visit leaves too little time for check-in. She stays with the Rasks and reaches home on Wednesday at 11:58. In dry conditions she reaches the bank at 12:39 and gets home at 17:57 on Tuesday.

| Bank exercise | Cash needed at start | Tickets | January closing funds |
|---|---:|---:|---:|
| [Collect both](data/journey-costs/index.html#halvi) | 180 | 360 | 780 |
| [Try again a week later](data/journey-costs/index.html#retry) | 540 | 720 | 420 |
| [Only the pension arrives](data/journey-costs/index.html#pension) | 180 | 360 | −1,020 |
| [No sailings all month](data/journey-costs/index.html#closed) | No travel | No purchase | −2,260 |

The first row assumes both payments become spendable at the end of the visit. She needs 360 to protect the return if neither arrives. The 1,800 comes through Jorv, with no fee in this story. On the repeat attempt the same conditions recur seven days later. Both payments arrive once. Cancellation is an explicit whole-month assumption. One missed crossing alone tells us nothing about the rest of January.

## A clinic visit can cost more than its fare

In [the Pyr example](data/journey-costs/index.html#clinic) a different, illustrative traveller arrives at Vestrel Health Centre at 15:32. Closing time is 16:00. The next full appointment window starts at 08:00 the following morning. The traveller misses two 300-stelo shifts. The cash bill includes 476 in fares, 160 for four meals, 250 for a shared room and 50 for registration.

| Help for one traveller | Needed to start | Gap against 600 | Cost with lost pay |
|---|---:|---:|---:|
| Full price | 936 | 336 | 1,536 |
| Refund at home | 936 | 336 | 1,060 |
| Fare waived at boarding | 460 | 0 | 1,060 |
| Hosted stay only | 686 | 86 | 1,286 |
| Paid leave only | 936 | 336 | 936 |

In [Orvan](data/journey-costs/index.html#orvan) the same visit takes 16 hours 13 minutes from Lower Lemon House and back. Walking, a bus and a return before midnight bring cash expenses down to 258. The missed shift still costs 300. Switch to hourly loss for a shorter trip such as [Galel to the market](data/journey-costs/index.html#galel).

## Comparing places

The [clinic table](data/journey-costs/survey.csv) and [support alternatives](data/journey-costs/support.csv) share the keys `place, site, weather`. The 415 rows per season give equal weight to each departure stop. Each uses the seven authored health centres as candidates, selecting the fastest host settlement once using dry G2 mixed-mode travel time, with site ID as tie-breaker. R1 then models actual timetables from each stop to the chosen service door, a Tuesday 05:30 departure, walking profile, public transport, 30 minutes inside and a fresh return search. The final walk can change which clinic would be preferable. The comparison holds the clinic fixed.

| Setting | Stops | Dry returns | Rain returns | Dry overnight | Rain overnight | Dry cash gaps | Rain cash gaps |
|---|---:|---:|---:|---:|---:|---:|---:|
| All settings | 415 | 388 | 351 | 15 | 13 | 8 | 4 |
| Remote highland | 47 | 34 | 23 | 7 | 6 | 2 | 2 |
| Outer island | 12 | 9 | 6 | 5 | 2 | 5 | 2 |

The last two rows are subsets. Zones are Atlas classifications. All 351 rainy completions also finish in dry conditions. **37 stops lose the journey in rain**, including 11 in the highland group. Some expensive trips disappear from the calculation. Fewer rainy cash gaps cannot establish better affordability. Of the dry returns, 52 have zero fares and a lost shift. With 600 on hand a full waiver covers the cash gap on all eight dry and four rainy shortfalls. A refund after returning covers none of those initial gaps. Neither intervention restores missing routes.

Each comparison uses a hypothetical household with 600 opening funds in cash, 6,500 monthly income and 6,000 planned spending. Lost pay is 300 per shift. The clinic exercise assumes 40 extra per meal, 250 per room and a 50 registration fee. These are controlled assumptions for testing differences between routes. The row for a stop omits the household walk to that stop. Choose a door for a more specific trip. The nine story budgets only apply to their registered G2 entrances. No resident counts, national poverty rate or emergency recipient list can be inferred.

## How to read a result

- **Travel.** K1 reuses the sealed R1 network with M2 paths and J1 service doors. It prices the earliest arrival R1 finds. Walking to a different stop can leave a cheaper ride unexplored. Unknown accessibility stays unknown. Transport times include check-in, waiting and transfers. Return walks use the reverse direction and a new schedule. Holidays, boarding capacity and actual queues are unknown.
- **Stays.** The traveller waits for the first full regular visit window, then for a feasible return. The search allows up to three nights at the destination and restarts at 05:00. The minimum stay control can add nights. There is no overnight stop on the way, no assumed guesthouse connection and no guarantee of accommodation. Conditions persist across days. A departure marked full applies on the first day alone. The hall at SC-006 needs separate emergency activation. An incomplete visit or return has no complete cost. An explicit month without sailings is the only cancellation budget.
- **Fares.** A new bus boarding costs 10 for up to 5 km and 6 per further started 5 km. Intermediate stops on one ride carry no extra boarding fee. FR-02 costs 180 per passenger each way and FR-01 costs 40. The short bus fare, Pyr fare, health registration and reference workday are story anchors. Bus stage length, increments, Nor fare, accommodation and meals are editable assumptions. A companion travels on the same legs, pays separately and shares the room. A waiver or refund only covers the primary passenger. See the [country evidence](JOURNEY-COST-SOURCES.md).
- **Timing.** Fares come due on reaching the boarding point. Meals count at noon and 18:00 while away. A shared room is paid at 20:00 or arrival if later. Replacement care is due on each calendar day away. Visit fees precede any collection. A refund arrives at home. Enter only incremental costs. The host and companion may also lose unpaid time. That time is visible in journey duration and has no assigned wage.
- **Affordability.** Cash needed is the peak cumulative spending after credits already received. The reserve ignores future credits. The gap compares that peak with the editable cash available at departure. Opening funds may include inaccessible account balances. Changing departure cash tests liquidity without changing January opening funds. A negative balance is an uncovered amount. No borrowing, minimum living standard or automatic eligibility is assumed.
- **Lost work.** Any overlap with 08:00 to 16:00 Monday through Friday loses a shift in the standard comparison. Hourly loss prorates each traveller’s shift by overlap, rounded separately each day. Use zero for paid leave or no lost wages. A companion’s costs count against the same budget. Do not also charge the same person’s foregone work as replacement care. Income shares use planned monthly cash income and are unknown at zero income.
- **January.** Opening funds plus income minus spending give the original closing balance. Additional visits reduce it by net trip expenses and lost pay. Halvi’s collection plan first restores the existing 360 and removes any payments that fail. Even if a different fare is selected the original provision stays 360. Cash events show travel alone. Other household outgoings and earnings affect the month separately. The model keeps the exercise in one budget month.


## Reuse the calculation

From the folder containing the offline page, run the following with Node 24. A JSON object or array on standard input also works. The browser export includes a reusable `input` object. Reopen edited cases by passing that object to the simulator. Only named examples have browser bookmarks.

```sh
node query.cjs '{"route":{"place":"ST-0739","door":"D-0739-16230","site":"BK-006","weather":"rain"},"household":"HH-0000003","prices":{"collection":"both"}}'
node query.cjs '{"route":{"place":"ST-0904","door":"D-0904-100702","site":"HF-013"},"budget":{"opening":600,"cash":200,"income":6500,"spending":6000},"prices":{"wage":300,"meal":40,"fee":50,"room":250,"support":"voucher"}}'
```

- `require("./query.cjs").make().run(input)` returns edition, budget, timing and cost. Keep the instance for repeated queries. The bundled [R1 guide](data/journey-costs/r1/REGIONAL-ACCESS.md) describes route options. K1 adds `minNights` from 0 to 3 and `resume` in local HH:MM. Without a door the origin is the settlement stop. A stop destination uses dwell time with no regular hours.
- Choose a `household` ID or a comparison `budget`. Partial budgets inherit comparison values. `prices` accepts non-negative whole stelo up to 10 million for `cash, wage, helperWage, meal, room, care, fee, bus, stage, pyr, shortFerry`. Unspecified extra expenses and wages default to zero. Set `companion` to true to include a paying helper. Choose `work` shift or hourly, and `support` none, voucher or refund. Only the Pyr Tellen bank case accepts a collection plan beyond none. Use both, pension, missed, retry or canceled. For canceled include FR-02 in the route’s closed list.
- `timing.status` is complete, outbound_unavailable, no_visit, no_return or activation_unknown. Clock fields are seconds from local midnight. Offsets count midnights. The repeat scenario reuses the first itinerary. Event times are seconds from departure-day midnight across both weeks. Event amounts are positive for spending and negative for credits. `outward` is the gross one-way fare. `net` subtracts fare relief from expenses. `total` adds lost earnings. `need, reserve, gap, balance, share` are starting cash required, gross cash outlay, funding shortfall, closing funds and cost divided by planned income. Blank CSV fields and null values mean unknown.
- `survey.csv` includes dry anchor time in seconds, round-trip minutes, nights, directional access states and the base ledger totals. `support.csv` gives the same trip with a refund, waiver, free host room or paid leave, each tested separately. The matching JSON is [available for simulation](data/journey-costs/support.json). Inputs and parent digests are in [economy.js](data/journey-costs/economy.js). No online calls are needed.

To rebuild in the Atlas source tree, use Python 3.10 or newer with mise and uv, Node 24 and an unused output directory. Run `mise exec -- uv run --no-project python -B scripts/journey_cost_build.py OUTPUT`, then `mise exec -- node tests/journey_cost_package.cjs OUTPUT`. The build checks the selected parent manifests, both geography databases, R1 contents and January inputs before writing. Verify a portable copy from its root with `shasum -a 256 -c SHA256SUMS`.

